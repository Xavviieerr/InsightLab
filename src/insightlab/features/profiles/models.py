from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Float, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from insightlab.database import Base


class Profile(Base):
    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint("gender IN ('male', 'female')", name="ck_profiles_gender"),
        CheckConstraint("age >= 0", name="ck_profiles_age"),
        CheckConstraint("sample_size > 0", name="ck_profiles_sample_size"),
        CheckConstraint(
            "gender_probability >= 0 AND gender_probability <= 1",
            name="ck_profiles_gender_probability",
        ),
        CheckConstraint(
            "country_probability >= 0 AND country_probability <= 1",
            name="ck_profiles_country_probability",
        ),
        CheckConstraint(
            "age_group IN ('child', 'teenager', 'adult', 'senior')",
            name="ck_profiles_age_group",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid7)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    name_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True, index=True)
    gender: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    gender_probability: Mapped[float] = mapped_column(Float, nullable=False)
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False)
    age: Mapped[int] = mapped_column(Integer, nullable=False)
    age_group: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    country_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    country_probability: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        index=True,
    )
