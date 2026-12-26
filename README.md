# Job Finder Agent Backend

FastAPI backend for the Job Finder Agent. Requires Python 3.15, [uv](https://docs.astral.sh/uv/)
and PostgreSQL.

## Setup

```bash
uv sync                      # create .venv and install dependencies
cp .env.example .env         # then set DATABASE_URL and other values
```

Create the database named in `DATABASE_URL` (`CREATE DATABASE job_finder_agent;`). The app
creates its tables itself when it starts.

## Run

```bash
uv run job-finder-agent-backend            # uses HOST, PORT and DEBUG from .env
uv run uvicorn app.main:app --reload       # or run uvicorn directly
```

API docs: http://127.0.0.1:8000/docs

## API

| Method | Path                                | What it does                            |
| ------ | ----------------------------------- | --------------------------------------- |
| POST   | `/api/v1/profiles`                  | Create a profile                        |
| GET    | `/api/v1/profiles/{id}`             | Get a profile                           |
| PATCH  | `/api/v1/profiles/{id}`             | Change only the fields sent             |
| PUT    | `/api/v1/profiles/{id}/image`       | Upload or replace the image (JPEG, PNG) |
| GET    | `/api/v1/profiles/{id}/image`       | Download the image                      |

### Browser pilot

Drives a real browser. Install it once with `uv run playwright install chromium`.

| Method | Path                                            | What it does                          |
| ------ | ----------------------------------------------- | ------------------------------------- |
| POST   | `/api/v1/browser_pilot/sessions`                | Open a URL, list its components       |
| POST   | `/api/v1/browser_pilot/sessions/plan`           | Plan actions for a goal with Claude   |
| GET    | `/api/v1/browser_pilot/sessions/{id}/snapshot`  | List the components again             |
| POST   | `/api/v1/browser_pilot/sessions/{id}/run`       | Run actions on the components         |
| DELETE | `/api/v1/browser_pilot/sessions/{id}`           | Close the browser                     |

Opening a URL returns each button, link and field with a `component_id`. Send those ids back:

```json
{"actions": [
  {"step": 1, "component_id": "input_1", "action": "fill", "value": "hello"},
  {"step": 2, "component_id": "button_1", "action": "click"}
]}
```

- Actions: `click`, `fill`, `type`, `select`, `check`, `uncheck`, `hover`, `press`, `scroll`,
  `wait`, `goto`, `screenshot`, `extract`.
- When an action leads to another page, take a new snapshot before the next run.
- A CAPTCHA or block page stops the run with status `challenge_detected`. It is never solved.
- Sessions live in the memory of one server process and close after `BROWSER_IDLE_MINUTES`. Run
  a single worker. A named `profile` keeps its cookies on disk for later sessions.
- The API has no login. Don't expose it to a network: a caller can use every saved profile.

Settings start with `BROWSER_`: see `.env.example`. `BROWSER_PROFILE` is the pilot's own profile,
stored in `BROWSER_PROFILE_DIR`; it does not share logins with the profile of the same name in
your Chrome. Sign in once in the window it opens. One profile can be open in one session only.

Every error has the same shape: `{"detail": "...", "code": "..."}`. Validation errors also
carry an `errors` list.

## Check your work

```bash
uv run ruff format .     # format
uv run ruff check .      # lint (add --fix to fix what it can)
uv run mypy              # type check
uv run pytest            # tests: in-memory SQLite, no PostgreSQL needed
```

## Database changes

On startup, `main.py` runs SQLAlchemy's `Base.metadata.create_all()`, which creates every
table in `db/models.py` that doesn't exist yet.

It never changes an existing table. After adding, renaming or changing a column, either
`ALTER TABLE` by hand or drop the table so it is created again on the next start (this deletes
its rows):

```sql
DROP TABLE jobs;
```

## Layout

```
src/app/
├── main.py                 # creates the FastAPI app, registers handlers and routers
├── core/                   # app-wide pieces with no feature logic
│   ├── config.py           # Settings, read from environment variables and .env
│   ├── exceptions.py       # AppError and its HTTP-status subclasses
│   └── exception_handlers.py  # one JSON error shape for every error
├── db/
│   ├── session.py          # engine, sessions, DbSession dependency
│   ├── base.py             # Base / BaseModel for tables (id, created_at, updated_at)
│   └── models.py           # imports every feature's tables, for create_all and tests
├── browser_pilot/          # HTTP endpoints of the browser pilot
├── tools/
│   └── browser_pilot/      # the engine: sessions, snapshots, actions, bot-check detection
├── schemas/
│   └── base.py             # BaseSchema for responses (reads ORM objects)
└── profile/                # one package per feature
    ├── router.py           # HTTP endpoints only
    ├── service.py          # business logic, no HTTP
    ├── models.py           # database tables
    ├── schemas.py          # request and response models
    ├── dependencies.py     # builds the service for each request
    ├── exceptions.py       # feature errors, built on core/exceptions.py
    └── constants.py
tests/                      # mirrors src/app/
```

To add a feature, copy the shape of `profile/`, add its tables to `db/models.py`, include its
router in `main.py`. Its tables are created on the next start.

Uploaded images are stored in `local-data/profile-images/`, which Git ignores.
