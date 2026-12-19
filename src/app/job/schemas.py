from pydantic import BaseModel, Field


class CreateJobRequest(BaseModel):
    """Form fields for creating a job, sent as multipart/form-data next to the resume file."""

    name: str = Field(min_length=1, max_length=255, description="The name of the job.")
    description: str = Field(min_length=1, description="The job post text.")


class JobResponse(BaseModel):
    """The job data returned in responses."""

    job_id: str = Field(description="The unique ID of the job.")
    name: str = Field(description="The name of the job.")
    description: str = Field(description="The job post text.")
    cv_content: str = Field(description="The content of the CV.")
    status: str = Field(description="The status of the job.")
