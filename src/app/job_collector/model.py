import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import BaseModel
from app.db.types import JsonDocument


class ApplyModeType(StrEnum):
    URL = "url"
    EMAIL = "email"


class JobCollectorModel(BaseModel):
    __tablename__ = "job_collector"
    __table_args__ = (UniqueConstraint("source_portal", "job_url"),)

    source_portal: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    job_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    job_title: Mapped[str] = mapped_column(String(255), nullable=False)
    # The job exactly as the portal sent it, unparsed: every portal has its own fields.
    raw_response: Mapped[dict[str, Any]] = mapped_column(JsonDocument, nullable=False)
    application_deadline: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    search_keyword: Mapped[str] = mapped_column(String(255), nullable=False)

    apply_modes: Mapped[list[ApplyMode]] = relationship(
        back_populates="job_collector", cascade="all, delete-orphan"
    )


class ApplyMode(BaseModel):
    __tablename__ = "apply_modes"

    job_collector_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("job_collector.id", ondelete="CASCADE"), nullable=False
    )
    mode: Mapped[ApplyModeType] = mapped_column(Enum(ApplyModeType), nullable=False)
    apply_email: Mapped[str | None] = mapped_column(String(255), nullable=True)  # mode == EMAIL
    apply_url: Mapped[str | None] = mapped_column(Text, nullable=True)  # mode == URL
    apply_instruction: Mapped[str | None] = mapped_column(Text, nullable=True)

    job_collector: Mapped[JobCollectorModel] = relationship(back_populates="apply_modes")
