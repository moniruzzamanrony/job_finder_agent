"""Base classes for database tables. Pydantic schemas build on app/schemas/base.py."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, MetaData, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Predictable constraint names (e.g. uq_profiles_email, uq_skills_profile_id_name),
# which Alembic migrations rely on.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",  # every column, joined by _
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    # Bind the naming convention to all tables so constraint names stay consistent.
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class BaseModel(Base):
    """Columns every table gets. Abstract: no table is created for this class itself.

    Not to be confused with pydantic's BaseModel: never import both into one file.
    """

    __abstract__ = True

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
