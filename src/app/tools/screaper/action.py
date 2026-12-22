"""One step of a form to fill in on a web page: type text, tick a box, press a button."""

from dataclasses import dataclass
from enum import StrEnum


class ActionType(StrEnum):
    """The kind of element an action works on, and so what is done to it."""

    BUTTON = "button"  # click it
    LINK = "link"  # click it
    INPUT = "input"  # type `value` into it
    CHECKBOX = "checkbox"  # tick it
    RADIO = "radio"  # select it
    SELECT = "select"  # pick the option `value` from the dropdown


ACTIONS_NEEDING_VALUE = frozenset({ActionType.INPUT, ActionType.SELECT})


@dataclass(frozen=True)
class Action:
    """`label` is what a user sees: the field's label or placeholder, or the button/link text.

    `delay_ms` is how long to wait, once the previous action is done, before running this one
    (for the first action: once the page has loaded).
    """

    step: int
    type: ActionType
    label: str
    value: str | None = None
    delay_ms: int = 0

    def __post_init__(self) -> None:
        if self.type in ACTIONS_NEEDING_VALUE and self.value is None:
            raise ValueError(f"Step {self.step}: a {self.type} action needs a value")
        if self.delay_ms < 0:
            raise ValueError(f"Step {self.step}: delay_ms must be 0 or more, got {self.delay_ms}")
