import asyncio

import httpx
import pytest

from insightlab.features.profiles.external_apis import (
    NationalizeCountry,
    UpstreamAPIError,
    fetch_upstream_profile,
    select_highest_probability_country,
    upstream_error_diagnostics,
)

TEST_API_KEY = "test-api-key"


def test_selects_country_with_highest_probability() -> None:
    country = select_highest_probability_country(
        [
            NationalizeCountry(country_id="GB", probability=0.2),
            NationalizeCountry(country_id="NG", probability=0.8),
            NationalizeCountry(country_id="US", probability=0.4),
        ]
    )

    assert country.country_id == "NG"


def test_all_upstream_requests_include_api_key(upstream) -> None:
    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream.handle)) as client:
            await fetch_upstream_profile(client, "ella", TEST_API_KEY)

    asyncio.run(run())

    assert {request.url.host for request in upstream.requests} == {
        "api.genderize.io",
        "api.agify.io",
        "api.nationalize.io",
    }
    for request in upstream.requests:
        assert request.url.params.get("name") == "ella"
        assert request.url.params.get("apikey") == TEST_API_KEY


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
def test_invalid_upstream_payloads_are_rejected(
    upstream,
    host: str,
    payload: dict,
    message: str,
) -> None:
    upstream.payloads[host] = payload

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream.handle)) as client:
            with pytest.raises(UpstreamAPIError, match=message):
                await fetch_upstream_profile(client, "ella", TEST_API_KEY)

    asyncio.run(run())


def test_upstream_http_errors_are_rejected(upstream) -> None:
    upstream.status_codes["api.agify.io"] = 500

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream.handle)) as client:
            with pytest.raises(
                UpstreamAPIError,
                match="Agify returned an invalid response",
            ):
                await fetch_upstream_profile(client, "ella", TEST_API_KEY)

    asyncio.run(run())


def test_diagnostics_for_connection_error_do_not_expose_exception_text() -> None:
    try:
        raise httpx.ConnectError("https://user:password@example.com?token=secret")
    except httpx.ConnectError as cause:
        try:
            raise UpstreamAPIError("Genderize") from cause
        except UpstreamAPIError as wrapped:
            diagnostics = upstream_error_diagnostics(wrapped)

    assert diagnostics == {
        "exception_class": "ConnectError",
        "upstream_status_code": None,
        "error_description": "Could not connect to upstream",
    }


def test_provider_failures_are_reported_in_deterministic_order(upstream) -> None:
    upstream.payloads["api.genderize.io"] = {"count": 0, "gender": None}
    upstream.payloads["api.agify.io"] = {"age": None}

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream.handle)) as client:
            with pytest.raises(
                UpstreamAPIError,
                match="Genderize returned an invalid response",
            ):
                await fetch_upstream_profile(client, "ella", TEST_API_KEY)

    asyncio.run(run())
