import os

# Must be set before the app is imported: tests never touch the real PostgreSQL database.
os.environ["DATABASE_URL"] = "sqlite://"

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import Base
from app.main import app
from app.profile.dependencies import get_profile_service
from app.job.service import ProfileService

MAX_IMAGE_BYTES = 1024 * 1024  # 1 MB keeps the "too large" test fast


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


@pytest.fixture
def image_dir(tmp_path: Path) -> Path:
    return tmp_path / "profile-images"


@pytest.fixture
def profile_service(db_session: Session, image_dir: Path) -> ProfileService:
    return ProfileService(db=db_session, image_dir=image_dir, max_image_bytes=MAX_IMAGE_BYTES)


@pytest.fixture
def client(profile_service: ProfileService) -> Iterator[TestClient]:
    app.dependency_overrides[get_profile_service] = lambda: profile_service
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
