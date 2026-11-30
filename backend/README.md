# Accounting Migration Engine: Backend

FastAPI backend for the Nordlicht Werkzeuge GmbH accounting migration. It provides
health probes, a finance dashboard API and the source-file importer.

Docker Compose runs `database/init.sql` (tables and views) when the database volume is
empty. The application starts without a database.

## Technology stack

Python 3.12+, FastAPI, Uvicorn, SQLAlchemy 2.x, Pydantic v2, pydantic-settings,
PostgreSQL with psycopg 3, uv, and Pytest.

## Folder structure

```text
backend/
├── main.py          # FastAPI application and probes
├── cli.py           # Import command line and header mappings
├── Dockerfile       # Local development image
├── pyproject.toml   # Dependencies and tool configuration
├── uv.lock          # Locked dependency versions (committed)
├── .env             # Local configuration (ignored by Git)
├── .env.example     # Configuration template (committed)
├── api/             # HTTP routers
├── models/          # SQLAlchemy models (next step)
├── schemas/         # Pydantic schemas
├── ingestion/       # Read, normalize, validate and load source files
├── database/        # Settings, engine, sessions, init.sql
└── tests/           # Unit tests; no PostgreSQL required
```

## Setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run
all commands from `backend/`:

```bash
uv sync
```

If uv reports hardlink errors in a OneDrive folder, set `UV_LINK_MODE=copy`.

## Environment configuration

Copy `.env.example` to `.env` and set the values. Process environment variables
take precedence over `.env`.

| Variable | Purpose |
| --- | --- |
| `POSTGRES_DB` | Database name |
| `POSTGRES_USER` | Username |
| `POSTGRES_PASSWORD` | Password |
| `POSTGRES_HOST` | Host |
| `POSTGRES_PORT` | Port |
| `POSTGRES_SCHEMA` | Schema holding the tables (lowercase letters, digits, `_`) |

The root `.env` is separate and used by Docker Compose. Keep the database name,
username, password and schema the same in both.

## Run the API

```bash
uv run fastapi dev main.py
```

| Endpoint | Behaviour |
| --- | --- |
| `GET /health` | Liveness; never uses the database |
| `GET /readyz` | Readiness; 503 if the database is unreachable or misconfigured |
| `GET /api/v1/dashboard/kpi` | KPIs, from SQL in `queries/kpi_queries.py` without views, as `period`, `currency` and `metrics`; amounts are JSON numbers |
| `GET /api/v1/dashboard/invoices/summary` | Invoice counts and amounts; filter by `partner_type`, `transaction_status`, `invoice_type` |
| `GET /api/v1/dashboard/charts/invoice-trend` | Invoice value per month |
| `GET /api/v1/dashboard/charts/overdue-ageing` | One row per document with an unpaid balance |
| `GET /api/v1/dashboard/charts/invoice-payment-status` | Unsettled invoices by status and partner |
| `GET /api/v1/dashboard/charts/top-customers`, `.../top-suppliers` | Customer sales minus credit notes; supplier invoices; `limit` 1-100 |
| `GET /api/v1/dashboard/charts/bank-reconciliation` | Bank transactions by matching status |
| `GET /api/v1/dashboard/filters` | Values for filter controls |
| `GET /api/v1/users/me` | First user; `name` is always `Admin` until the table has that column |
| `GET /api/v1/import-history` | Import runs, newest first |
| `GET /api/v1/import-errors` | Rejections and warnings; filter with `import_run_id` |
| `GET /api/v1/invoices` | Invoices |
| `GET /api/v1/partners` | Partners, IBANs masked |
| `GET /api/v1/fx-rates` | FX rates, USD per 1 EUR |
| `GET /api/v1/chart-of-accounts` | Accounts |
| `GET /api/v1/bank-transactions` | Bank transactions, IBANs masked |
| `GET /docs` | OpenAPI documentation |

Dashboard endpoints accept `from_date` and `to_date` (optional, inclusive) and need the
views in `database/init.sql`. EUR totals leave out records without an exchange rate and
count them; a total is `null` if none of its records has a rate. The reporting date is
`to_date` or today. Chart balances include all earlier invoices and all payments so far.

Invoiced KPIs cover the invoices issued in the range. Outstanding and overdue KPIs cover
all invoices up to the reporting date, with payments booked at any time. An amount is
`null` if a needed rate is missing. Credit notes are payable until refunded and
do not reduce receivables. `overdue_*` is the overdue part of the
outstanding amount. `unmatched_transactions` is a placeholder.

Lists accept `page` (default 1), `count` (default 100, maximum 500), and inclusive
`date_from` and `date_until` (`YYYY-MM-DD`). Dates apply to `invoice_date`,
`booking_date`, `rate_date`, partner `created_date`, import `started_at`, and
`created_at` for errors and accounts (timestamps as UTC days). Amounts are strings,
so they stay exact. Raw source records are never returned.

**There is no authentication yet:** `login_required` in `api/auth.py` allows every
request. Docker Compose therefore publishes the API and database on localhost only.

## Run the tests

```bash
uv run pytest
```

## Import data

Put the source files in the root `export/` directory, which is mounted read-only
at `/export`. Commands run inside the container, where `cli.py` is in `/app`:

```bash
docker exec app_backend python cli.py export                      # all, in order
docker exec app_backend python cli.py export --file partners.csv  # one file
docker exec app_backend python cli.py recover                     # after a crash
```

Options: `--workers 1-8` and `--encoding` (`auto`, `utf-8-sig`, `cp1252`, `latin-1`).
`auto` is the default: each file is read with the first of these encodings that
fits, and the choice is stored in the run summary. Files mixing UTF-8 with another
encoding are refused.
Exit codes: 0 success or duplicate, 1 rows rejected, 2 failed or not started.
Delta files are only imported by name.

- **Duplicates:** a file whose name and SHA-256 hash match a `RUNNING` or
  `COMPLETED` run is not imported again.
- **Reruns:** existing keys are updated only if a source value changed. Unchanged
  rows keep their original lineage. Reconciliation columns are never overwritten.
- **Retries:** retrying a file keeps values loaded since from a newer file and
  records `WARNING_NEWER_VALUE_KEPT`.
- **Signs:** amounts are stored positive. `invoices.direction` is `payable` for
  `Gutschrift` or `ER-`, else `receivable`; `bank_transactions.transaction_type` is
  `credit` or `debit`. A negative `Rechnung` or mixed signs are rejected.
- **References:** invoice numbers in a payment text go to `document_references`; the text
  itself stays in `remittance_info`.
- **Same invoice number in one file:** same amount and date: the first row is loaded, the
  others are `DUPLICATE`. Different amount: a `corrected` row is loaded, the others are
  `Added Corrected Data`; with equal status the last row is loaded, the others are
  `Added Latest Record`. Anything else loads no row: `Invalid Data`. Invalid rows never
  compete. Amount means currency, net, VAT and gross.
- **Invoice already stored from another file:** with a different amount the same rules
  apply, and the replaced record is logged with its own file and row. With the same
  amount, other fields are updated; a `corrected` invoice is never reset to `open`.
- **Invalid invoice rows** have the code `Invalid Data`; the message starts with the
  category, e.g. `REFERENCE_NOT_FOUND`.
- **Repeated key in other files:** the last row wins, even if it is invalid. Other
  different rows are recorded as `SUPERSEDED_IN_FILE`; exact repeats are skipped.
- **Counts:** read = inserted + updated + skipped + rejected for every run that is
  not `FAILED`. Flagged counts rows with a rejection or a `WARNING_` entry.
- **Parallelism:** rows are split into chunks with distinct keys, one transaction
  per chunk and one savepoint per row. Files are imported one after another.
- **Crash recovery:** a killed import stays `RUNNING` and blocks its file. `recover`
  marks it `FAILED`; it refuses to run while an import is active.

### Unconfirmed format assumptions

Values that do not fit are rejected, never guessed. Change them in `ingestion/`
once the exports have been checked.

- Dates are `YYYY-MM-DD` or `DD.MM.YYYY`.
- Invoice numbers use the German format; FX rates and bank amounts a decimal point.
- `type` is `customer`/`supplier` for partners, and `asset`/`liability`/`revenue`/
  `expense` for accounts.

### Upgrading an existing database

`init.sql` runs automatically only on an empty volume. Running it again updates the
views and adds missing tables; it never changes existing ones. From the repository root:

```bash
docker compose cp backend/database/init.sql db:/tmp/init.sql
docker compose exec db sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -f /tmp/init.sql'
```

### Integration tests

`tests/integration` is skipped unless `TEST_POSTGRES_HOST`, `_PORT`, `_USER`,
`_PASSWORD`, `_DB` and `_SCHEMA` are set. It truncates tables, so the database must
be initialized with `init.sql`, and its name must end in `_test`.
