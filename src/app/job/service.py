import logging
import uuid
from typing import Annotated, BinaryIO

from fastapi import Depends
from pypdf.errors import PdfReadError
from sqlalchemy.orm import Session

from app.db.session import DbSession
from app.job.exceptions import InvalidResumeFileError
from app.job.models import Job
from app.job.schemas import CreateJobRequest, JobResponse
from app.tools.pdf_extractor.extractor import PdfExtractor

logger = logging.getLogger(__name__)


class JobService:
    """Business logic for jobs. Knows nothing about HTTP: it raises app errors."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def create_job(self, file: BinaryIO, create_job_request: CreateJobRequest) -> JobResponse:
        """Save a job with the text of the resume it is for. A new job starts as PENDING."""
        # 1. Read the PDF text, with the URLs behind its links (GitHub, LinkedIn, demos)
        try:
            cv_content = PdfExtractor(file).extract_text()
        except PdfReadError as error:  # not a PDF, empty, damaged or password-protected
            raise InvalidResumeFileError() from error

        # 2. Build the row: request fields -> model columns
        job = Job(
            job_id=str(uuid.uuid4()),  # NOT NULL and unique, so it needs a value
            title=create_job_request.name,  # the API says "name", the model says "title"
            description=create_job_request.description,
            cv_content=cv_content,
            # status is left out: the model's default sets it to PENDING
        )

        # 3. Save
        self._db.add(job)
        self._db.commit()  # INSERT INTO jobs ... runs here
        self._db.refresh(job)  # load columns the database filled in, such as created_at

        logger.info("Created job %s with %d characters of resume text", job.job_id, len(cv_content))

        # 4. Response, built by hand because the model's "title" is the API's "name"
        return JobResponse(
            job_id=job.job_id,
            name=job.title,
            description=job.description or "",  # the column allows NULL, the response is str
            cv_content=job.cv_content,
            status=job.status,
        )

    def get_all_jobs(self) -> list[JobResponse]:
        """Retrieve all jobs from the database and return them as a list of JobResponse objects."""
        jobs = self._db.query(Job).all()
        return [
            JobResponse(
                job_id=job.job_id,
                name=job.title,
                description=job.description or "",
                cv_content=job.cv_content,
                status=job.status,
            )
            for job in jobs
        ]


def get_job_service(db: DbSession) -> JobService:
    # Not cached: the service holds this request's database session.
    return JobService(db=db)


JobServiceDep = Annotated[JobService, Depends(get_job_service)]
