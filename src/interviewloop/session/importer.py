"""Create a session from a session file, so a recorded interview can be evaluated."""

import logging
from pathlib import Path

from interviewloop.evaluator.session_file import load_session_file
from interviewloop.events import EventStore, SessionId

logger = logging.getLogger(__name__)


def import_session(store: EventStore, path: Path) -> SessionId:
    """Check the whole file first, then write it. A bad file creates nothing.

    Raises ``SessionFileError`` and names the file and the field.
    """
    meta, events = load_session_file(path)
    session_id = store.create_session(meta)
    for item in events:
        store.append(session_id, item.event)
    logger.info("imported session session_id=%s events=%d", session_id, len(events))
    return session_id
