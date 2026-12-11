# InsightLab

InsightLab is a FastAPI service. This repository is the initial development
foundation for the application.

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)

## Setup

Install dependencies and create the local virtual environment:

```powershell
uv sync
```

Optionally, create a local environment file from the example:

```powershell
Copy-Item .env.example .env
```

The `.env` file is optional. Defaults are safe for local development.

## Configuration

Configuration is read from environment variables with the `INSIGHTLAB_` prefix.

| Variable | Default | Description |
| --- | --- | --- |
| `INSIGHTLAB_APP_NAME` | `InsightLab` | Application name |
| `INSIGHTLAB_ENVIRONMENT` | `local` | One of `local`, `staging`, or `production` |
| `INSIGHTLAB_DEBUG` | `false` | Enable FastAPI debug mode |

Staging and production values should be supplied through their runtime
environment rather than committed to the repository.

## Run the application

```powershell
uv run uvicorn insightlab.main:app --reload
```

The health check is available at <http://127.0.0.1:8000/health> and the
interactive API documentation is available at <http://127.0.0.1:8000/docs>.

## Tests and quality checks

```powershell
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

## Branch workflow

- `main` contains stable, tested releases.
- `dev` is the integration branch for completed features.
- `feature/<name>` branches start from `dev` and merge back into `dev`.
- Tested changes move from `dev` into `main` as releases.

Feature branches should not merge directly into `main`.
