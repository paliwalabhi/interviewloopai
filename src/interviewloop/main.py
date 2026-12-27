"""The FastAPI app. ``create_app`` takes its parts, so tests pass a scripted interviewer."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from interviewloop.api.errors import install_error_handlers
from interviewloop.api.origin import LocalOnlyMiddleware
from interviewloop.api.parts import AppParts
from interviewloop.api.routes import router


def create_app(parts: AppParts, web_dir: Path | None = None) -> FastAPI:
    """`web_dir` is the built web app. When it exists it is served at `/`, after the API."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        if parts.voice is not None:
            await parts.voice.voice.aclose()

    app = FastAPI(
        title="InterviewLoop AI",
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.parts = parts
    # Before anything else answers, static files included: only pages from this server get in.
    app.add_middleware(LocalOnlyMiddleware)
    app.include_router(router)
    install_error_handlers(app)
    if web_dir is not None and web_dir.is_dir():
        app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")
    return app
