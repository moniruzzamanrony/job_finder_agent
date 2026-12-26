from typing import Annotated, Self

from pydantic import BaseModel, Field, model_validator

from app.tools.browser_pilot.schemas import PageSnapshot, PilotAction


class OpenSessionRequest(BaseModel):
    url: str = Field(max_length=2_000, examples=["https://example.com"])
    # Becomes a folder name, so only safe characters.
    profile: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,50}$")] | None = Field(
        default=None,
        description="Keeps cookies and logins under this name. Default: BROWSER_PROFILE",
        examples=[None],
    )


class PlanActionsRequest(BaseModel):
    url: str = Field(max_length=2_000, examples=["https://example.com/login"])
    # repr=False: a goal can hold a password, so it must not end up in a log.
    goal: str = Field(
        min_length=1,
        max_length=2_000,
        repr=False,
        description="What to do on the page, in plain language",
        examples=["login by username: sxd and pass: 1234"],
    )


class SessionResponse(PageSnapshot):
    session_id: str


class RunActionsRequest(BaseModel):
    actions: list[PilotAction] = Field(min_length=1, max_length=100)
    screenshot: bool = Field(default=False, description="Return a screenshot of the last page")

    @model_validator(mode="after")
    def check_steps(self) -> Self:
        steps = [action.step for action in self.actions]
        if len(set(steps)) != len(steps):
            raise ValueError("every action needs its own step number")
        return self
