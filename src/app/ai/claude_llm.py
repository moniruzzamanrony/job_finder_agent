"""Calls Claude through the Claude Code CLI in headless mode (`claude -p`).

Uses the login of the CLI installed on this machine, so no API key is needed here.
"""

import json
import subprocess
import tempfile
from http import HTTPStatus
from typing import Any

from app.core.config import get_settings
from app.core.exceptions import AppError


class ClaudeCallError(AppError):
    """The Claude CLI could not start, timed out or answered with an error."""

    status_code = HTTPStatus.BAD_GATEWAY
    code = "claude_call_failed"


def call(
    user_prompt: str, system_prompt: str, rule: str, output_pattern: dict[str, Any]
) -> dict[str, Any]:
    """Ask Claude and return its answer as a dict matching output_pattern.

    output_pattern is a JSON Schema for an object, e.g. SomePydanticModel.model_json_schema().
    Blocks until Claude answers: from async code, use asyncio.to_thread.
    """
    # An example such as {"title": "string"} is not a schema, so Claude would not follow it.
    if output_pattern.get("type") != "object":
        raise ValueError('output_pattern must be a JSON Schema with "type": "object"')

    settings = get_settings()
    # --flag=value, so a prompt starting with "-" is not read as another flag.
    command = [
        "claude",
        "--print",
        "--output-format=json",
        "--safe-mode",  # ignore this machine's CLAUDE.md, hooks, plugins and MCP servers
        "--tools=",  # no tools: prompts may hold scraped text, which must not run anything
        "--no-session-persistence",
        f"--system-prompt={system_prompt}\n\n# Rules\n{rule}",
        f"--json-schema={json.dumps(output_pattern)}",
    ]
    if settings.claude_model:
        command.append(f"--model={settings.claude_model}")

    try:
        completed = subprocess.run(
            command,
            input=user_prompt,  # stdin, because a long prompt can exceed the argument limit
            capture_output=True,
            encoding="utf-8",
            timeout=settings.claude_timeout_seconds,
            cwd=tempfile.gettempdir(),  # keep this project out of Claude's context
            check=False,
        )
    except FileNotFoundError as error:
        raise ClaudeCallError("Claude Code CLI not found: install it and add it to PATH") from error
    except subprocess.TimeoutExpired as error:
        raise ClaudeCallError(
            f"Claude did not answer within {settings.claude_timeout_seconds:g} seconds"
        ) from error

    try:
        response = json.loads(completed.stdout)
    except json.JSONDecodeError as error:  # e.g. a rejected flag: plain text on stderr
        detail = completed.stderr.strip() or completed.stdout.strip() or "no output"
        raise ClaudeCallError(f"Claude CLI failed: {detail}") from error

    if completed.returncode != 0 or response.get("is_error"):
        detail = response.get("result") or response.get("subtype") or "unknown error"
        raise ClaudeCallError(f"Claude CLI failed: {detail}")

    output = response.get("structured_output")
    if not isinstance(output, dict):
        raise ClaudeCallError("Claude did not return output matching output_pattern")
    return output
