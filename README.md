# Accounting Migration Engine

The **Accounting Migration Engine** is an initial-version application
developed for **Nordlicht Werkzeuge GmbH** to migrate historical
accounting data into PostgreSQL.

The application imports accounting data from CSV and JSON exports,
validates incoming records, records each migration execution, and makes
migration results, validation errors, and processing status available
through a dashboard.

Its primary objective is to make every migration run **repeatable,
traceable, and reviewable**. Records that are invalid, duplicated, or
require clarification are surfaced for finance-team review instead of
being silently discarded.

## Technology Stack

  Area                      Technology
  ------------------------- -----------------
  Backend API               Python, FastAPI
  Data validation           Pydantic
  Database                  PostgreSQL
  ORM and database access   SQLAlchemy
  Frontend                  React, Vite
  Local infrastructure      Docker Compose
  Backend testing           Pytest

Exact dependency versions and implementation-specific configuration are
maintained in the backend and frontend package manifests.

## Getting Started

### Prerequisites

Make sure the following tools are installed:

-   Git
-   Docker Engine
-   Docker Compose

### 1. Clone the repository

``` bash
git clone https://github.com/aajai54/agent-f-casestudy.git
cd agent-f-casestudy
cp .env.example .env
```

Review the `.env` file and update any configuration values required for
your local environment.

### 2. Build and start the application

For the initial setup, run the following commands to remove existing
containers and volumes, rebuild the images, and start the services.

**Windows PowerShell**

``` powershell
docker compose down -v --remove-orphans
docker compose build --no-cache
docker compose up -d --force-recreate
```

**Linux / macOS (Bash)**

``` bash
docker compose down -v --remove-orphans && \
docker compose build --no-cache && \
docker compose up -d --force-recreate
```

> **Warning:** The `-v` option removes Docker volumes and their stored
> data. Use it only when you intend to reset the local environment.

To rebuild and restart the services after making code changes, use:

``` bash
docker compose up -d --build
```

### 3. Import accounting data

Place the source CSV and JSON export files in the repository's `export/`
directory.

**Import all available files**

``` bash
docker exec app_backend python cli.py export
```

**Import a specific file**

``` bash
docker exec app_backend python cli.py export --file <filename>
```

Example:

``` bash
docker exec app_backend python cli.py export --file invoices_delta_2026-10-31.csv
```

### 4. Open the application

Once the services are running, access the application using the
following local URLs:

  Service                         URL
  ------------------------------- ----------------------------
  Frontend dashboard              http://localhost:5173
  Backend API                     http://localhost:8000
  Interactive API documentation   http://localhost:8000/docs

## Business Rules and Assumptions

The initial implementation follows these accounting and data-processing
assumptions:

1.  **Credit notes:** Credit notes are treated as payables. They are not
    deducted from receivables when calculating KPIs.
2.  **Timestamps:** All timestamps are stored and interpreted in UTC.
3.  **Duplicate invoices:** Invoices with the same date and amount are
    considered duplicates.
4.  **Corrected invoices:** When invoices share the same date but have
    different amounts, an invoice marked with the status `corrected` is
    imported. The other invoice is ignored.
5.  **Invoices with matching status:** When invoices share the same
    date, have different amounts, and have the same status, the most
    recently received invoice is imported into the invoice table. The
    other invoice is recorded as an error for finance-team review.
6.  **Authentication:** User Authentication and Authorization not handled in backend, by default you can see admin user login

These rules represent the current migration logic and may need to be
revisited if additional accounting requirements or source-data
conventions are identified.
