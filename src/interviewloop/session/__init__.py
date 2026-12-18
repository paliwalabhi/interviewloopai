"""The session service writes the event log. Nothing else does."""

from interviewloop.session.importer import import_session

__all__ = ["import_session"]
