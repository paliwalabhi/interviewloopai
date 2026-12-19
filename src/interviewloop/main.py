"""The FastAPI app. ``create_app`` takes its parts, so tests pass a scripted interviewer."""

from fastapi import FastAPI

from interviewloop.api.errors import install_error_handlers
from interviewloop.api.parts import AppParts
from interviewloop.api.routes import router


def create_app(parts: AppParts) -> FastAPI:
    app = FastAPI(
        title="InterviewLoop AI",
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.parts = parts
    app.include_router(router)
    install_error_handlers(app)
    return app
