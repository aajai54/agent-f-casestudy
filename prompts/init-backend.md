# Task: Initialize FastAPI Backend for Accounting Migration Engine

You are working on an existing GitHub repository for an **Accounting Migration Engine** for Nordlicht Werkzeuge GmbH.

Your task is to initialize the FastAPI backend and create the required folder structure, configuration files, database connection layer, and initial unit tests.

## 1. First inspect the existing repository

Before making changes:

- Inspect the root directory and existing files.
- Check the existing `CLAUDE.md`, `.gitignore`, and `docker-compose.yaml` if present.
- Do not modify or overwrite existing root-level files unnecessarily.
- Create all backend-related files inside the existing `backend/` directory.
- Do not create another nested project directory inside `backend/`.

## 2. Technology stack

Use the following technologies:

- Python 3.12+
- FastAPI
- Uvicorn
- SQLAlchemy 2.x
- Pydantic v2
- pydantic-settings
- PostgreSQL
- psycopg (psycopg 3)
- uv for Python package and dependency management
- Pytest for unit testing

Use compatible stable versions of dependencies and manage them through `pyproject.toml` using `uv`.

Do not use Poetry, pipenv, or requirements.txt as the primary dependency manager.

## 3. Required project structure

Create the following structure inside the existing `backend/` directory:

```text
backend/
├── main.py
├── cli.py
├── pyproject.toml
├── uv.lock
├── .env
├── .env.example
├── api/
│   ├── __init__.py
│   └── dashboard.py
├── models/
│   └── __init__.py
├── schemas/
│   └── __init__.py
├── ingestion/
│   ├── __init__.py
│   ├── runner.py
│   ├── partners.py
│   ├── forex_rates.py
│   ├── chart_of_accounts.py
│   ├── invoices.py
│   └── bank_transactions.py
├── database/
│   ├── __init__.py
│   ├── connection.py
│   └── init.sql
└── tests/
    ├── __init__.py
    ├── conftest.py
    ├── test_health.py
    └── test_database.py
```

All Python directories must be importable packages where appropriate.

## 4. Python packaging with uv

Initialize the project using `uv`.

Create `pyproject.toml` with:

- Project name: `accounting-migration-backend`
- Appropriate Python version requirement
- Runtime dependencies listed above
- Development dependencies for pytest and HTTP testing
- Appropriate package configuration

Generate `uv.lock`.

Document commands for:

```bash
uv sync
uv run fastapi dev main.py
uv run pytest
```

The application should be runnable from inside the `backend/` directory.

## 5. Environment configuration

Create `.env` and `.env.example`.

The configuration must support:

- PostgreSQL database name
- PostgreSQL username
- PostgreSQL password
- PostgreSQL host
- PostgreSQL port

Use environment variables such as:

```env
POSTGRES_DB=accounting_migration
POSTGRES_USER=accounting_user
POSTGRES_PASSWORD=change_me
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
```

Use `pydantic-settings` to load and validate configuration.

Construct the SQLAlchemy database URL from these values. Do not hardcode credentials in Python files.

The `.env` file should be ignored by Git. The `.env.example` file must be committed as a configuration template.

Never use real credentials in the example file.

## 6. Database connection layer

Implement `database/connection.py`.

Requirements:

- Configure SQLAlchemy 2.x.
- Create the database engine using the environment configuration.
- Create a session factory.
- Provide a reusable `get_db()` dependency for FastAPI.
- Ensure database sessions are properly closed.
- Do not automatically create database tables when the FastAPI application starts.
- Do not attempt to connect to PostgreSQL during module import.
- Handle database connection errors clearly.
- Reuse database connection and do not create new connection for each query

The PostgreSQL database and schema will be initialized separately using Docker Compose and `init.sql` in the next development step.

## 7. Database initialization SQL

Create `database/init.sql` as an initial placeholder for the future database schema.

For now:

- Include a clear comment explaining that the database schema will be added in the next implementation phase.
- Do not invent or implement the full accounting schema yet.
- Do not make the application dependent on tables being present just to start.

## 8. FastAPI application

Implement `main.py`.

Requirements:

- Initialize the FastAPI application.
- Set an appropriate application title and version.
- Add a health endpoint:

  `GET /health`

  Example response:

```json
{
  "status": "ok",
  "application": "accounting-migration-engine"
}
```
- Add a readyness probe endpoint and check db connection:

  `GET /readyz`

  Example response:

```json
{
  "status": "ok",
  "application": "accounting-migration-engine"
}
```

- Register the dashboard router from `api/dashboard.py`.
- Keep application initialization separate from database initialization.
- The health endpoint must work without PostgreSQL being available.

Implement `api/dashboard.py` with an initial placeholder route:

`GET /api/dashboard/summary`

Return a clearly marked placeholder response until the actual database schema and dashboard queries are implemented.

## 9. CLI initialization

Implement `cli.py` as the future entry point for source-data imports.

For this initialization phase:

- Add an argument parser.
- Support an `export` command.
- Support an optional `--file` argument.
- If no filename is provided, indicate that the default dependency-ordered import will be used.
- If a filename is provided, indicate that only the specified file will be processed.
- Do not implement actual data import logic yet.
- Delegate future import execution to `ingestion/runner.py`.

Implement `ingestion/runner.py` with a clear placeholder function and TODO comments.

Create the remaining ingestion modules as minimal, documented placeholders. Do not implement parsing or database persistence until the source file formats are inspected.

## 10. Unit tests using a dummy database connection

Create initial unit tests using Pytest.

Important: **Do not require a running PostgreSQL instance to execute the initial test suite.**

Use a dummy/mock database connection or dependency override.

Tests must include:

### Test 1: Health endpoint

- Use FastAPI `TestClient`.
- Call `GET /health`.
- Assert HTTP 200.
- Assert the expected response fields.

### Test 2: Dashboard placeholder endpoint

- Call `GET /api/dashboard/summary`.
- Assert HTTP 200.
- Validate the placeholder response structure.

### Test 3 Database dependency

- Verify that the database dependency can be overridden with a dummy session.
- Verify that the dummy session is properly closed after use.
- Do not make a real PostgreSQL connection.

Use mocks or a lightweight fake session rather than SQLite unless SQLite is genuinely necessary.

The test suite must run with:

```
  uv run pytest
```

11. Git and security

Update or verify backend/.gitignore or the root .gitignore so that:

- .env is ignored.
- .venv/ is ignored.
- __pycache__/ and .pytest_cache/ are ignored.
- Python-generated files are ignored.
- uv.lock is committed.
- .env.example is committed.

Do not commit passwords, database volumes, or customer export files.

12. Documentation
Create backend/README.md containing:
- Backend overview
- Technology stack
- Folder structure
- Environment configuration
- uv installation and dependency setup
- How to run FastAPI
- How to execute tests
- How to run the CLI placeholder
- Explanation that PostgreSQL initialization and schema creation will be implemented in the next step.

Keep the root README.md intact unless an update is essential.


13. Out of scope for this task

Do not implement:

- Full accounting database schema
- SQLAlchemy models for all accounting entities
- Actual CSV/JSON parsing
- Actual data import/upsert logic
- Bank transaction reconciliation
- Authentication and login implementation
- Dashboard business queries
- Docker Compose configuration
- PostgreSQL container setup

These will be handled in subsequent development steps.

14. Final verification

After implementation:

- Run uv sync.
- Run the FastAPI application or verify that it starts without requiring PostgreSQL.
- Run uv run pytest.
- Fix any import errors, package configuration issues, or failing tests.
- Verify the health endpoint.
- Verify that .env is ignored by Git.
- Verify that uv.lock and .env.example are present.

Finally, provide:

- A summary of created files and folders.
- Dependencies added.
- Commands to initialize and run the backend.
- Test execution results.
- Any assumptions or remaining TODOs.

** Important architectural principle:** Keep this as a simple modular FastAPI application. The next development step will add Docker Compose for PostgreSQL and use database/init.sql to initialize the database schema. Do not couple application startup to PostgreSQL initialization.