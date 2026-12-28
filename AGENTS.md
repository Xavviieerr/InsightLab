# AGENTS.md

Persistent instructions for AI coding agents working on InsightLab. Apply these
rules to every task.

## Required reading

1. Read `docs/ENGINEERING_GUIDELINES.md` before implementing or modifying
   functionality.
2. Read `README.md` and inspect the existing feature structure, shared
   infrastructure, and related tests before making changes.
3. When authorized to publish changes, also read
   `.github/pull_request_template.md`.

## Architecture rules

1. Understand the existing feature structure before changing anything.
2. Place new functionality inside the appropriate feature under
   `src/insightlab/features/<feature>/`.
3. Each feature owns its routes, business logic, database models, request and
   response schemas, and feature-specific external integrations.
4. Keep genuinely shared infrastructure outside feature modules: application
   creation, lifespan, middleware, exception handlers, and router registration
   belong in `src/insightlab/main.py`; settings belong in
   `src/insightlab/config.py`; shared database engine/session dependencies belong
   in `src/insightlab/database.py`.
5. Respect feature boundaries and avoid unnecessary coupling. Do not import
   another feature's router, service, models, or schemas directly.
6. Inspect existing implementations and reuse established patterns instead of
   introducing parallel approaches.
7. Prefer small, focused changes with a minimal blast radius.
8. Avoid overengineering, generic utility dumping grounds, repository layers,
   and premature abstractions.
9. Maintain separation of concerns and the single-responsibility principle.
10. Use appropriate type hints and validation at every boundary.
11. Follow PEP 8 and established naming conventions: `snake_case` for modules,
    functions, and variables; `PascalCase` for classes; `UPPER_SNAKE_CASE` for
    constants.
12. Write or update tests whenever functionality, behavior, or contracts change.
13. Avoid introducing dependencies without concrete justification.
14. Never silently change API contracts, database behavior, configuration, or
    existing functionality.
15. Update engineering documentation when meaningful architectural decisions,
    conventions, or dependencies change.
16. Avoid unrelated refactoring.
17. Report architectural concerns before undertaking significant restructuring.

## Verification

Run the checks relevant to the change. The established checks are:

```powershell
uv run ruff check .
uv run ruff format --check .
uv run python -m pytest
```

Tests require the PostgreSQL `db` container to be running. For changes that
affect startup, Docker, or endpoints, also verify the application starts and the
existing endpoints still behave as documented.

## Git and pull requests

- For every future task, never commit, push, or create a pull request
  automatically. Complete implementation, tests, and documentation updates, then
  stop and wait for explicit authorization for that specific task.
- Permission to implement a feature does not imply permission to publish it.
- Authorization applies only to the task for which it is given and does not
  carry over to later tasks.
- Never commit `.env` files, virtual environments, caches, generated artifacts,
  or secrets.
- Follow the branch and PR workflow documented in
  `docs/ENGINEERING_GUIDELINES.md`. Do not push directly to `main` or `staging`.
- Do not merge a pull request unless explicitly authorized.

## Documentation maintenance

Update `docs/ENGINEERING_GUIDELINES.md`, `README.md`, or this file only when a
meaningful architectural decision, convention, dependency, or development
practice changes. Keep documentation consistent with the actual codebase.
