"""The six planted sessions as they would read when spoken (docs/planted-sessions.md).

Each spoken session is its written session with the candidate's turns heard by speech to text:
fillers, restarts and misheard words, outside every labelled quote. The labels and the deletable
list are the written ones, unchanged. These tests call no model.
"""

import json
import re

import pytest
from content_helpers import ROOT

from interviewloop.checks.context import load_context
from interviewloop.evaluator.session_file import load_session_file
from interviewloop.events import Turn

WRITTEN = ROOT / "fixtures"
SPOKEN = WRITTEN / "spoken"
PROBLEMS = ROOT / "content" / "problems"
ALL = [f"{kind}-{level}" for kind in ("coding", "design") for level in ("weak", "mid", "strong")]
FILLERS = re.compile(r"\b(um|uh|so|okay|right|like|you know)\b", re.IGNORECASE)


def candidate_turns(name: str, folder: str) -> list[tuple[int, Turn]]:
    _, events = load_session_file(WRITTEN / folder / f"{name}.json")
    return [
        (e.seq, e.event)
        for e in events
        if isinstance(e.event, Turn) and e.event.speaker == "candidate"
    ]


@pytest.mark.parametrize("name", ALL)
def test_a_spoken_session_is_its_written_session_heard_by_speech(name: str) -> None:
    written_meta, written = load_session_file(WRITTEN / "sessions" / f"{name}.json")
    spoken_meta, spoken = load_session_file(SPOKEN / "sessions" / f"{name}.json")
    assert spoken_meta.mode == "voice" and spoken_meta.problem_id == written_meta.problem_id
    assert [(e.seq, e.event.kind, e.event.at_ms) for e in spoken] == [
        (e.seq, e.event.kind, e.event.at_ms) for e in written
    ]
    for w, s in zip(written, spoken, strict=True):
        if isinstance(s.event, Turn) and s.event.speaker == "candidate":
            assert s.event.source == "speech"
        else:
            assert s.event == w.event  # only the candidate's spoken words change


@pytest.mark.parametrize("name", ALL)
def test_the_labels_and_the_deletable_list_are_the_written_ones(name: str) -> None:
    written = (WRITTEN / "labels" / f"{name}.json").read_bytes()
    assert (SPOKEN / "labels" / f"{name}.json").read_bytes() == written
    assert json.loads((SPOKEN / "deletable.json").read_text()) == json.loads(
        (WRITTEN / "deletable.json").read_text()
    )


def test_every_label_holds_up_on_the_spoken_sessions() -> None:
    # The same loader the checks use: every quote is found, and the computed signals agree.
    context = load_context(SPOKEN, PROBLEMS)
    assert sorted(context.cases) == sorted(ALL)


@pytest.mark.parametrize("name", ALL)
def test_the_spoken_words_have_fillers_restarts_and_misheard_words(name: str) -> None:
    written = dict(candidate_turns(name, "sessions"))
    spoken = dict(candidate_turns(name, "spoken/sessions"))
    changed = [seq for seq in written if spoken[seq].text != written[seq].text]
    assert len(changed) >= len(written) // 2
    filled = sum(
        len(FILLERS.findall(spoken[seq].text)) > len(FILLERS.findall(written[seq].text))
        for seq in written
    )
    assert filled >= len(written) // 3
    restarts = sum(
        bool(re.search(r"\b(\w+ \w+), \1\b", spoken[seq].text, re.IGNORECASE)) for seq in written
    )
    assert restarts >= 2
    lost = [
        word
        for seq in written
        for word in set(re.findall(r"[a-z]+", written[seq].text.lower()))
        - set(re.findall(r"[a-z]+", spoken[seq].text.lower()))
    ]
    assert len(lost) >= 2  # misheard words replaced others
