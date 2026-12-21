import json
import time
from pathlib import Path
from typing import Any

import pytest

from interviewloop.evaluator.diagram import (
    Connection,
    describe_scene,
    diagram_parts,
    visible_texts,
)
from interviewloop.evaluator.findings import Evidence, Present, RunFindings
from interviewloop.evaluator.prompt import render_event
from interviewloop.evaluator.quotes import check_quotes, event_text
from interviewloop.evaluator.session_file import load_session_file
from interviewloop.events import Diagram, Event

ROOT = Path(__file__).parents[2]
DIAGRAMS = ROOT / "fixtures" / "diagrams"
NAMES = sorted(p.name.removesuffix(".excalidraw") for p in DIAGRAMS.glob("*.excalidraw"))


def scene(name: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads((DIAGRAMS / f"{name}.excalidraw").read_text())
    return loaded


def test_every_fixture_has_a_hand_checked_expected_list() -> None:
    assert len(NAMES) >= 9
    for name in NAMES:
        expected = (DIAGRAMS / f"{name}.expected.txt").read_text()
        assert describe_scene(scene(name)) + "\n" == expected, name


def test_a_labelled_arrow_joins_the_two_boxes_it_is_bound_to() -> None:
    drawing = diagram_parts(scene("two-boxes-and-arrow"))
    assert [p.name for p in drawing.parts] == ["API gateway", "Case service"]
    assert drawing.connections == (
        Connection(kind="arrow", source="API gateway", target="Case service", label="writes"),
    )


def test_an_arrow_with_one_loose_end_keeps_the_end_it_has() -> None:
    drawing = diagram_parts(scene("arrow-with-loose-ends"))
    assert drawing.connections == (
        Connection(kind="arrow", source="Orchestrator", target=None),
        Connection(kind="arrow", source=None, target="Worker", label="result"),
    )


def test_an_arrow_to_a_deleted_box_has_a_loose_end() -> None:
    (link,) = diagram_parts(scene("arrow-to-a-deleted-box")).connections
    assert (link.source, link.target) == ("Queue", None)


def test_a_box_with_no_label_is_named_and_numbered_by_its_kind() -> None:
    drawing = diagram_parts(scene("box-with-no-label"))
    assert [p.name for p in drawing.parts] == [
        "unlabeled box 1",
        "unlabeled box 2",
        "Refund service",
        "unlabeled diamond 1",
    ]
    assert [p.label for p in drawing.parts] == [None, None, "Refund service", None]
    assert drawing.connections[0].source == "unlabeled box 1"


def test_nested_groups_say_which_group_is_inside_which() -> None:
    drawing = diagram_parts(scene("nested-groups"))
    inner, outer = drawing.groups
    assert (inner.parts, inner.inside) == (("Agent A", "Agent B"), outer.number)
    assert (outer.parts, outer.inside) == (("Agent A", "Agent B", "Router"), None)
    assert [p.groups for p in drawing.parts] == [(1, 2), (1, 2), (2,), ()]


def test_a_frame_is_a_named_group() -> None:
    (group,) = diagram_parts(scene("frame")).groups
    assert group.name == "Data plane" and group.parts == ("Case service", "Event log")


def test_arrow_heads_set_the_direction() -> None:
    kinds = [(c.kind, c.source, c.target) for c in diagram_parts(scene("arrow-styles")).connections]
    assert kinds == [
        ("both_ways", "Reader", "Cache"),
        ("line", "Cache", "Store"),
        ("arrow", "Store", "Reader"),  # the head is at the start, so it points back at Reader
    ]


def test_deleted_shapes_are_ignored_and_freehand_strokes_are_counted() -> None:
    drawing = diagram_parts(scene("deleted-freehand-and-free-text"))
    assert [p.name for p in drawing.parts] == ["Case log"]
    assert drawing.notes == ("peak is 46 calls a second",)
    assert drawing.skipped == (("freehand strokes", 2),)


def test_a_repeated_label_is_numbered_so_a_connection_is_not_ambiguous() -> None:
    drawing = diagram_parts(scene("duplicate-labels"))
    assert [p.name for p in drawing.parts] == ["Agent (no. 1)", "Agent (no. 2)", "Writer"]
    assert drawing.connections[0].source != drawing.connections[0].target


def test_a_scene_written_the_simple_way_reads_the_same() -> None:
    simple = {
        "elements": [
            {"type": "rectangle", "id": "e0", "x": 40, "y": 40, "text": "API gateway"},
            {"type": "rectangle", "id": "e1", "x": 200, "y": 40, "text": "Case service"},
        ]
    }
    assert describe_scene(simple) == 'Parts:\n- "API gateway" (box)\n- "Case service" (box)'


@pytest.mark.parametrize(
    "junk",
    [None, 7, "scene", [], {}, {"elements": None}, {"elements": "x"}, {"elements": [1, None, "a"]}],
)
def test_a_scene_that_is_not_a_scene_reads_as_empty_and_never_raises(junk: object) -> None:
    assert describe_scene(junk).startswith("The drawing is empty.")
    assert visible_texts(junk) == []


def test_an_element_it_cannot_read_is_counted_not_fatal() -> None:
    odd = {"elements": [{"id": 5, "type": "rectangle"}, {"id": "ok", "type": "rectangle"}]}
    assert describe_scene(odd) == (
        "Parts:\n- unlabeled box 1 (box)\nNot read: 1 elements it could not read"
    )


def test_the_text_a_quote_may_come_from_is_what_the_candidate_can_see() -> None:
    texts = visible_texts(scene("two-boxes-and-arrow"))
    assert {"API gateway", "Case service", "writes"} <= set(texts)
    assert "Old idea" not in visible_texts(scene("deleted-freehand-and-free-text"))
    assert "peak is 46 calls a second" in visible_texts(scene("deleted-freehand-and-free-text"))


def drawing_event(name: str, seq: int = 1) -> Event:
    return Event(seq=seq, event=Diagram(at_ms=1000, scene=scene(name)))


def test_a_quote_from_a_label_passes_and_one_from_a_deleted_box_does_not() -> None:
    def errors(name: str, quote: str) -> list[str]:
        findings = _findings(quote)
        return [e.kind for e in check_quotes(findings, [drawing_event(name)])]

    assert errors("two-boxes-and-arrow", "Case service") == []
    assert errors("two-boxes-and-arrow", "writes to the case log") == ["not_found"]
    assert errors("deleted-freehand-and-free-text", "peak is 46 calls a second") == []
    assert errors("arrow-to-a-deleted-box", "Retired queue") == ["not_found"]
    assert event_text(drawing_event("frame").event) is not None


def test_a_quote_may_join_labels_in_the_order_the_model_is_shown_them() -> None:
    # The lower box and the right-hand box were drawn first.
    drawn = {
        "elements": [
            {"id": "s", "type": "rectangle", "x": 0, "y": 300, "text": "Case store"},
            {"id": "w", "type": "rectangle", "x": 400, "y": 0, "text": "Worker pool"},
            {"id": "g", "type": "rectangle", "x": 0, "y": 0, "text": "API gateway"},
        ]
    }
    drawing = Event(seq=1, event=Diagram(at_ms=1000, scene=drawn))
    findings = _findings("API gateway Worker pool Case store")
    assert check_quotes(findings, [drawing]) == []


def _findings(quote: str) -> RunFindings:
    present = Present(answer="present", evidence=(Evidence(seq=1, quote=quote),))
    return RunFindings(signals={"s": present})


@pytest.mark.parametrize("name", ["design-mid", "design-strong", "design-weak"])
def test_the_prompt_for_a_planted_design_session_shows_parts_not_raw_json(name: str) -> None:
    _, events = load_session_file(ROOT / "fixtures" / "sessions" / f"{name}.json")
    drawings = [e for e in events if isinstance(e.event, Diagram)]
    for item in drawings:
        shown = render_event(item)
        assert 'kind="diagram"' in shown and "Parts:" in shown
        assert '"elements"' not in shown and '"x"' not in shown
        for text in visible_texts(item.event.scene):  # type: ignore[union-attr]
            assert text in shown
    if name == "design-strong":
        assert len(drawings) == 2


def test_converting_a_200_element_scene_takes_under_50_ms() -> None:
    elements: list[dict[str, Any]] = []
    for i in range(70):
        elements.append({"id": f"b{i}", "type": "rectangle", "x": i * 10, "y": (i % 9) * 80})
        elements.append(
            {"id": f"t{i}", "type": "text", "text": f"Part {i}", "containerId": f"b{i}"}
        )
    for i in range(60):
        elements.append(
            {
                "id": f"a{i}",
                "type": "arrow",
                "startBinding": {"elementId": f"b{i}"},
                "endBinding": {"elementId": f"b{i + 1}"},
            }
        )
    assert len(elements) == 200
    best = min(_time(lambda: describe_scene({"elements": elements})) for _ in range(5))
    assert best < 0.05


def _time(call: Any) -> float:
    start = time.perf_counter()
    call()
    return time.perf_counter() - start
