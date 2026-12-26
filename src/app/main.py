from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.browser_pilot.dependencies import create_browser_pilot
from app.browser_pilot.router import browser_pilot_router
from app.core.config import get_settings
from app.core.exception_handlers import register_exception_handlers
from app.db.models import Base
from app.db.session import engine
from app.job.router import job_router
from app.job_collector.router import job_collector_router

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Runs once when the server starts (before yield) and once when it stops (after)."""
    # Create every table in app/db/models.py that doesn't exist yet. create_all never
    # changes or drops an existing table: a new column on an existing table needs
    # ALTER TABLE by hand (or the table dropped, which deletes its rows).
    Base.metadata.create_all(engine)
    # Starts no browser until the first session is opened; closes them all on shutdown.
    async with create_browser_pilot(settings) as pilot:
        app.state.browser_pilot = pilot
        yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    debug=settings.debug,
    lifespan=lifespan,
)

register_exception_handlers(app)

app.include_router(job_router, prefix="/api/v1")
app.include_router(job_collector_router, prefix="/api/v1")
app.include_router(browser_pilot_router, prefix="/api/v1")


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "Welcome to the Job Finder Agent Backend!"}


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "healthy"}


def run() -> None:
    """Entry point for the `job-finder-agent-backend` command in pyproject.toml."""
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=settings.debug)
