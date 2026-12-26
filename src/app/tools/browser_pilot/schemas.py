"""What goes into the browser pilot (actions) and what comes out (components, results)."""

from enum import StrEnum
from typing import Self

from pydantic import BaseModel, Field, model_validator

MAX_WAIT_MS = 30_000


class ActionType(StrEnum):
    CLICK = "click"
    FILL = "fill"  # replace the field's text with `value`
    TYPE = "type"  # add `value` after the text already in the field
    SELECT = "select"  # pick the dropdown option whose text or value is `value`
    CHECK = "check"
    UNCHECK = "uncheck"
    HOVER = "hover"
    PRESS = "press"  # press the key `value`, e.g. "Enter"
    SCROLL = "scroll"  # to the component, or by `value` pixels (negative: up)
    WAIT = "wait"  # `value` milliseconds
    GOTO = "goto"  # open the URL `value`
    SCREENSHOT = "screenshot"  # of the component, or of the visible page
    EXTRACT = "extract"  # text of the component, or of the whole page


NEEDS_COMPONENT = frozenset(
    {
        ActionType.CLICK,
        ActionType.FILL,
        ActionType.TYPE,
        ActionType.SELECT,
        ActionType.CHECK,
        ActionType.UNCHECK,
        ActionType.HOVER,
    }
)
NEEDS_VALUE = frozenset(
    {
        ActionType.FILL,
        ActionType.TYPE,
        ActionType.SELECT,
        ActionType.PRESS,
        ActionType.WAIT,
        ActionType.GOTO,
    }
)


class PilotAction(BaseModel):
    step: int = Field(ge=1)
    action: ActionType
    url: str | None = Field(default=None, description="The URL of the page")
    component_id: str | None = Field(default=None, description="An id from the latest snapshot")
    # repr=False: a value can be a password, so it must not end up in a log.
    value: str | None = Field(default=None, max_length=20_000, repr=False)
    delay_ms: int = Field(default=0, ge=0, le=MAX_WAIT_MS, description="Wait before this step")

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if self.action in NEEDS_COMPONENT and self.component_id is None:
            raise ValueError(f"step {self.step}: {self.action} needs a component_id")
        if self.action in NEEDS_VALUE and self.value is None:
            raise ValueError(f"step {self.step}: {self.action} needs a value")
        if self.action is ActionType.WAIT and not 0 <= self.number() <= MAX_WAIT_MS:
            raise ValueError(f"step {self.step}: wait must be 0 to {MAX_WAIT_MS} milliseconds")
        if self.action is ActionType.SCROLL and self.value is not None:
            self.number()
        return self

    def number(self) -> int:
        try:
            return int(self.value or "")
        except ValueError:
            raise ValueError(f"step {self.step}: {self.action} needs a whole number") from None


class Component(BaseModel):
    """An element a user can interact with. Password values are never included."""

    component_id: str
    role: str
    tag: str
    label: str
    type: str | None = None
    name: str | None = None
    placeholder: str | None = None
    href: str | None = None
    value: str | None = None
    checked: bool | None = None
    options: list[str] | None = None  # a dropdown's choices


class ChallengeKind(StrEnum):
    CLOUDFLARE = "cloudflare"
    TURNSTILE = "turnstile"
    RECAPTCHA = "recaptcha"
    HCAPTCHA = "hcaptcha"
    FORBIDDEN = "forbidden"  # HTTP 403
    RATE_LIMITED = "rate_limited"  # HTTP 429


class Challenge(BaseModel):
    """A bot check on the page. The pilot reports it and never tries to solve it."""

    kind: ChallengeKind
    # False: a CAPTCHA box sits in the page. Other parts work, but its form may be refused.
    blocking: bool


class PageSnapshot(BaseModel):
    url: str
    title: str
    challenge: Challenge | None
    components: list[Component]


class StepStatus(StrEnum):
    OK = "ok"
    FAILED = "failed"
    SKIPPED = "skipped"  # an earlier step failed or hit a challenge


class StepResult(BaseModel):
    step: int
    action: ActionType
    component_id: str | None
    status: StepStatus
    error: str | None = None
    output: str | None = None  # extract: the text; screenshot: a base64 PNG
    duration_ms: int = 0


class RunStatus(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"
    CHALLENGE_DETECTED = "challenge_detected"


class RunResult(BaseModel):
    status: RunStatus
    steps: list[StepResult]
    url: str
    title: str
    text: str
    challenge: Challenge | None
    screenshot: str | None = None  # base64 PNG
