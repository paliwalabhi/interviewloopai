"""Turn an Excalidraw scene into named parts and the connections between them.

Models read this list, not a picture or raw JSON. It follows Excalidraw's file format: a box holds
its label in a separate `text` element whose `containerId` names the box, and an arrow names the
boxes at its two ends in `startBinding` and `endBinding`. A scene written the simple way, with
`text` on the box itself, reads the same. A deleted element is ignored.

The function is pure and never raises for an odd scene: an element it cannot read is counted and
skipped. Every label appears word for word, so a quote taken from the list is a quote from the
candidate's own drawing, and `visible_texts` is what a quote may be checked against.
"""

from collections import Counter
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, ValidationError

SHAPES = {"rectangle": "box", "diamond": "diamond", "ellipse": "ellipse"}
OTHER_PARTS = {"image": "image", "embeddable": "embedded item", "iframe": "embedded item"}
ARROWS = {"arrow", "line"}
IGNORED_KINDS = {"freedraw": "freehand strokes"}
ROW_PX = 50  # boxes whose tops are this close count as one row when listing in reading order


def _none_if_blank(value: object) -> object:
    return value if value else None


class _Binding(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    element_id: str = Field(alias="elementId")


class _Element(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    id: str
    type: str
    x: float = 0
    y: float = 0
    is_deleted: bool = Field(default=False, alias="isDeleted")
    group_ids: list[str] = Field(default_factory=list, alias="groupIds")
    frame_id: Annotated[str | None, BeforeValidator(_none_if_blank)] = Field(
        default=None, alias="frameId"
    )
    container_id: Annotated[str | None, BeforeValidator(_none_if_blank)] = Field(
        default=None, alias="containerId"
    )
    text: str | None = None
    name: str | None = None
    start_binding: _Binding | None = Field(default=None, alias="startBinding")
    end_binding: _Binding | None = Field(default=None, alias="endBinding")
    start_arrowhead: str | None = Field(default=None, alias="startArrowhead")
    end_arrowhead: str | None = Field(default=None, alias="endArrowhead")


class Part(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    name: str  # the label, or "unlabeled box 1"
    label: str | None
    kind: str  # "box", "diamond", "ellipse", "image", "embedded item"
    groups: tuple[int, ...] = ()  # numbers of the groups it is in, innermost first


class Connection(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["arrow", "both_ways", "line"]
    source: str | None  # a part name, or None for a loose end
    target: str | None
    label: str | None = None


class Group(BaseModel):
    model_config = ConfigDict(frozen=True)

    number: int
    name: str | None  # a frame has a name, a plain group does not
    parts: tuple[str, ...]
    inside: int | None  # the group this one is nested in


class DiagramParts(BaseModel):
    model_config = ConfigDict(frozen=True)

    parts: tuple[Part, ...] = ()
    connections: tuple[Connection, ...] = ()
    groups: tuple[Group, ...] = ()
    notes: tuple[str, ...] = ()  # text that is not a label
    skipped: tuple[tuple[str, int], ...] = ()  # what was not read, and how many


def _read(scene: object) -> tuple[list[_Element], int]:
    raw = scene.get("elements") if isinstance(scene, dict) else None
    elements: list[_Element] = []
    unreadable = 0
    for position, item in enumerate(raw if isinstance(raw, list) else []):
        if isinstance(item, dict) and "id" not in item:
            item = {**item, "id": f"element-{position}"}  # a simple scene may leave ids out
        try:
            element = _Element.model_validate(item)
        except ValidationError:
            unreadable += 1
            continue
        if not element.is_deleted:
            elements.append(element)
    return elements, unreadable


def _clean(text: str | None) -> str | None:
    cleaned = " ".join((text or "").split())
    return cleaned or None


def _arrowheads(element: _Element) -> tuple[bool, bool]:
    """(head at the start, head at the end). An arrow with no head fields has one at the end."""
    if element.type == "line":
        return False, False
    given = element.model_fields_set
    if "start_arrowhead" not in given and "end_arrowhead" not in given:
        return False, True
    return element.start_arrowhead is not None, element.end_arrowhead is not None


def diagram_parts(scene: object) -> DiagramParts:
    elements, unreadable = _read(scene)
    by_id = {e.id: e for e in elements}
    labels: dict[str, str] = {}
    notes: list[str] = []
    for element in elements:
        if element.type != "text" or (text := _clean(element.text)) is None:
            continue
        if element.container_id is not None and element.container_id in by_id:
            labels.setdefault(element.container_id, text)
        else:
            notes.append(text)

    shapes = [e for e in elements if e.type in SHAPES or e.type in OTHER_PARTS]
    shapes.sort(key=lambda e: (round(e.y / ROW_PX), e.x))
    first = {e.id: _clean(labels.get(e.id) or e.text) for e in shapes}
    seen = Counter(label for label in first.values() if label)
    used: Counter[str] = Counter()
    unlabeled: Counter[str] = Counter()
    names: dict[str, str] = {}
    for shape in shapes:
        label = first[shape.id]
        kind = SHAPES.get(shape.type) or OTHER_PARTS[shape.type]
        if label is None:
            unlabeled[kind] += 1
            names[shape.id] = f"unlabeled {kind} {unlabeled[kind]}"
        elif seen[label] > 1:
            used[label] += 1
            names[shape.id] = f"{label} (no. {used[label]})"
        else:
            names[shape.id] = label

    group_numbers: dict[str, int] = {}
    group_parent: dict[int, int | None] = {}
    members: dict[int, list[str]] = {}
    frame_names: dict[int, str] = {}
    for element in elements:
        if element.type == "frame" and (title := _clean(element.name)):
            frame_names[_group_number(group_numbers, group_parent, element.id)] = title
    for shape in shapes:
        chain = [*shape.group_ids] + ([shape.frame_id] if shape.frame_id else [])
        numbers = [_group_number(group_numbers, group_parent, g) for g in chain]
        for inner, outer in zip(numbers, numbers[1:], strict=False):
            group_parent[inner] = outer
        for number in numbers:
            members.setdefault(number, []).append(names[shape.id])

    parts = tuple(
        Part(
            id=s.id,
            name=names[s.id],
            label=first[s.id],
            kind=SHAPES.get(s.type) or OTHER_PARTS[s.type],
            groups=tuple(
                _group_number(group_numbers, group_parent, g)
                for g in [*s.group_ids] + ([s.frame_id] if s.frame_id else [])
            ),
        )
        for s in shapes
    )
    connections = tuple(_connection(e, names, labels) for e in elements if e.type in ARROWS)
    groups = tuple(
        Group(
            number=number,
            name=frame_names.get(number),
            parts=tuple(members.get(number, [])),
            inside=group_parent.get(number),
        )
        for number in sorted(set(group_numbers.values()))
        if members.get(number)
    )
    skipped = Counter({"elements it could not read": unreadable} if unreadable else {})
    for element in elements:
        if element.type in IGNORED_KINDS:
            skipped[IGNORED_KINDS[element.type]] += 1
    return DiagramParts(
        parts=parts,
        connections=connections,
        groups=groups,
        notes=tuple(notes),
        skipped=tuple(sorted(skipped.items())),
    )


def _group_number(numbers: dict[str, int], parent: dict[int, int | None], key: str) -> int:
    if key not in numbers:
        numbers[key] = len(numbers) + 1
        parent[numbers[key]] = None
    return numbers[key]


def _connection(element: _Element, names: dict[str, str], labels: dict[str, str]) -> Connection:
    def end(binding: _Binding | None) -> str | None:
        return names.get(binding.element_id) if binding else None

    head_start, head_end = _arrowheads(element)
    source, target = end(element.start_binding), end(element.end_binding)
    if head_start and not head_end:
        # Drawn with the head at the start, so the arrow points the other way.
        source, target = target, source
    kind: Literal["arrow", "both_ways", "line"] = "line"
    if head_start and head_end:
        kind = "both_ways"
    elif head_start or head_end:
        kind = "arrow"
    return Connection(
        kind=kind,
        source=source,
        target=target,
        label=_clean(labels.get(element.id) or element.text),
    )


def visible_texts(scene: object) -> list[str]:
    """Every piece of text the candidate can see in the drawing. A quote from the drawing is checked
    against this. Part labels come first, in the order the model is shown them, so that a quote may
    join them."""
    listed = [part.label for part in diagram_parts(scene).parts if part.label]
    elements, _ = _read(scene)
    found = [t for e in elements if (t := _clean(e.text)) is not None]
    found += [t for e in elements if e.type == "frame" and (t := _clean(e.name)) is not None]
    return [*listed, *(Counter(found) - Counter(listed)).elements()]


def render_parts(drawing: DiagramParts) -> str:
    """The list models read. Labels are quoted word for word."""
    if not (drawing.parts or drawing.connections or drawing.notes):
        return "The drawing is empty." + _skipped(drawing)

    # A label is quoted word for word. A repeated label keeps its number outside the quotes.
    shown = {
        p.name: f'"{p.label}"{p.name[len(p.label) :]}' if p.label else p.name for p in drawing.parts
    }

    def quote(name: str | None) -> str:
        return "(loose end)" if name is None else shown.get(name, name)

    lines = ["Parts:"] if drawing.parts else []
    for part in drawing.parts:
        lines.append(f"- {shown[part.name]} ({part.kind})")
    if drawing.connections:
        lines.append("Connections:")
    arrows = {"arrow": "->", "both_ways": "<->", "line": "--"}
    for link in drawing.connections:
        text = f"- {quote(link.source)} {arrows[link.kind]} {quote(link.target)}"
        if link.label:
            text += f' labelled "{link.label}"'
        lines.append(text)
    if drawing.groups:
        lines.append("Groups:")
    for group in drawing.groups:
        inner = ", ".join(quote(n) for n in group.parts)
        title = f' "{group.name}"' if group.name else ""
        nested = f" (inside group {group.inside})" if group.inside else ""
        lines.append(f"- Group {group.number}{title}{nested}: {inner}")
    if drawing.notes:
        lines.append("Text not on a box:")
        lines.extend(f'- "{note}"' for note in drawing.notes)
    return "\n".join(lines) + _skipped(drawing)


def _skipped(drawing: DiagramParts) -> str:
    if not drawing.skipped:
        return ""
    return "\nNot read: " + ", ".join(f"{count} {what}" for what, count in drawing.skipped)


def describe_scene(scene: Any) -> str:
    """The text a model is shown for a drawing."""
    return render_parts(diagram_parts(scene))
