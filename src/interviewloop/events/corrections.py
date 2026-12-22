"""The log as every reader should see it: each corrected turn with its newest words.

A correction is a candidate turn whose ``corrects`` names an earlier candidate turn. The log keeps
both, because it is append-only. Readers (the interviewer, the evaluator, the facts, the quote
check) call ``apply_corrections`` first, so they see the corrected turn at its own seq with the new
words, and the correction is not an event of its own that can be quoted.
"""

from interviewloop.events.types import Event, Turn


def apply_corrections(events: list[Event]) -> list[Event]:
    """Each corrected candidate turn with its newest words, and no correction events.

    A correction that names anything but an earlier candidate turn changes nothing and is dropped
    from the view too. Applying it twice changes nothing more.
    """
    turns = {
        e.seq
        for e in events
        if isinstance(e.event, Turn) and e.event.speaker == "candidate" and e.event.corrects is None
    }
    newest: dict[int, str] = {}
    for item in events:
        body = item.event
        if isinstance(body, Turn) and body.corrects is not None and body.corrects in turns:
            newest[body.corrects] = body.text
    if not any(isinstance(e.event, Turn) and e.event.corrects is not None for e in events):
        return events
    view: list[Event] = []
    for item in events:
        body = item.event
        if isinstance(body, Turn) and body.corrects is not None:
            continue
        if item.seq in newest and isinstance(body, Turn):
            view.append(
                Event(seq=item.seq, event=body.model_copy(update={"text": newest[item.seq]}))
            )
        else:
            view.append(item)
    return view
