from typing import Annotated
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from insightlab.database import get_session
from insightlab.features.profiles.schemas import (
    DuplicateProfileResponse,
    ErrorResponse,
    ProfileCreate,
    ProfileData,
    ProfileListResponse,
    ProfileResponse,
    ProfileSummary,
)
from insightlab.features.profiles.service import (
    create_or_get_profile,
    delete_profile,
    get_profile_by_id,
    list_profiles,
    normalize_name,
)

router = APIRouter(prefix="/api/profiles", tags=["profiles"])


async def get_http_client(request: Request) -> httpx.AsyncClient:
    return request.app.state.http_client


async def get_genderize_api_key(request: Request) -> str:
    return request.app.state.settings.genderize_api_key


@router.post(
    "",
    status_code=201,
    response_model=None,
    responses={
        200: {"model": DuplicateProfileResponse},
        201: {"model": ProfileResponse},
        400: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
    },
)
async def create_profile(
    payload: ProfileCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    http_client: Annotated[httpx.AsyncClient, Depends(get_http_client)],
    api_key: Annotated[str, Depends(get_genderize_api_key)],
) -> JSONResponse:
    name = normalize_name(payload.name)
    if not name:
        raise HTTPException(status_code=400, detail="Name is required")

    profile, created = await create_or_get_profile(session, name, http_client, api_key)
    data = ProfileData.model_validate(profile)

    if created:
        body = ProfileResponse(data=data)
        return JSONResponse(status_code=201, content=body.model_dump(mode="json"))

    body = DuplicateProfileResponse(data=data)
    return JSONResponse(status_code=200, content=body.model_dump(mode="json"))


@router.get("", response_model=ProfileListResponse)
async def get_profiles(
    session: Annotated[AsyncSession, Depends(get_session)],
    gender: str | None = None,
    country_id: str | None = None,
    age_group: str | None = None,
) -> ProfileListResponse:
    profiles = await list_profiles(
        session,
        gender=gender,
        country_id=country_id,
        age_group=age_group,
    )
    data = [ProfileSummary.model_validate(profile) for profile in profiles]
    return ProfileListResponse(count=len(data), data=data)


@router.get(
    "/{profile_id}",
    response_model=ProfileResponse,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def get_profile(
    profile_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ProfileResponse:
    profile = await get_profile_by_id(session, profile_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    return ProfileResponse(data=ProfileData.model_validate(profile))


@router.delete(
    "/{profile_id}",
    status_code=204,
    response_class=Response,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def remove_profile(
    profile_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    deleted = await delete_profile(session, profile_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Profile not found")
    return Response(status_code=204)
