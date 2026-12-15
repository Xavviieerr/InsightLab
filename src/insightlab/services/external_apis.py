from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

GENDERIZE_URL = "https://api.genderize.io"
AGIFY_URL = "https://api.agify.io"
NATIONALIZE_URL = "https://api.nationalize.io"

PROVIDER_NAMES = ("Genderize", "Agify", "Nationalize")


class UpstreamAPIError(Exception):
    def __init__(self, provider: str) -> None:
        self.provider = provider
        super().__init__(f"{provider} returned an invalid response")


class GenderizeResponse(BaseModel):
    count: int = Field(gt=0)
    gender: Literal["male", "female"]
    probability: float = Field(ge=0, le=1)


class AgifyResponse(BaseModel):
    age: int = Field(ge=0)


class NationalizeCountry(BaseModel):
    country_id: str = Field(min_length=1)
    probability: float = Field(ge=0, le=1)


class NationalizeResponse(BaseModel):
    country: list[NationalizeCountry] = Field(min_length=1)


@dataclass(frozen=True)
class UpstreamProfileData:
    gender: str
    gender_probability: float
    sample_size: int
    age: int
    country_id: str
    country_probability: float


def select_highest_probability_country(
    countries: list[NationalizeCountry],
) -> NationalizeCountry:
    return max(countries, key=lambda country: country.probability)


async def _get_model(
    client: httpx.AsyncClient,
    provider: str,
    url: str,
    name: str,
    model: type[BaseModel],
) -> BaseModel:
    try:
        response = await client.get(url, params={"name": name})
        response.raise_for_status()
        return model.model_validate(response.json())
    except (httpx.HTTPError, ValueError, ValidationError) as exc:
        raise UpstreamAPIError(provider) from exc


async def fetch_upstream_profile(
    client: httpx.AsyncClient,
    name: str,
) -> UpstreamProfileData:
    results = await asyncio.gather(
        _get_model(client, "Genderize", GENDERIZE_URL, name, GenderizeResponse),
        _get_model(client, "Agify", AGIFY_URL, name, AgifyResponse),
        _get_model(client, "Nationalize", NATIONALIZE_URL, name, NationalizeResponse),
        return_exceptions=True,
    )

    for provider, result in zip(PROVIDER_NAMES, results, strict=True):
        if isinstance(result, BaseException):
            if isinstance(result, UpstreamAPIError):
                raise result
            raise UpstreamAPIError(provider) from result

    genderize = results[0]
    agify = results[1]
    nationalize = results[2]
    assert isinstance(genderize, GenderizeResponse)
    assert isinstance(agify, AgifyResponse)
    assert isinstance(nationalize, NationalizeResponse)

    country = select_highest_probability_country(nationalize.country)
    return UpstreamProfileData(
        gender=genderize.gender,
        gender_probability=genderize.probability,
        sample_size=genderize.count,
        age=agify.age,
        country_id=country.country_id.upper(),
        country_probability=country.probability,
    )
