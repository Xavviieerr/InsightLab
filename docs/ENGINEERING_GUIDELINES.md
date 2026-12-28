# InsightLab Engineering Guidelines

These guidelines describe the actual architecture of InsightLab and the
standards every contributor and AI coding agent must follow. Read this document
before implementing or modifying functionality.

## Architecture and feature organization

### Why feature-based organization

InsightLab organizes application code by business capability rather than by
technical layer. A feature contains everything needed to deliver that
capability: its API routes, business rules, database models, request/response
schemas, and feature-specific external integrations.

This keeps related code together, makes change impact easier to understand, and
prevents the project from regressing into global `routes/`, `services/`,
`models/`, and `schemas/` folders as it grows. Do not regroup code into global
technical folders as the application grows, even while the application is small.

### Current structure

```text
InsightLab/
├── AGENTS.md
├── .github/
│   └── pull_request_template.md
├── docs/
│   └── ENGINEERING_GUIDELINES.md
├── src/
│   └── insightlab/
│       ├── __init__.py
│       ├── main.py
│       ├── config.py
│       ├── database.py
│       └── features/
│           ├── __init__.py
│           └── profiles/
│               ├── __init__.py
│               ├── router.py
│               ├── service.py
│               ├── models.py
│               ├── schemas.py
│               └── external_apis.py
└── tests/
    ├── conftest.py
    ├── test_health.py
    └── features/
        └── profiles/
            ├── test_api.py
            ├── test_service.py
            └── test_external_apis.py
```

The `profiles` feature currently owns:

- `router.py`: `/api/profiles` HTTP endpoints and FastAPI dependencies.
- `service.py`: profile normalization, duplicate handling, age classification,
  database queries, creation, and deletion.
- `models.py`: the SQLAlchemy `Profile` model and its database constraints.
- `schemas.py`: Pydantic request, response, list, duplicate, and error schemas.
- `external_apis.py`: Genderize, Agify, and Nationalize integrations, response
  validation, and safe upstream error diagnostics.

### Shared infrastructure

Genuinely shared infrastructure stays outside features:

- `src/insightlab/main.py`: application creation, lifespan, CORS middleware,
  exception handlers, safe log redaction, router registration, and `/health`.
- `src/insightlab/config.py`: Pydantic `Settings` and environment configuration.
- `src/insightlab/database.py`: shared SQLAlchemy `Base`, async engine, session
  factory, startup schema initialization, and `get_session` dependency.

Shared infrastructure must not contain feature-specific business rules. Features
may depend on shared infrastructure; shared infrastructure must not depend on a
feature's service or router. The one required startup coupling is that `main.py`
imports `insightlab.features.profiles.models` so SQLAlchemy registers the
`profiles` table before `Base.metadata.create_all` runs.

### Feature boundaries and coupling

- A feature owns its own data and behavior. Do not reach into another feature's
  models, schemas, service functions, or router directly.
- If two features need the same capability, prefer an explicit, minimal interface
  or move the genuinely shared concern to shared infrastructure. Do not copy
  logic between features.
- If behavior clearly belongs to another business capability, implement or
  extend it in that feature rather than adding it to the caller.
- Cross-feature workflows should be explicit and rare. If one is required,
  discuss the design before adding coupling.
- Keep feature modules small and cohesive. Do not add shared modules or generic
  utility folders until there is a concrete need.

### Introducing a new feature

1. Confirm the capability is a distinct business feature and not a variation of
   an existing one.
2. Create `src/insightlab/features/<feature>/` with `__init__.py` and only the
   modules the feature needs, following the `profiles` layout where it fits.
3. Define feature-owned models, schemas, service logic, external integrations,
   and a router.
4. Register the feature's router in `main.py`.
5. Ensure feature models are imported before startup schema initialization if
   they define new tables.
6. Add matching tests under `tests/features/<feature>/`.
7. Update documentation when architecture or conventions change.

## Modularity and maintainability

- **Separation of concerns:** HTTP handling, business rules, persistence,
  external integrations, and configuration validation live in their established
  modules.
- **Single responsibility:** each module and function should have one clear
  reason to change.
- **High cohesion, low coupling:** keep related behavior together and minimize
  dependencies between modules.
- **Explicit dependencies:** pass database sessions, HTTP clients, API keys, and
  settings explicitly. Avoid hidden global singletons. Routers obtain shared
  resources through FastAPI dependencies backed by `app.state`.
- **Appropriate file boundaries:** split a module when it accumulates distinct
  responsibilities or becomes difficult to navigate or test. Do not split files
  merely to create layers that do not carry real behavior.
- **Simplicity over abstraction:** do not add repository layers, extra service
  layers, generic base classes, or utility dumping grounds without a concrete
  need. Duplicate small, local logic only when sharing it would create worse
  coupling.

## Python conventions

- Follow PEP 8 and the Ruff configuration in `pyproject.toml` (Python 3.12,
  100-character line length, rules `E`, `F`, `I`, `UP`, `B`).
- Use `snake_case` for modules, functions, and variables.
- Use `PascalCase` for classes.
- Use `UPPER_SNAKE_CASE` for constants.
- Add type hints to function signatures and public data structures. Use modern
  built-in generic and union syntax supported by Python 3.12.
- Keep error handling readable and specific. Catch the exceptions that can be
  handled meaningfully, preserve the original cause when wrapping errors, and
  never swallow failures silently.
- Prefer clear names and direct control flow over clever or deeply nested code.

## Validation and data handling

Validation is layered deliberately:

- **Request validation:** Pydantic schemas in the owning feature validate and
  serialize API input and output shapes. `ProfileCreate` is the request model;
  response models define the exact JSON contracts.
- **Configuration validation:** `Settings` in `config.py` validates environment
  variables at startup, including required fields, allowed environments, URL
  prefix, timeouts, and secret length.
- **Business rule validation:** feature services enforce domain rules such as
  name normalization, case-insensitive duplicate detection, empty-name rejection,
  and age-group classification. Upstream response models in `external_apis.py`
  validate data received from third-party providers.
- **Database constraints:** SQLAlchemy models enforce structural guarantees
  through non-null columns, uniqueness (`name_key`), and `CHECK` constraints for
  allowed values and ranges.

Responsibilities by component:

- **Pydantic schemas** shape API requests, responses, and validated upstream
  payloads. They are not database models.
- **SQLAlchemy models** define database tables, columns, indexes, and
  constraints. They are not API response schemas.
- **Feature services** coordinate business rules and database operations. They
  accept an `AsyncSession`, `httpx.AsyncClient`, and API key explicitly rather
  than reading global state.

Do not move validation to a different layer merely for convenience if it would
weaken an existing contract. API response shapes and database constraints must
remain intentional and tested.

## API and service responsibilities

- **HTTP routes (`router.py`):** define paths, methods, status codes, response
  models, FastAPI dependencies, and transport-level error responses. They
  normalize input as required for the endpoint, call the feature service, and
  convert results to response schemas. They do not contain database queries or
  external HTTP calls.
- **Business logic (`service.py`):** owns profile duplicate checks, name
  normalization, age classification, creation, listing/filtering, and deletion.
  It performs database operations through the provided `AsyncSession` and calls
  the feature's external integration module.
- **Database operations:** the service uses SQLAlchemy async sessions and owns
  transaction boundaries for profile writes, including commit and rollback
  handling. Routes receive sessions through the shared `get_session` dependency.
- **External integrations (`external_apis.py`):** own provider URLs, request
  parameters, concurrent calls, response validation, provider error wrapping,
  and sanitized diagnostics. They do not know about FastAPI routes or database
  sessions.
- **Application error mapping (`main.py`):** maps HTTP exceptions, request
  validation errors, upstream failures, and unexpected exceptions to the
  standard `{"status": "error", "message": "..."}` envelope.

Preserve existing HTTP status codes and response contracts. Upstream failures
return `502` without storing partial profiles. Staging-only diagnostic fields
must remain sanitized and absent in local and production responses.

## Database conventions

- PostgreSQL is the only supported database. Use asynchronous SQLAlchemy with
  `asyncpg`; do not introduce SQLite or synchronous drivers.
- `database.py` owns `Base`, `build_engine`, `build_session_factory`,
  `initialize_database`, and `get_session`.
- The engine and session factory are created during the FastAPI lifespan and
  stored on `app.state`. `get_session` yields an `AsyncSession` from
  `app.state.session_factory` and closes it after the request.
- Models inherit from `insightlab.database.Base` and are owned by the feature
  whose data they represent. Import feature models before schema initialization
  in `main.py`.
- All database calls use async SQLAlchemy APIs (`await session.scalar`,
  `session.scalars`, `session.get`, `session.commit`, `session.rollback`,
  `session.refresh`, `session.delete`). Never block the event loop with
  synchronous database calls.
- Services own transactions. Profile creation commits explicitly and rolls back
  on an `IntegrityError` caused by a concurrent duplicate, then returns the
  existing profile. Deletion commits explicitly.
- Startup initializes tables with `Base.metadata.create_all`. Alembic and
  migrations are not part of the current implementation. Do not add a migration
  framework as part of an unrelated change.
- Future schema evolution must be planned explicitly: `create_all` does not
  alter existing tables, so any schema change requires a deliberate migration
  strategy that preserves existing data and is documented and tested.

## Configuration and security

- Configuration uses Pydantic `Settings` in `config.py` with
  `env_prefix="INSIGHTLAB_"`, `.env` loading for local development, and
  `extra="ignore"`.
- Environment variable names are part of the application contract. Do not
  rename them silently. Add new settings to `Settings`, `.env.example`, and the
  README configuration table.
- Local development uses `.env` (ignored by Git). `.env.example` contains only
  placeholders and is safe to commit. Never commit real credentials, API keys,
  connection strings, or tokens.
- Required secrets such as `genderize_api_key` are validated at startup and use
  `repr=False` so they do not appear in object representations.
- Secrets are passed explicitly from settings through router dependencies into
  services and external integrations. They must never appear in API responses or
  logs.
- Upstream API keys are sent as the `apikey` query parameter for every provider
  request. Logging filters in `main.py` redact `apikey=...` values from messages
  and tracebacks for `insightlab.main`, `httpx`, and `httpcore`.
- Upstream failures log the original exception with `logger.exception` and a
  preserved traceback. Local and production responses expose only the standard
  error envelope. Staging responses may include the sanitized `diagnostics`
  object (exception class, upstream HTTP status if available, and a short
  description) but never credentials, connection strings, authorization headers,
  or raw upstream bodies.

## Testing and tooling

The project uses `uv`, Ruff, and pytest with Python 3.12. Do not add extra
tooling without a concrete reason.

### Test organization

Tests mirror the feature structure:

- `tests/conftest.py`: shared fixtures and test infrastructure.
- `tests/test_health.py`: application-level health and CORS behavior.
- `tests/features/profiles/test_api.py`: end-to-end API behavior, status codes,
  envelopes, error handling, CORS, API key inclusion, logging/redaction, and
  staging diagnostics.
- `tests/features/profiles/test_service.py`: business rules such as age-group
  boundaries and name normalization.
- `tests/features/profiles/test_external_apis.py`: provider calls, API key
  parameters, response validation, error wrapping, deterministic failure order,
  and sanitized diagnostics.

### Test infrastructure

- Tests run against a real isolated PostgreSQL database configured by
  `INSIGHTLAB_TEST_DATABASE_URL`. The database name must end in `_test` and must
  differ from the application database. `conftest.py` creates it if needed and
  truncates `profiles` between tests.
- External provider requests are mocked with `httpx.MockTransport` through the
  `upstream` fixture; tests must not call the internet.
- `client_factory` creates app instances for a requested environment, while
  `client` creates the default local client. Dependency overrides supply the mock
  HTTP client.
- Tests import shared code via absolute `insightlab...` imports and feature tests
  live under `tests/features/<feature>/`.

### When to test

Add or update tests whenever behavior, validation, status codes, response
contracts, database behavior, configuration, or external integration behavior
changes. Include regression tests for bug fixes and tests for both success and
failure paths. Run the full suite, not only new tests.

### Commands

```powershell
# Start the database required by tests
docker compose up -d db

# Lint and format checks
uv run ruff check .
uv run ruff format --check .

# Full test suite
uv run python -m pytest
```

Tests require the local PostgreSQL service or another reachable PostgreSQL
instance configured through `INSIGHTLAB_TEST_DATABASE_URL`.

## Documentation maintenance

Keep documentation consistent with the codebase. Update these documents when a
meaningful architectural decision, convention, dependency, or development
practice changes. Do not update them for routine changes that leave the
documented architecture and standards unchanged.

## Git and pull requests

- `main` contains stable, released code.
- `staging` is the pre-production integration and deployment branch. Feature
  work is integrated there before release.
- `feature/<name>` branches start from the current `staging` branch and merge
  back into `staging` through a pull request.
- Tested changes move from `staging` to `main` through a release pull request.
- Never push directly to `main` or `staging`.
- Do not merge a pull request unless explicitly authorized.

For every future task, do not commit, push, or open a pull request
automatically. After implementation, tests, and documentation updates are
complete, stop and wait for explicit authorization for that specific task.

When authorized to publish:

1. Read `AGENTS.md`, `docs/ENGINEERING_GUIDELINES.md`, and
   `.github/pull_request_template.md`.
2. Review `git status` and `git diff` for unrelated changes, secrets, `.env`
   files, virtual environments, and generated artifacts.
3. Use a clear, descriptive commit message.
4. Push the feature branch, not `main` or `staging`.
5. Open the pull request against the appropriate integration branch using the
   PR template.
6. Report the commit hash, branch, and pull request URL. If authentication,
   permissions, or repository access block publishing, stop and report the exact
   blocker; never claim a failed operation succeeded.
