import os

# Must be set before the app is imported: tests never touch the real PostgreSQL database.
os.environ["DATABASE_URL"] = "sqlite://"

from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import Base


@pytest.fixture
def db_session() -> Iterator[Session]:
    """A fresh in-memory SQLite database per test. StaticPool keeps one connection,
    so every query in the test sees the same database."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as session:
        yield session
    engine.dispose()
