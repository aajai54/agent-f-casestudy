Generate a Python CLI script (`backend/cli.py`) designed to run inside a Docker container (e.g., via `docker exec`) to import/load data files from `/export` into existing database tables.

### Core Requirements
1. **Execution & Default Ordering:**
   - Designed to be executed inside the backend container (`docker exec <container> python backend/cli.py ...` or `docker exec <container> backend/cli.py ...`).
   - Accept optional CLI arguments (such as a specific filename or `--all` / default mode).
   - If no filename is provided, process files in the specific order defined in `claude.md` (read and follow the import order and conventions specified in `claude.md`).
2. **Schema & Validation Alignment:**
   - Verify and align SQL table columns against Pydantic schemas before/during ingestion so types, constraints, and field names stay consistent.
   - Define explicit header-to-SQL-column mapping dictionaries first in `cli.py` for each file so incoming headers map cleanly to target database columns.
    - Confirm with me if any changes required in Pydantic schema comparing sql schema before proceeding next step.
    - Udate the Pydantic schema if required
3. **Import History Tracking:**
   - Track every file import in an `import_history` table (recording metadata such as filename, status, row counts, timestamps, errors/notes, etc., matching the project's schema/conventions).
   - Handle idempotency/duplicates cleanly and log failures accurately without silently dropping bad data.
    - Do not ignore foreign key referance.
    - COmplete the migration scripts one by one as per the import order.
4. **Implement parallel execution of data from the same file whenever possible:**
   - Verify the file name and hash before starting the export
   - rerun of the same data should no generate duplicate entry in db

### Source Files & Expected Headers (`/export`)

1. **`chart_of_accounts.csv`** (tab-delimited / CSV headers):
   `account`, `name`, `type`

2. **`fx_rates.csv`**:
   `date`, `currency`, `rate`

3. **`partners.csv`**:
   `partner_no`, `name`, `type`, `country`, `vat_id`, `iban`, `email`, `contact_person`, `city`, `created`

4. **`invoice.csv`**:
   `Rechnungsnr`, `Partnernr`, `Datum`, `Faellig`, `Waehrung`, `Netto`, `USt-Satz`, `USt`, `Brutto`, `Art`, `Beschreibung`, `Status`

5. **`bank_transactions.json`**:
   JSON payload with top-level `account_iban` (`str`), `currency` (`str`), and `transactions` array (`jsonb` / structured items containing `id`, `booking_date`, `value_date`, `amount`, `currency`, `counterparty_name`, `counterparty_iban`, `reference`).

### Deliverables
- Inspect the existing database schema, Pydantic models, and `claude.md` first so everything matches existing project conventions.
- Implement the header-to-column mapping dictionaries, Pydantic validation, `import_history` tracking, and CLI logic in `backend/cli.py` (plus any supporting helpers/tests needed).
- Complete the migration script for all files and wait for my input for the next step after i have teted with the file