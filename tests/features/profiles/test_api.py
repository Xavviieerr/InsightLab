import logging
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from insightlab.features.profiles.external_apis import UpstreamAPIError

ClientFactory = Callable[[str], AbstractContextManager[TestClient]]
TEST_API_KEY = "test-api-key"

PROFILE_FIELDS = {
    "id",
    "name",
    "gender",
    "gender_probability",
    "sample_size",
    "age",
    "age_group",
    "country_id",
    "country_probability",
    "created_at",
}

SUMMARY_FIELDS = {"id", "name", "gender", "age", "age_group", "country_id"}


def _create_profile(client: TestClient, name: str = "ella") -> dict[str, Any]:
    response = client.post("/api/profiles", json={"name": name})
    assert response.status_code == 201
    return response.json()["data"]


def test_create_profile(client: TestClient, upstream: Any) -> None:
    response = client.post("/api/profiles", json={"name": "  ella  "})

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "success"
    assert "message" not in body

    data = body["data"]
    assert set(data) == PROFILE_FIELDS
    assert data["name"] == "ella"
    assert data["gender"] == "female"
    assert data["gender_probability"] == 0.99
    assert data["sample_size"] == 1234
    assert data["age"] == 46
    assert data["age_group"] == "adult"
    assert data["country_id"] == "DRC"
    assert data["country_probability"] == 0.85

    assert UUID(data["id"]).version == 7
    created_at = datetime.fromisoformat(data["created_at"].replace("Z", "+00:00"))
    assert created_at.tzinfo == UTC
    assert created_at.microsecond == 0
    assert data["created_at"].endswith("Z")
    assert len(upstream.calls) == 3


def test_duplicate_profile_returns_existing_record(
    client: TestClient,
    upstream: Any,
) -> None:
    first = _create_profile(client)
    second = client.post("/api/profiles", json={"name": "ELLA"})

    assert second.status_code == 200
    body = second.json()
    assert body["status"] == "success"
    assert body["message"] == "Profile already exists"
    assert body["data"] == first
    assert len(upstream.calls) == 3


@pytest.mark.parametrize(
    ("payload", "expected_status", "expected_message"),
    [
        ({}, 400, "Name is required"),
        ({"name": None}, 400, "Name is required"),
        ({"name": ""}, 400, "Name is required"),
        ({"name": "   "}, 400, "Name is required"),
        ({"name": 123}, 422, "Invalid request data"),
        ({"name": []}, 422, "Invalid request data"),
    ],
)
def test_invalid_names(
    client: TestClient,
    payload: dict[str, Any],
    expected_status: int,
    expected_message: str,
) -> None:
    response = client.post("/api/profiles", json=payload)

    assert response.status_code == expected_status
    assert response.json() == {"status": "error", "message": expected_message}


def test_malformed_json_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/profiles",
        content="{",
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json() == {"status": "error", "message": "Invalid request data"}


def test_get_profile(client: TestClient) -> None:
    created = _create_profile(client)
    response = client.get(f"/api/profiles/{created['id']}")

    assert response.status_code == 200
    assert response.json() == {"status": "success", "data": created}


def test_get_profile_rejects_invalid_uuid(client: TestClient) -> None:
    response = client.get("/api/profiles/not-a-uuid")

    assert response.status_code == 422
    assert response.json() == {"status": "error", "message": "Invalid profile ID"}


def test_get_profile_returns_404_for_unknown_uuid(client: TestClient) -> None:
    response = client.get(f"/api/profiles/{uuid4()}")

    assert response.status_code == 404
    assert response.json() == {"status": "error", "message": "Profile not found"}


def test_delete_profile(client: TestClient) -> None:
    created = _create_profile(client)

    deleted = client.delete(f"/api/profiles/{created['id']}")
    assert deleted.status_code == 204
    assert deleted.content == b""

    missing = client.get(f"/api/profiles/{created['id']}")
    assert missing.status_code == 404
    assert missing.json() == {"status": "error", "message": "Profile not found"}

    deleted_again = client.delete(f"/api/profiles/{created['id']}")
    assert deleted_again.status_code == 404


def test_list_profiles_and_filters(client: TestClient) -> None:
    first = _create_profile(client, "ella")
    second = _create_profile(client, "emmanuel")

    response = client.get("/api/profiles")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["count"] == 2
    assert {item["id"] for item in body["data"]} == {first["id"], second["id"]}
    for item in body["data"]:
        assert set(item) == SUMMARY_FIELDS

    for query in (
        "gender=Female",
        "country_id=drc",
        "age_group=ADULT",
        "gender=female&country_id=DRC&age_group=adult",
    ):
        filtered = client.get(f"/api/profiles?{query}")
        assert filtered.status_code == 200
        assert filtered.json()["count"] == 2

    assert client.get("/api/profiles?gender=male").json()["count"] == 0
    assert client.get("/api/profiles?age_group=unknown").json()["count"] == 0


@pytest.mark.parametrize(
    ("host", "payload", "message"),
    [
        (
            "api.genderize.io",
            {"count": 0, "gender": "female", "probability": 0.99},
            "Genderize returned an invalid response",
        ),
        (
            "api.genderize.io",
            {"count": 100, "gender": None, "probability": 0.99},
            "Genderize returned an invalid response",
        ),
        (
            "api.agify.io",
            {"age": None},
            "Agify returned an invalid response",
        ),
        (
            "api.nationalize.io",
            {"country": []},
            "Nationalize returned an invalid response",
        ),
    ],
)
def test_invalid_upstream_response_returns_502_and_stores_nothing(
    client: TestClient,
    upstream: Any,
    host: str,
    payload: dict[str, Any],
    message: str,
) -> None:
    upstream.payloads[host] = payload

    response = client.post("/api/profiles", json={"name": "ella"})

    assert response.status_code == 502
    assert response.json() == {"status": "error", "message": message}
    assert client.get("/api/profiles").json()["count"] == 0


def test_upstream_http_error_returns_502(client: TestClient, upstream: Any) -> None:
    upstream.status_codes["api.agify.io"] = 503

    response = client.post("/api/profiles", json={"name": "ella"})

    assert response.status_code == 502
    assert response.json() == {
        "status": "error",
        "message": "Agify returned an invalid response",
    }
    assert client.get("/api/profiles").json()["count"] == 0


def test_malformed_upstream_json_returns_502(client: TestClient, upstream: Any) -> None:
    upstream.raw_responses["api.nationalize.io"] = httpx.Response(200, content=b"not-json")

    response = client.post("/api/profiles", json={"name": "ella"})

    assert response.status_code == 502
    assert response.json() == {
        "status": "error",
        "message": "Nationalize returned an invalid response",
    }


def test_cors_headers_on_success_and_error_responses(client: TestClient) -> None:
    origin = {"Origin": "https://example.com"}

    health = client.get("/health", headers=origin)
    assert health.headers["access-control-allow-origin"] == "*"

    missing = client.get(f"/api/profiles/{uuid4()}", headers=origin)
    assert missing.status_code == 404
    assert missing.headers["access-control-allow-origin"] == "*"

    preflight = client.options(
        "/api/profiles",
        headers={
            **origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "*"


def test_unknown_route_uses_error_envelope(client: TestClient) -> None:
    response = client.get("/not-a-route")

    assert response.status_code == 404
    assert response.json() == {"status": "error", "message": "Not Found"}


def test_all_upstream_requests_include_configured_api_key(
    client: TestClient,
    upstream: Any,
) -> None:
    response = client.post("/api/profiles", json={"name": "ella"})

    assert response.status_code == 201
    assert len(upstream.requests) == 3
    assert {request.url.host for request in upstream.requests} == {
        "api.genderize.io",
        "api.agify.io",
        "api.nationalize.io",
    }
    for request in upstream.requests:
        assert request.url.params.get("apikey") == TEST_API_KEY
    assert TEST_API_KEY not in response.text


def test_httpx_request_logs_redact_api_key(
    client: TestClient,
    upstream: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="httpx"):
        response = client.post("/api/profiles", json={"name": "ella"})

    assert response.status_code == 201
    assert TEST_API_KEY not in caplog.text
    assert "apikey=[REDACTED]" in caplog.text


def test_staging_upstream_http_error_returns_sanitized_diagnostics(
    client_factory: ClientFactory,
    upstream: Any,
) -> None:
    upstream.raw_responses["api.genderize.io"] = httpx.Response(
        429,
        json={"error": "rate limited", "credential": "secret-token"},
        headers={"Authorization": "Bearer secret-header"},
    )

    with client_factory("staging") as staging_client:
        response = staging_client.post("/api/profiles", json={"name": "ella"})

    assert response.status_code == 502
    assert response.json() == {
        "status": "error",
        "message": "Genderize returned an invalid response",
        "diagnostics": {
            "exception_class": "HTTPStatusError",
            "upstream_status_code": 429,
            "error_description": "Upstream returned HTTP 429",
        },
    }
    assert "secret-token" not in response.text
    assert "secret-header" not in response.text


def test_staging_validation_error_does_not_expose_upstream_payload(
    client_factory: ClientFactory,
    upstream: Any,
) -> None:
    upstream.raw_responses["api.genderize.io"] = httpx.Response(
        200,
        json={"count": 100, "gender": "private-payload-value", "probability": 0.99},
    )

    with client_factory("staging") as staging_client:
        response = staging_client.post("/api/profiles", json={"name": "ella"})

    assert response.status_code == 502
    assert response.json() == {
        "status": "error",
        "message": "Genderize returned an invalid response",
        "diagnostics": {
            "exception_class": "ValidationError",
            "upstream_status_code": None,
            "error_description": "Upstream response failed schema validation",
        },
    }
    assert "private-payload-value" not in response.text


def test_production_upstream_error_response_is_unchanged(
    client_factory: ClientFactory,
    upstream: Any,
) -> None:
    upstream.raw_responses["api.genderize.io"] = httpx.Response(
        503,
        json={"error": "unavailable"},
    )

    with client_factory("production") as production_client:
        response = production_client.post("/api/profiles", json={"name": "ella"})

    assert response.status_code == 502
    assert response.json() == {
        "status": "error",
        "message": "Genderize returned an invalid response",
    }


def test_upstream_error_is_logged_with_original_traceback(
    client_factory: ClientFactory,
    upstream: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    upstream.raw_responses["api.genderize.io"] = httpx.Response(
        503,
        json={"error": "unavailable"},
    )

    with client_factory("local") as logging_client:
        with caplog.at_level(logging.ERROR, logger="insightlab.main"):
            response = logging_client.post("/api/profiles", json={"name": "ella"})

    assert response.status_code == 502
    records = [
        record
        for record in caplog.records
        if record.name == "insightlab.main" and record.exc_info is not None
    ]
    assert len(records) == 1
    exc_info = records[0].exc_info
    assert exc_info is not None
    exception = exc_info[1]
    assert isinstance(exception, UpstreamAPIError)
    assert isinstance(exception.__cause__, httpx.HTTPStatusError)
    formatted = logging.Formatter().formatException(exc_info)
    assert "HTTPStatusError" in formatted
    assert "UpstreamAPIError" in formatted
    log_text = caplog.text + "".join(record.exc_text or "" for record in caplog.records)
    assert TEST_API_KEY not in log_text
    assert "apikey=[REDACTED]" in log_text
