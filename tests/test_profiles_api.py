from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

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
