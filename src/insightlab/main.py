import logging
import re
import traceback
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.exceptions import HTTPException as StarletteHTTPException

from insightlab.config import Settings
from insightlab.database import build_engine, build_session_factory, initialize_database
from insightlab.features.profiles import models as _models  # noqa: F401
from insightlab.features.profiles.external_apis import (
    UpstreamAPIError,
    upstream_error_diagnostics,
)
from insightlab.features.profiles.router import router as profiles_router

logger = logging.getLogger(__name__)

_API_KEY_QUERY_PATTERN = re.compile(r"(?i)(apikey=)[^&\s\"']+")


class _RedactAPIKeyFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted_message = _API_KEY_QUERY_PATTERN.sub(r"\1[REDACTED]", message)
        if redacted_message != message:
            record.msg = redacted_message
            record.args = ()

        if record.exc_info:
            exception_text = "".join(traceback.format_exception(*record.exc_info))
            record.exc_text = _API_KEY_QUERY_PATTERN.sub(r"\1[REDACTED]", exception_text)
        elif record.exc_text:
            record.exc_text = _API_KEY_QUERY_PATTERN.sub(r"\1[REDACTED]", record.exc_text)

        return True


_redact_api_key_filter = _RedactAPIKeyFilter()
logger.addFilter(_redact_api_key_filter)
logging.getLogger("httpx").addFilter(_redact_api_key_filter)
logging.getLogger("httpcore").addFilter(_redact_api_key_filter)


def _missing_or_empty_name(errors: list[dict[str, Any]]) -> bool:
    for error in errors:
        location = tuple(error.get("loc", ()))
        error_type = error.get("type")

        if location == ("body",) and error_type == "missing":
            return True
        if location == ("body", "name"):
            if error_type == "missing":
                return True
            if error_type == "string_type" and error.get("input") is None:
                return True

    return False


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = build_engine(app_settings.database_url)
        session_factory: async_sessionmaker[AsyncSession] = build_session_factory(engine)
        http_client = httpx.AsyncClient(timeout=app_settings.upstream_timeout_seconds)

        app.state.engine = engine
        app.state.session_factory = session_factory
        app.state.http_client = http_client
        app.state.settings = app_settings

        try:
            await initialize_database(engine)
            yield
        finally:
            await http_client.aclose()
            await engine.dispose()

    app = FastAPI(
        title=app_settings.app_name,
        debug=app_settings.debug,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(profiles_router)

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        message = exc.detail if isinstance(exc.detail, str) else "Request failed"
        return JSONResponse(
            status_code=exc.status_code,
            content={"status": "error", "message": message},
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        errors = exc.errors()
        if _missing_or_empty_name(errors):
            return JSONResponse(
                status_code=400,
                content={"status": "error", "message": "Name is required"},
            )

        if any(tuple(error.get("loc", ()))[:1] == ("path",) for error in errors):
            message = "Invalid profile ID"
        else:
            message = "Invalid request data"

        return JSONResponse(
            status_code=422,
            content={"status": "error", "message": message},
        )

    @app.exception_handler(UpstreamAPIError)
    async def upstream_exception_handler(
        request: Request,
        exc: UpstreamAPIError,
    ) -> JSONResponse:
        logger.exception(
            "Upstream API request failed for provider %s",
            exc.provider,
            exc_info=exc,
        )
        content: dict[str, Any] = {"status": "error", "message": str(exc)}
        if app_settings.environment == "staging":
            content["diagnostics"] = upstream_error_diagnostics(exc)
        return JSONResponse(status_code=502, content=content)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        logger.exception("Unhandled application error")
        return JSONResponse(
            status_code=500,
            content={"status": "error", "message": "Internal server error"},
        )

    @app.get("/health")
    def health_check() -> dict[str, str]:
        """Return the application health status."""
        return {"status": "ok"}

    return app


app = create_app()
