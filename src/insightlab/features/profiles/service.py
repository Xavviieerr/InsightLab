import unicodedata
from uuid import UUID

import httpx
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from insightlab.features.profiles.external_apis import fetch_upstream_profile
from insightlab.features.profiles.models import Profile


def normalize_name(name: str) -> str:
    return unicodedata.normalize("NFKC", name).strip()


def make_name_key(name: str) -> str:
    return normalize_name(name).casefold()


def classify_age_group(age: int) -> str:
    if age <= 12:
        return "child"
    if age <= 19:
        return "teenager"
    if age <= 59:
        return "adult"
    return "senior"


async def _find_by_name_key(session: AsyncSession, name_key: str) -> Profile | None:
    return await session.scalar(select(Profile).where(Profile.name_key == name_key))


async def create_or_get_profile(
    session: AsyncSession,
    name: str,
    http_client: httpx.AsyncClient,
    api_key: str,
) -> tuple[Profile, bool]:
    normalized_name = normalize_name(name)
    name_key = make_name_key(normalized_name)

    existing = await _find_by_name_key(session, name_key)
    if existing is not None:
        return existing, False

    upstream = await fetch_upstream_profile(http_client, normalized_name, api_key)
    profile = Profile(
        name=normalized_name,
        name_key=name_key,
        gender=upstream.gender,
        gender_probability=upstream.gender_probability,
        sample_size=upstream.sample_size,
        age=upstream.age,
        age_group=classify_age_group(upstream.age),
        country_id=upstream.country_id,
        country_probability=upstream.country_probability,
    )
    session.add(profile)

    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        existing = await _find_by_name_key(session, name_key)
        if existing is None:
            raise
        return existing, False

    await session.refresh(profile)
    return profile, True


async def get_profile_by_id(session: AsyncSession, profile_id: UUID) -> Profile | None:
    return await session.get(Profile, profile_id)


async def list_profiles(
    session: AsyncSession,
    *,
    gender: str | None = None,
    country_id: str | None = None,
    age_group: str | None = None,
) -> list[Profile]:
    statement = select(Profile).order_by(Profile.created_at.asc(), Profile.id.asc())

    if gender and gender.strip():
        statement = statement.where(func.lower(Profile.gender) == gender.strip().lower())
    if country_id and country_id.strip():
        statement = statement.where(func.lower(Profile.country_id) == country_id.strip().lower())
    if age_group and age_group.strip():
        statement = statement.where(func.lower(Profile.age_group) == age_group.strip().lower())

    profiles = await session.scalars(statement)
    return list(profiles)


async def delete_profile(session: AsyncSession, profile_id: UUID) -> bool:
    profile = await session.get(Profile, profile_id)
    if profile is None:
        return False

    await session.delete(profile)
    await session.commit()
    return True
