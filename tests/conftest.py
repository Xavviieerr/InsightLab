from __future__ import annotations

import asyncio
import os
import re
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from typing import Any

import asyncpg
import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import create_async_engine

# Importing insightlab.main creates the module-level application. Tests supply
# their own database, but the module-level app still needs a syntactically
# valid local URL to import.
os.environ.setdefault(
    "INSIGHTLAB_DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5433/insightlab",
)
os.environ.setdefault("INSIGHTLAB_GENDERIZE_API_KEY", "test-api-key")

TEST_API_KEY = "test-api-key"

from insightlab.config import Settings  # noqa: E402
from insightlab.features.profiles.router import get_http_client  # noqa: E402
from insightlab.main import create_app  # noqa: E402


class TestSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="INSIGHTLAB_",
        extra="ignore",
    )

    test_database_url: str


class MockUpstream:
    def __init__(self) -> None:
        self.payloads: dict[str, Any] = {
            "api.genderize.io": {
                "count": 1234,
                "name": "ella",
                "gender": "female",
                "probability": 0.99,
            },
            "api.agify.io": {"count": 500, "name": "ella", "age": 46},
            "api.nationalize.io": {
                "count": 500,
                "name": "ella",
                "country": [
                    {"country_id": "DRC", "probability": 0.85},
                    {"country_id": "NG", "probability": 0.1},
                ],
            },
        }
        self.status_codes: dict[str, int] = {}
        self.raw_responses: dict[str, httpx.Response] = {}
        self.calls: list[str] = []
        self.requests: list[httpx.Request] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        self.calls.append(host)
        self.requests.append(request)

        if host in self.raw_responses:
            return self.raw_responses[host]

        payload = self.payloads[host]
        if callable(payload):
            payload = payload(request)
        return httpx.Response(self.status_codes.get(host, 200), json=payload)


def _read_test_database_url() -> URL:
    try:
        settings = TestSettings()
    except Exception as exc:
        pytest.fail(
            f"Set INSIGHTLAB_TEST_DATABASE_URL (or create .env) before running tests: {exc}",
            pytrace=False,
        )

    url = make_url(settings.test_database_url)
    if url.drivername != "postgresql+asyncpg":
        pytest.fail(
            "INSIGHTLAB_TEST_DATABASE_URL must use postgresql+asyncpg",
            pytrace=False,
        )
    if not url.database or not url.database.endswith("_test"):
        pytest.fail(
            "The test database name must end with '_test'",
            pytrace=False,
        )

    application_database = make_url(Settings().database_url).database
    if url.database == application_database:
        pytest.fail(
            "The test database must be different from the application database",
            pytrace=False,
        )

    return url


async def _ensure_database(url: URL) -> None:
    database = url.database
    if database is None or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", database) is None:
        raise RuntimeError("Invalid test database name")

    connection = await asyncpg.connect(
        user=url.username,
        password=url.password,
        host=url.host,
        port=url.port or 5432,
        database="postgres",
    )
    try:
        exists = await connection.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1",
            database,
        )
        if not exists:
            await connection.execute(f'CREATE DATABASE "{database}"')
    finally:
        await connection.close()


async def _truncate_profiles(url: URL) -> None:
    engine = create_async_engine(url.render_as_string(hide_password=False))
    try:
        async with engine.begin() as connection:
            await connection.execute(text("TRUNCATE TABLE profiles"))
    finally:
        await engine.dispose()


@pytest.fixture(scope="session")
def test_database_url() -> str:
    url = _read_test_database_url()
    asyncio.run(_ensure_database(url))
    return url.render_as_string(hide_password=False)


@pytest.fixture
def upstream() -> MockUpstream:
    return MockUpstream()


@contextmanager
def _client_context(
    test_database_url: str,
    upstream: MockUpstream,
    environment: str,
) -> Iterator[TestClient]:
    settings = Settings(
        database_url=test_database_url,
        upstream_timeout_seconds=1.0,
        environment=environment,
        genderize_api_key=TEST_API_KEY,
    )
    app = create_app(settings)
    mock_http_client = httpx.AsyncClient(transport=httpx.MockTransport(upstream.handle))
    app.dependency_overrides[get_http_client] = lambda: mock_http_client

    with TestClient(app) as test_client:
        asyncio.run(_truncate_profiles(make_url(test_database_url)))
        yield test_client

    asyncio.run(mock_http_client.aclose())


@pytest.fixture
def client_factory(
    test_database_url: str,
    upstream: MockUpstream,
) -> Callable[[str], AbstractContextManager[TestClient]]:
    def make_client(environment: str = "local") -> AbstractContextManager[TestClient]:
        return _client_context(test_database_url, upstream, environment)

    return make_client


@pytest.fixture
def client(
    client_factory: Callable[[str], AbstractContextManager[TestClient]],
) -> Iterator[TestClient]:
    with client_factory("local") as test_client:
        yield test_client
