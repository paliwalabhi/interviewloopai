"""Every error leaves the API in one shape and carries no internal detail."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from interviewloop.api.models import ErrorBody, ErrorDetail
from interviewloop.events import UnknownSessionError
from interviewloop.session import (
    ActionRefused,
    HiddenTestsLockedError,
    SessionClosedError,
    UnknownProblemError,
)

logger = logging.getLogger(__name__)

ERROR_CODES = (
    "unknown_session",
    "unknown_problem",
    "session_closed",
    "hidden_tests_locked",
    "no_tests",
    "evaluation_not_ready",
    "evaluation_running",
    "scoring_unavailable",
    "refused",
    "invalid_request",
    "not_found",
    "method_not_allowed",
    "http_error",
    "bad_host",
    "bad_origin",
    "interviewer_failed",
    "internal",
)

INTERNAL = ErrorDetail(code="internal", message="Something went wrong on the server.")


class NoTestsError(Exception):
    """The problem has no visible tests, as a design problem has none."""


class EvaluationNotReadyError(Exception):
    """No evaluation is stored for the session yet."""


class EvaluationRunningError(Exception):
    """An evaluation of the session is already running."""


class ScoringUnavailableError(Exception):
    """The server has no model to score with."""


def describe(exc: BaseException) -> tuple[int, ErrorDetail]:
    """The status and the error body for an exception raised by the session layer."""
    if isinstance(exc, UnknownSessionError):
        return 404, ErrorDetail(code="unknown_session", message="No such session.")
    if isinstance(exc, UnknownProblemError):
        return 404, ErrorDetail(code="unknown_problem", message="No such problem.")
    if isinstance(exc, SessionClosedError):
        return 409, ErrorDetail(code="session_closed", message="The interview is over.")
    if isinstance(exc, HiddenTestsLockedError):
        return 403, ErrorDetail(code="hidden_tests_locked", message=str(exc))
    if isinstance(exc, NoTestsError):
        return 404, ErrorDetail(code="no_tests", message="This problem has no tests.")
    if isinstance(exc, EvaluationNotReadyError):
        return 409, ErrorDetail(
            code="evaluation_not_ready", message="No evaluation is stored for this session yet."
        )
    if isinstance(exc, EvaluationRunningError):
        return 409, ErrorDetail(
            code="evaluation_running", message="An evaluation of this session is running."
        )
    if isinstance(exc, ScoringUnavailableError):
        return 503, ErrorDetail(
            code="scoring_unavailable", message="This server has no model to score with."
        )
    if isinstance(exc, ActionRefused):
        return 422, ErrorDetail(code="refused", message=str(exc))
    return 500, INTERNAL


def _reply(status: int, detail: ErrorDetail) -> JSONResponse:
    return JSONResponse(ErrorBody(error=detail).model_dump(), status_code=status)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(UnknownSessionError)
    @app.exception_handler(UnknownProblemError)
    @app.exception_handler(ActionRefused)
    @app.exception_handler(NoTestsError)
    @app.exception_handler(EvaluationNotReadyError)
    @app.exception_handler(EvaluationRunningError)
    @app.exception_handler(ScoringUnavailableError)
    async def _session_error(request: Request, exc: Exception) -> JSONResponse:
        return _reply(*describe(exc))

    @app.exception_handler(RequestValidationError)
    async def _bad_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Field paths and messages only. The default body echoes the input.
        problems = [
            f"{'.'.join(str(p) for p in e['loc'] if p != 'body')}: {e['msg']}" for e in exc.errors()
        ]
        return _reply(422, ErrorDetail(code="invalid_request", message="; ".join(problems)))

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        codes = {404: "not_found", 405: "method_not_allowed"}
        messages = {404: "No such route.", 405: "That method is not allowed here."}
        if exc.status_code in codes:
            detail = ErrorDetail(code=codes[exc.status_code], message=messages[exc.status_code])
        else:
            detail = ErrorDetail(code="http_error", message="The request was not accepted.")
        return _reply(exc.status_code, detail)

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled error type=%s path=%s", type(exc).__name__, request.url.path)
        return _reply(500, INTERNAL)
