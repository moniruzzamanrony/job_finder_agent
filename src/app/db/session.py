from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

# One engine per process: it owns the connection pool.
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,  # drop dead connections instead of failing a request
    echo=settings.debug,  # log SQL when DEBUG=true
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """One session per request, closed when the request ends."""
    with SessionLocal() as session:
        yield session


DbSession = Annotated[Session, Depends(get_db)]
