"""Runs a real headless browser against a small website served from this machine."""

import asyncio
import base64
import time
from collections.abc import Awaitable, Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

from app.tools.browser_pilot.exceptions import (
    BrowserFailedError,
    ProfileInUseError,
    SessionNotFoundError,
    TooManySessionsError,
    UrlNotAllowedError,
)
from app.tools.browser_pilot.session import BrowserPilot, PilotConfig
from app.tools.browser_pilot.schemas import (
    ActionType,
    ChallengeKind,
    PageSnapshot,
    PilotAction,
    RunStatus,
    StepStatus,
)

PAGES = {
    "/form": """
<title>Apply</title>
<form action="/result">
  <label for="name">Name</label> <input id="name" name="name" value="old">
  <input name="secret" type="password" placeholder="Password" value="hunter2">
  <label>Start <input type="date" name="start"></label>
  <label style="display:block"><input type="checkbox" name="remember" style="display:none">
    Remember me</label>
  <label>Country <select name="country"><option value="bd">Bangladesh</option>
    <option value="in">India</option></select></label>
  <textarea name="letter" aria-label="Letter">Dear</textarea>
  <input type="hidden" name="token" value="t"> <button style="display:none">Hidden</button>
  <button disabled>Disabled</button> <button>Submit</button>
</form>""",
    "/result": """
<title>Result</title><h1>Submitted</h1>
<script>for (const [k, v] of new URLSearchParams(location.search)) {
  const p = document.createElement("p"); p.textContent = `${k}=${v}`; document.body.append(p);
}</script>""",
    # Draws its buttons again on every click, as a JavaScript framework may do.
    "/redraw": """
<div id="app"></div><p id="log"></p>
<script>const draw = () => { app.innerHTML =
  "<button>Save</button><button>Delete</button><button>Delete</button>"; };
document.addEventListener("click", (e) => { log.textContent += e.target.innerText + ";"; draw(); });
draw();</script>""",
    # Moves on only after a slow background request.
    "/login": """
<button onclick="fetch('/slow').then(() => location.href = '/result?in=yes')">Sign in</button>""",
    "/slow": "ok",
    "/shadow": """
<div id="host"></div><iframe src="/inner"></iframe>
<script>host.attachShadow({mode: "open"}).innerHTML = "<button>In shadow</button>";</script>""",
    "/inner": "<button>In frame</button>",
    "/popup": '<a href="/result?tab=new" target="_blank">New tab</a>',
    "/invisible-captcha": '<iframe src="/recaptcha/api2/bframe" hidden></iframe>',
    "/to-private": """
<button onclick="location.href = `http://127.0.0.1:${location.port}/form`">Go</button>""",
    "/captcha-box": '<button>Go</button><iframe src="/recaptcha/api2/anchor"></iframe>',
    "/puzzle": '<button>Go</button><iframe src="/recaptcha/api2/bframe"></iframe>',
    "/recaptcha/api2/bframe": "puzzle",
    "/recaptcha/api2/anchor": "box",
    "/to-blocked": '<a href="/blocked">Next</a><button>Later</button>',
    "/blocked": "<h1>Access denied</h1>",
    "/limited": "Slow down",
    "/set-cookie": "<script>document.cookie = 'login=yes; max-age=3600'</script>",
    "/show-cookie": "<p id=c></p><script>c.textContent = document.cookie</script>",
}
STATUSES = {"/blocked": 403, "/limited": 429}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        path = self.path.split("?")[0]
        if path == "/slow":
            time.sleep(0.8)
        body = PAGES.get(path, "").encode()
        self.send_response(STATUSES.get(path, 200))
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture(scope="module")
def site() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    thread.join()
    server.server_close()


def with_pilot[T](use: Callable[[BrowserPilot], Awaitable[T]], **config: object) -> T:
    async def main() -> T:
        settings = {"pace": 0, "allow_private_urls": True, **config}
        async with BrowserPilot(PilotConfig(**settings)) as pilot:  # type: ignore[arg-type]
            return await use(pilot)

    return asyncio.run(main())


def id_of(page: PageSnapshot, label: str) -> str:
    [component] = [c for c in page.components if c.label == label]
    return component.component_id


def act(
    step: int, action: ActionType, component_id: str | None = None, value: str | None = None
) -> PilotAction:
    return PilotAction(step=step, action=action, component_id=component_id, value=value)


def test_snapshot_lists_only_usable_components_and_hides_passwords(site: str) -> None:
    async def use(pilot: BrowserPilot) -> PageSnapshot:
        return (await pilot.open(f"{site}/form"))[1]

    page = with_pilot(use)

    assert page.title == "Apply"
    assert page.challenge is None
    assert [(c.component_id, c.label) for c in page.components] == [
        ("input_1", "Name"),
        ("input_2", "Password"),
        ("input_3", "Start"),
        ("checkbox_1", "Remember me"),
        ("select_1", "Country"),
        ("input_4", "Letter"),
        ("button_1", "Submit"),
    ]
    assert page.components[0].value == "old"
    assert page.components[1].value is None
    assert page.components[4].options == ["Bangladesh", "India"]
    assert "hunter2" not in page.model_dump_json()


@pytest.mark.parametrize("pace", [0, 0.2])
def test_run_fills_and_submits_a_form(site: str, pace: float) -> None:
    async def use(pilot: BrowserPilot) -> None:
        session_id, page = await pilot.open(f"{site}/form")
        result = await pilot.run(
            session_id,
            [
                act(9, ActionType.CLICK, id_of(page, "Submit")),  # out of order on purpose
                act(1, ActionType.FILL, id_of(page, "Name"), "Rony"),
                act(2, ActionType.FILL, id_of(page, "Password"), "pass"),
                act(3, ActionType.FILL, id_of(page, "Start"), "2027-01-31"),
                act(4, ActionType.CHECK, id_of(page, "Remember me")),
                act(5, ActionType.SELECT, id_of(page, "Country"), "India"),
                act(6, ActionType.TYPE, id_of(page, "Letter"), " team"),
            ],
            with_screenshot=True,
        )

        assert result.status is RunStatus.COMPLETED, result.steps
        assert [step.step for step in result.steps] == [1, 2, 3, 4, 5, 6, 9]
        assert result.title == "Result"
        for line in (
            "name=Rony",
            "secret=pass",
            "start=2027-01-31",
            "remember=on",
            "country=in",
            "letter=Dear team",
        ):
            assert line in result.text
        assert result.screenshot is not None
        assert base64.b64decode(result.screenshot).startswith(b"\x89PNG")

        # The old page's ids must not hit anything on the new page.
        again = await pilot.run(session_id, [act(1, ActionType.CLICK, id_of(page, "Submit"))])
        assert again.status is RunStatus.FAILED
        assert "take a new snapshot" in (again.steps[0].error or "")

    with_pilot(use, pace=pace)


def test_a_failed_step_skips_the_rest(site: str) -> None:
    async def use(pilot: BrowserPilot) -> None:
        session_id, page = await pilot.open(f"{site}/form")
        result = await pilot.run(
            session_id,
            [
                act(1, ActionType.SELECT, id_of(page, "Country"), "Atlantis"),
                act(2, ActionType.CLICK, id_of(page, "Submit")),
            ],
        )
        assert result.status is RunStatus.FAILED
        assert [step.status for step in result.steps] == [StepStatus.FAILED, StepStatus.SKIPPED]
        assert result.steps[0].error == "The dropdown has no such option"
        assert result.title == "Apply"

    with_pilot(use)


def test_redrawn_component_is_found_again_but_lookalikes_are_not_guessed(site: str) -> None:
    async def use(pilot: BrowserPilot) -> None:
        session_id, page = await pilot.open(f"{site}/redraw")
        save = id_of(page, "Save")
        delete = next(c.component_id for c in page.components if c.label == "Delete")
        result = await pilot.run(
            session_id,
            [
                act(1, ActionType.CLICK, save),
                act(2, ActionType.CLICK, save),
                act(3, ActionType.CLICK, delete),
            ],
        )
        assert [step.status for step in result.steps] == ["ok", "ok", "failed"]
        assert "Save;Save;" in result.text
        assert "Delete;" not in result.text
        assert (await pilot.snapshot(session_id)).components[0].component_id == save

    with_pilot(use)


def test_run_waits_for_a_redirect_after_a_background_request(site: str) -> None:
    async def use(pilot: BrowserPilot) -> None:
        session_id, page = await pilot.open(f"{site}/login")
        result = await pilot.run(session_id, [act(1, ActionType.CLICK, id_of(page, "Sign in"))])
        assert "in=yes" in result.text

    with_pilot(use)


def test_shadow_dom_frames_and_new_tabs(site: str) -> None:
    async def use(pilot: BrowserPilot) -> None:
        session_id, page = await pilot.open(f"{site}/shadow")
        result = await pilot.run(
            session_id,
            [
                act(1, ActionType.CLICK, id_of(page, "In shadow")),
                act(2, ActionType.EXTRACT, id_of(page, "In frame")),
                act(3, ActionType.GOTO, value=f"{site}/popup"),
                act(4, ActionType.SCROLL, value="100"),
                act(5, ActionType.WAIT, value="1"),
            ],
        )
        assert result.status is RunStatus.COMPLETED, result.steps
        assert result.steps[1].output == "In frame"

        page = await pilot.snapshot(session_id)
        result = await pilot.run(session_id, [act(1, ActionType.CLICK, id_of(page, "New tab"))])
        assert "tab=new" in result.text

    with_pilot(use)


@pytest.mark.parametrize(
    ("path", "kind", "blocking"),
    [
        ("/invisible-captcha", None, False),
        ("/captcha-box", ChallengeKind.RECAPTCHA, False),
        ("/puzzle", ChallengeKind.RECAPTCHA, True),
        ("/blocked", ChallengeKind.FORBIDDEN, True),
        ("/limited", ChallengeKind.RATE_LIMITED, True),
    ],
)
def test_challenges_are_detected(
    site: str, path: str, kind: ChallengeKind | None, blocking: bool
) -> None:
    async def use(pilot: BrowserPilot) -> PageSnapshot:
        return (await pilot.open(f"{site}{path}"))[1]

    challenge = with_pilot(use).challenge

    assert (challenge.kind if challenge else None) == kind
    assert (challenge.blocking if challenge else False) == blocking


def test_a_challenge_stops_the_run_and_goto_can_leave_it(site: str) -> None:
    async def use(pilot: BrowserPilot) -> None:
        session_id, page = await pilot.open(f"{site}/to-blocked")
        result = await pilot.run(
            session_id,
            [
                act(1, ActionType.CLICK, id_of(page, "Next")),
                act(2, ActionType.CLICK, id_of(page, "Later")),
            ],
        )
        assert result.status is RunStatus.CHALLENGE_DETECTED
        assert [step.status for step in result.steps] == [StepStatus.OK, StepStatus.SKIPPED]

        result = await pilot.run(session_id, [act(1, ActionType.GOTO, value=f"{site}/form")])
        assert result.status is RunStatus.COMPLETED
        assert result.challenge is None

    with_pilot(use)


def test_profile_keeps_cookies_and_opens_once(site: str, tmp_path: Path) -> None:
    async def use(pilot: BrowserPilot) -> None:
        session_id, _ = await pilot.open(f"{site}/set-cookie", profile="me")
        with pytest.raises(ProfileInUseError):
            await pilot.open(f"{site}/form", profile="me")
        await pilot.close(session_id)

        session_id, _ = await pilot.open(f"{site}/show-cookie", profile="me")
        result = await pilot.run(session_id, [act(1, ActionType.EXTRACT)])
        assert result.text == "login=yes"

    with_pilot(use, profile_dir=tmp_path / "profiles")

    assert (tmp_path / "profiles" / "me").stat().st_mode & 0o077 == 0


def test_default_profile_is_used_when_none_is_named(site: str, tmp_path: Path) -> None:
    async def use(pilot: BrowserPilot) -> None:
        await pilot.open(f"{site}/form")
        with pytest.raises(ProfileInUseError):
            await pilot.open(f"{site}/form", profile="techvius")  # same folder on macOS

    with_pilot(use, profile_dir=tmp_path, default_profile="Techvius")

    assert (tmp_path / "Techvius").is_dir()


def test_session_limit_close_and_idle_cleanup(site: str) -> None:
    async def use(pilot: BrowserPilot) -> None:
        session_id, _ = await pilot.open(f"{site}/form")
        with pytest.raises(TooManySessionsError):
            await pilot.open(f"{site}/form")
        await pilot.close(session_id)
        with pytest.raises(SessionNotFoundError):
            await pilot.snapshot(session_id)

        session_id, _ = await pilot.open(f"{site}/form")  # the place is free again
        await pilot.close_idle()
        with pytest.raises(SessionNotFoundError):
            await pilot.snapshot(session_id)

    with_pilot(use, max_sessions=1, idle_seconds=0)


def test_a_page_that_does_not_load_frees_its_place() -> None:
    async def use(pilot: BrowserPilot) -> None:
        for _ in range(2):
            with pytest.raises(BrowserFailedError):
                await pilot.open("http://127.0.0.1:1/")

    with_pilot(use, max_sessions=1)


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "javascript:alert(1)",
        "http://127.0.0.1:8000/",
        "http://localhost/",
        "http://10.0.0.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://2130706433/",  # 127.0.0.1 as one number
        "not a url",
    ],
)
def test_private_and_non_web_urls_are_refused(url: str) -> None:
    async def use(pilot: BrowserPilot) -> None:
        with pytest.raises(UrlNotAllowedError):
            await pilot.open(url)

    with_pilot(use, allow_private_urls=False)


def test_a_page_cannot_lead_to_a_private_address(
    site: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_lookup(_loop: object, host: str, *_: object, **__: object) -> list[object]:
        # "localhost" plays a public website; 127.0.0.1 stays private.
        address = "93.184.216.34" if host == "localhost" else host
        return [(None, None, 0, "", (address, 80))]

    monkeypatch.setattr(asyncio.BaseEventLoop, "getaddrinfo", fake_lookup)

    async def use(pilot: BrowserPilot) -> None:
        url = site.replace("127.0.0.1", "localhost")
        session_id, page = await pilot.open(f"{url}/to-private")
        with pytest.raises(UrlNotAllowedError):
            await pilot.run(session_id, [act(1, ActionType.CLICK, id_of(page, "Go"))])
        assert (await pilot.snapshot(session_id)).url == "about:blank"

    with_pilot(use, allow_private_urls=False)
