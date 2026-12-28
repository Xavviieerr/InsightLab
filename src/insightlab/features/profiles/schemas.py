from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer


class ProfileCreate(BaseModel):
    name: str


class ProfileData(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    gender: str
    gender_probability: float
    sample_size: int
    age: int
    age_group: str
    country_id: str
    country_probability: float
    created_at: datetime

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class ProfileSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    gender: str
    age: int
    age_group: str
    country_id: str


class ProfileResponse(BaseModel):
    status: Literal["success"] = "success"
    data: ProfileData


class DuplicateProfileResponse(BaseModel):
    status: Literal["success"] = "success"
    message: Literal["Profile already exists"] = "Profile already exists"
    data: ProfileData


class ProfileListResponse(BaseModel):
    status: Literal["success"] = "success"
    count: int
    data: list[ProfileSummary]


class ErrorResponse(BaseModel):
    status: Literal["error"] = "error"
    message: str = Field(min_length=1)
