from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile

from app.job.schemas import CreateJobRequest, JobResponse
from app.job.service import JobServiceDep

job_router = APIRouter(prefix="/jobs", tags=["Jobs"])


@job_router.get("/")
def get_all_jobs(job_service: JobServiceDep) -> list[JobResponse]:
    return job_service.get_all_jobs()


@job_router.post("/")
def create_job(
    # A file upload is sent as multipart/form-data, so the other fields are form fields, not JSON.
    # Form(), not Body(): Body() next to a File rejects every request with 422.
    body: Annotated[CreateJobRequest, Form()],
    resume: Annotated[UploadFile, File(description="Resume as PDF")],
    job_service: JobServiceDep,
) -> JobResponse:
    return job_service.create_job(file=resume.file, create_job_request=body)
