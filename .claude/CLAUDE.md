# Instructions

## Project overview

This repository implements a first-version accounting data migration application for Nordlicht Werkzeuge GmbH.

The application imports historical accounting data from CSV and JSON exports into PostgreSQL, validates and normalizes records, tracks import executions and row-level errors, and exposes migration status through a FastAPI API and a React + Vite dashboard.

The priority is a reliable, explainable, repeatable migration workflow.
Do not over-engineer the case study.

### Repository structure
.
├── backend/       # FastAPI backend, database models, validation, importer and tests
├── frontend/      # React + Vite dashboard
├── backend/database/            # files to create db tables
├── prompts/       # Prompts used to build the application
├── export/        # Local source export folders; do not commit customer data files
├── docs/          # Case-study documentation and design decisions
├── docker-compose.yaml
├── .gitignore
├── LICENSE
└── README.md

Before changing files, inspect the existing repository and follow its current conventions. Do not assume that suggested subdirectories or files already exist.

### Core requirements

#### Database and entities

- users
- partners
- forex_rates
- chart_of_accounts
- invoices
- bank_transactions
- import_history
- import_errors

##### Backend Service
- framework: fastapi
- packaging: uv

##### Rules:
- `users` is only for application login and authorization.
- Do not create a foreign key from users to invoices, partners, banktransactions, or other accounting entities.
- `partners` represent customers and suppliers.
- Use PostgreSQL NUMERIC and Python Decimal for monetary values and exchange rates. Never use float for financial calculations or persistence.
- Preserve source lineage, including source filename and source row number, for imported records wherever applicable.
- `invoices` reference Outgoing invoices (starts with RE-…) and incoming supplier invoices (starts with ER-…), including credit notes (type=Gutschrift). German column names and number format.

Do not change business keys or relationships without explaining the reason in the decision documentation.

#### Source exports

Expected input files:
- partners.csv
- fx_rates.csv
- chart_of_accounts.csv
- invoices.csv
- bank_transactions.json
- invoices_delta_[DATE].csv [Repetative]

The actual source columns, delimiters, encodings, date formats, decimal formats, null conventions, and JSON shape must be inspected before implementing or changing parsing logic.

Never invent source column names or JSON keys. If source files are unavailable, isolate assumptions in clearly named mapping/configuration code and document them as assumptions.

The export/ directory is intended to hold source export files.

#### Import order if no filename mentioned

- partners.csv
- fx_rates.csv
- chart_of_accounts.csv
- invoices.csv
- bank_transactions.json

When a specific filename is supplied, process only that file. Validate that the filename is supported and exists in the configured input directory. Do not silently fall back to processing all files.

#### Idempotency and upserts

- Imports must be safe to rerun.
- For delta invoice files: Avoid creating duplicate invoice records, Preserve the latest source lineage and enough import history to explain when the record was updated.

#### Validation and normalization
Keep these responsibilities separate:
1. Read source row/object.
2. Normalize source-specific representations.
3. Validate with Pydantic schemas.
4. Resolve references such as partner numbers and account numbers.
5. Persist valid records.
6. Record rejected rows and reasons.
Rules:
- Use Pydantic for input validation.
- Use Decimal for financial values.
- Normalize German-formatted numbers only when the source data
  confirms that convention.
- Validate required fields, dates, currency codes, identifiers, and
  business constraints.
- Do not silently coerce invalid values to zero, empty strings, or
  today's date.
- Do not silently discard unknown columns; decide whether to ignore or
  report them and document the choice.
- Sign conventions are confirmed, see the Pydantic schema rules. Do not add others
  without confirming the source convention.
- Be careful with strict database checks such as gross = net + VAT;
  account for source rounding and currency precision. Prefer explicit
  validation with a documented tolerance and an error/warning record
  where appropriate.

Pydantic schema rules:
- Invoices: `document_type` must be `Rechnung` or `Gutschrift`, `currency` must
  be a supported code (`EUR`, `USD`), and the VAT rate must be between 0 and 100.
- Invoices: the number starts with `RE-` (customer) or `ER-` (supplier). Reject any
  other prefix. `direction` is `payable` for `Gutschrift` or `ER-`, else `receivable`.
- Invoices: net, VAT and gross are stored as positive values. Only a `Gutschrift` may
  be negative in the source.
- FX rates: `rate` must be greater than 0. It means USD per 1 EUR.
- Invoices with the same number: same amount and date (after normalization) is
  `DUPLICATE`; different amount with one `corrected` loads that one, the other is
  `Added Corrected Data`; different amount with the same status loads the latest, the
  other is `Added Latest Record`; anything else is `Invalid Data` with the reason.
- Bank transactions: `transaction_type` is `credit` for positive and `debit` for
  negative source amounts; `amount` is stored positive. Invoice numbers in the
  reference text are stored in `document_references`; the text is kept.
- `currency` is mandatory for invoices, FX rates and bank transactions. Never
  default it.

#### Import history and error handling
Every import attempt should create an import_history record, except an attempt
skipped as a duplicate.

Batch name and duplicate check:
- Generate a unique `batch_name` from the file name and a UTC timestamp with
  microseconds, e.g. `invoices_20261031T101500123456Z`.
- Before initializing a new import, compute the file's SHA-256 hash and check
  `source_file` and `file_hash` together against import_history.
- If a `RUNNING` or `COMPLETED` run has the same file name and hash, do not start
  a new import; report the existing run. `FAILED` and `COMPLETED_WITH_ERRORS`
  runs may be retried.

Track, as applicable:

- File name
- File hash
- Start and end timestamps
- Run status
- Total rows/records
- Inserted/imported count
- Updated count
- Skipped count
- Rejected count
- Summary or diagnostic information

Expected statuses include:
- RUNNING
- COMPLETED
- COMPLETED_WITH_ERRORS
- FAILED

For each rejected row, capture:

- Import run ID
- Source filename
- Source row number or record position
- Business key, if available
- Stable error code/category
- Human-readable validation or processing message
- Raw source record, subject to safe-data handling


Implementation guidance:
- Isolate row failures with transaction savepoints or an equivalent  safe strategy.
- A failed row should not poison the whole database transaction or  prevent later valid rows from being processed.
- Ensure error records can be committed even when an individual business-row insert fails.
- Keep counters consistent with actual committed outcomes.
- If a run crashes while RUNNING, provide a documented recovery approach; do not leave misleading run statuses indefinitely.
- Avoid logging secrets or unnecessary personal/financial data.

#### API scope

The initial API is for dashboard read operations.

Sample api endpoints:

- GET `/api/v1/users/me`
- GET `/api/v1/dashboard/kpi`
- GET `/api/v1/dashboard/charts/{chart}`: invoice-trend, overdue-ageing,
  invoice-payment-status, top-customers, top-suppliers, bank-reconciliation
- GET `/api/v1/import-history`
- GET `/api/v1/import-errors?import_run_id={run_id}`

Charts exist only under `/api/v1/dashboard/charts/` and return database data. Do not
add a second chart group or mock endpoints.

Keep response schemas explicit and stable. Add pagination and basic filters for history/error lists when appropriate.

The importer is initially CLI-driven. Do not create an API endpoint to trigger imports unless explicitly requested.

Do not expose database models directly as API responses. Use Pydantic response schemas.

### Frontend scope

Use React + Vite.

The dashboard should remain focused on migration visibility:

- Overall import summary
- Imported, updated, skipped, and rejected counts
- Recent import runs and statuses
- Import history with basic filters
- Row-level error details for a selected run

Use the existing frontend conventions and package manager. Do not introduce a second UI framework or a large state-management library unless there is a concrete need.

Keep API calls in a small, reusable frontend API layer. Handle loading, empty, and error states. Do not hardcode sample migration statistics as if they were real results.

### Architecture and implementation principles

Prefer a modular monolith: one FastAPI application, one PostgreSQL database, and one React frontend.
Keep ingestion logic independent from HTTP route handlers.
Keep file parsing separate from business validation and persistence.
Use dependency injection for database sessions in FastAPI.
Use explicit transactions and clear transaction boundaries.
Keep modules small and responsibilities clear.
Avoid microservices, message brokers, distributed orchestration, and unnecessary infrastructure for this scope.
Do not add generic CRUD endpoints for every table.
Do not add functionality outside the agreed phase without first explaining its value and cost.


### Security and privacy
- Treat all source exports as confidential.
- Never commit source CSV/JSON exports, .env files, credentials, database volumes, or generated customer data.
-  Do not send source data to external AI, analytics, or validation services.
-  Do not log passwords, tokens, full IBANs, or unnecessary personal data.
-  Hash files for import identification where appropriate, but do not treat a file hash as a replacement for record-level idempotency.
- Keep authentication users separate from financial records.
- Use password hashing for stored credentials; never store plaintext passwords.


### Testing expectations


### Working agreement for Claude
When asked to implement a feature:
1. Inspect the relevant existing files before editing.
2. Identify the smallest coherent change that satisfies the request.
3. Check source data or tests before assuming a format or behaviour.
4. Implement the change consistently with the existing architecture.
5. Add or update tests.
6. Run relevant tests, lint, or build commands when available.
7. Report files changed, commands run, results, and any remaining assumptions.

When a requirement is ambiguous, ask a focused clarification or make the uncertainty explicit. Do not silently invent business rules.

Do not claim a command, test, migration, or feature works unless it has actually been run or verified.

### Definition of done
A change is complete when:
- It meets the requested behaviour.
- It preserves idempotency and source traceability where relevant.
- Validation and error paths are handled.
- Tests are added or updated and pass, or any inability to run them is  stated.
- Documentation and example commands match the implementation.
- No secrets or customer data are introduced into Git.