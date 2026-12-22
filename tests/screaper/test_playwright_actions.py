import asyncio
import time
from pathlib import Path

import pytest

from app.tools.screaper.action import Action, ActionType
from app.tools.screaper.playwright import run_actions

FORM_HTML = """
<form action="result.html" method="get">
  <label for="name">Name</label> <input id="name" name="name">
  <input name="email" placeholder="Email">
  <label><input type="checkbox" name="remember" value="yes"> Remember me</label>
  <label><input type="radio" name="kind" value="full-time"> Full time</label>
  <label><input type="radio" name="kind" value="part-time"> Part time</label>
  <label for="country">Country</label>
  <select id="country" name="country"><option>Bangladesh</option><option>India</option></select>
  <button type="submit">Submit</button>
</form>
"""

# Writes each submitted field as "name=value" so the test can see what the form sent.
RESULT_HTML = """
<h1>Submitted</h1>
<script>
  for (const [key, value] of new URLSearchParams(location.search)) {
    const line = document.createElement("p");
    line.textContent = `${key}=${value}`;
    document.body.append(line);
  }
</script>
"""


def test_run_actions_fills_form_and_returns_next_page_text(tmp_path: Path) -> None:
    (tmp_path / "form.html").write_text(FORM_HTML)
    (tmp_path / "result.html").write_text(RESULT_HTML)
    actions = [
        # Out of order on purpose: run_actions sorts by step.
        Action(step=6, type=ActionType.BUTTON, label="Submit"),
        Action(step=1, type=ActionType.INPUT, label="Name", value="Rony"),
        Action(step=2, type=ActionType.INPUT, label="Email", value="rony@example.com"),
        Action(step=3, type=ActionType.CHECKBOX, label="Remember me"),
        Action(step=4, type=ActionType.RADIO, label="Part time"),
        Action(step=5, type=ActionType.SELECT, label="Country", value="India"),
    ]

    text = asyncio.run(run_actions((tmp_path / "form.html").as_uri(), actions))
    print(text)  # shown with `pytest -s`

    assert "Submitted" in text
    assert "name=Rony" in text
    assert "email=rony@example.com" in text
    assert "remember=yes" in text
    assert "kind=part-time" in text
    assert "country=India" in text


@pytest.mark.parametrize("action_type", [ActionType.INPUT, ActionType.SELECT])
def test_action_without_value_is_rejected(action_type: ActionType) -> None:
    with pytest.raises(ValueError, match="needs a value"):
        Action(step=1, type=action_type, label="Name")


def test_action_with_negative_delay_is_rejected() -> None:
    with pytest.raises(ValueError, match="delay_ms"):
        Action(step=1, type=ActionType.BUTTON, label="Submit", delay_ms=-1)


def test_run_actions_waits_delay_before_action(tmp_path: Path) -> None:
    (tmp_path / "form.html").write_text(FORM_HTML)
    (tmp_path / "result.html").write_text(RESULT_HTML)
    delay_ms = 500
    actions = [
        Action(step=1, type=ActionType.INPUT, label="Name", value="Rony"),
        Action(step=2, type=ActionType.BUTTON, label="Submit", delay_ms=delay_ms),
    ]

    started = time.perf_counter()
    text = asyncio.run(run_actions((tmp_path / "form.html").as_uri(), actions))
    elapsed_ms = (time.perf_counter() - started) * 1000

    assert "name=Rony" in text
    assert elapsed_ms >= delay_ms
