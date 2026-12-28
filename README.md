# InsightLab

InsightLab is a FastAPI service that enriches a name with data from the
Genderize, Agify, and Nationalize APIs, classifies the result, stores it in
PostgreSQL, and exposes it through a REST API.

## Architecture

The application uses a feature-based structure. Each business feature owns its
routes, business logic, database models, request/response schemas, and
feature-specific external integrations, while shared infrastructure stays
outside feature modules.

- `src/insightlab/main.py`: application creation, lifespan, middleware,
  exception handlers, and router registration.
- `src/insightlab/config.py`: application settings and environment configuration.
- `src/insightlab/database.py`: shared async SQLAlchemy engine, session factory,
  and database dependencies.
- `src/insightlab/features/profiles/`: the profiles feature (router, service,
  models, schemas, and external API integrations).
- `tests/features/profiles/`: feature-oriented tests for the profiles API,
  business logic, and external integrations.

See `docs/ENGINEERING_GUIDELINES.md` for the architecture and engineering
standards, and `AGENTS.md` for instructions for AI coding agents.

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)
- Docker Desktop with Docker Compose

## Setup

Create the local environment file and replace the placeholder credentials:

```powershell
Copy-Item .env.example .env
```

The API container connects to PostgreSQL using the Compose service hostname
`db`. Host-run tests use the published PostgreSQL port `5433`.

## Run the full stack

```powershell
docker compose up --build
```

This starts:

- `db`: PostgreSQL with a persistent named volume.
- `api`: the FastAPI application on <http://127.0.0.1:8000>.

The API waits for PostgreSQL's health check before starting. Rebuilding or
recreating the API container does not remove database data.

Health check: <http://127.0.0.1:8000/health>

API documentation: <http://127.0.0.1:8000/docs>

Stop the containers without deleting the database volume:

```powershell
docker compose down
```

Do not use `docker compose down -v` unless you intentionally want to delete
all local PostgreSQL data.

## API

### Create a profile

```http
POST /api/profiles
Content-Type: application/json

{"name": "ella"}
```

- New profile: `201 Created`.
- Existing name: `200 OK` with `"message": "Profile already exists"`.
- Names are trimmed and compared case-insensitively.
- Upstream failures return `502` and do not store a partial profile.

### Get a profile

```http
GET /api/profiles/{id}
```

### List profiles

```http
GET /api/profiles?gender=female&country_id=GB&age_group=adult
```

All filters are optional and case-insensitive. The response contains a
`count` and summary records.

### Delete a profile

```http
DELETE /api/profiles/{id}
```

Successful deletion returns `204 No Content`.

### Errors

All errors use:

```json
{"status": "error", "message": "..."}
```

## Tests

Start PostgreSQL, then run the test suite on the host:

```powershell
docker compose up -d db
uv run python -m pytest
```

Tests use the isolated `insightlab_test` database configured by
`INSIGHTLAB_TEST_DATABASE_URL`. The test fixture creates that database if
needed and clears only the test data between tests. External API calls are
mocked.

Quality checks:

```powershell
uv run ruff check .
uv run ruff format --check .
```

## Configuration

| Variable | Description |
| --- | --- |
| `INSIGHTLAB_DATABASE_URL` | Async PostgreSQL connection URL used by the API |
| `INSIGHTLAB_TEST_DATABASE_URL` | Isolated PostgreSQL database used by tests |
| `INSIGHTLAB_APP_NAME` | Application name |
| `INSIGHTLAB_ENVIRONMENT` | `local`, `staging`, or `production` |
| `INSIGHTLAB_DEBUG` | Enable FastAPI debug mode |
| `INSIGHTLAB_UPSTREAM_TIMEOUT_SECONDS` | Timeout for external API requests |
| `INSIGHTLAB_GENDERIZE_API_KEY` | Demografix API key shared across Genderize, Agify, and Nationalize requests |

Staging and production must provide their own PostgreSQL URL and credentials
through their runtime environment. No credentials are committed.

## Data persistence

PostgreSQL uses the named Compose volume `postgres_data`. Schema creation is
automatic at API startup for this task; Alembic migrations are intentionally
not included yet.

## Branch workflow

- `main` contains stable, tested releases.
- `staging` is the pre-production integration and deployment branch.
- `feature/<name>` branches start from `staging` and merge back into `staging`
  through a pull request.
- Tested changes move from `staging` into `main` through a release pull request.

Do not push directly to `main` or `staging`.
