import json
import subprocess
from typing import Any

import pytest

from app.ai.claude_llm import ClaudeCallError, call

SCHEMA = {"type": "object", "properties": {"title": {"type": "string"}}, "required": ["title"]}


def fake_cli(
    monkeypatch: pytest.MonkeyPatch, stdout: str, returncode: int = 0, stderr: str = ""
) -> dict[str, Any]:
    seen: dict[str, Any] = {}

    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        seen.update(kwargs, command=command)
        return subprocess.CompletedProcess(command, returncode, stdout, stderr)

    monkeypatch.setattr(subprocess, "run", run)
    return seen


def test_returns_structured_output(monkeypatch: pytest.MonkeyPatch) -> None:
    stdout = json.dumps({"is_error": False, "structured_output": {"title": "Dev"}})
    seen = fake_cli(monkeypatch, stdout)

    assert call("the job", "Extract data", "Be brief", SCHEMA) == {"title": "Dev"}
    assert seen["input"] == "the job"
    assert "--system-prompt=Extract data\n\n# Rules\nBe brief" in seen["command"]
    assert f"--json-schema={json.dumps(SCHEMA)}" in seen["command"]
    assert "--tools=" in seen["command"]


@pytest.mark.parametrize(
    ("stdout", "returncode", "stderr", "message"),
    [
        (json.dumps({"is_error": True, "result": "bad model"}), 1, "", "bad model"),
        ("", 1, "invalid schema", "invalid schema"),
        (json.dumps({"is_error": False, "result": "text"}), 0, "", "output_pattern"),
    ],
)
def test_cli_failures(
    monkeypatch: pytest.MonkeyPatch, stdout: str, returncode: int, stderr: str, message: str
) -> None:
    fake_cli(monkeypatch, stdout, returncode, stderr)
    with pytest.raises(ClaudeCallError, match=message):
        call("hi", "system", "rule", SCHEMA)


@pytest.mark.parametrize(
    ("error", "message"),
    [(FileNotFoundError(), "not found"), (subprocess.TimeoutExpired("claude", 1), "within")],
)
def test_cli_does_not_answer(
    monkeypatch: pytest.MonkeyPatch, error: Exception, message: str
) -> None:
    def run(*args: Any, **kwargs: Any) -> None:
        raise error

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(ClaudeCallError, match=message):
        call("hi", "system", "rule", SCHEMA)


def test_rejects_a_pattern_that_is_not_a_schema() -> None:
    with pytest.raises(ValueError, match="JSON Schema"):
        call("hi", "system", "rule", {"title": "string"})
