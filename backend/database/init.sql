-- Accounting Migration Engine: database initialization.
--
-- The only schema file: tables, indexes, views and seed data. Safe to run again; it
-- then recreates the views and upgrades existing invoices and bank transactions.
--
-- Run with psql 15 or newer (the Docker image does this). The schema name comes
-- from the POSTGRES_SCHEMA environment variable, set in the root .env file.

\set ON_ERROR_STOP on
\getenv db_schema POSTGRES_SCHEMA
\if :{?db_schema}
\else
DO $$ BEGIN RAISE EXCEPTION 'POSTGRES_SCHEMA is not set'; END $$;
\endif

CREATE EXTENSION IF NOT EXISTS citext WITH SCHEMA public;

CREATE SCHEMA IF NOT EXISTS :"db_schema";
-- pg_temp last, so that a temporary table can never shadow a source table.
SET search_path TO :"db_schema", public, pg_temp;


-- ============================================================================
-- 1. USERS & SESSIONS (Authentication)
-- ============================================================================

CREATE TABLE IF NOT EXISTS users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email           CITEXT NOT NULL UNIQUE,
    password_hash   TEXT NOT NULL,
    session_token   TEXT UNIQUE,
    session_expiry  TIMESTAMPTZ, -- NULL when the user has no session
    CONSTRAINT ck_users_session CHECK ((session_token IS NULL) = (session_expiry IS NULL)),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_login_at   TIMESTAMPTZ
);


-- ============================================================================
-- 2. INGESTION BATCHES & AUDIT TRAIL
-- ============================================================================

CREATE TABLE IF NOT EXISTS import_history (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    batch_name       TEXT NOT NULL UNIQUE, -- file name and UTC timestamp, e.g., 'invoices_20261031T101500123456Z'
    source_file      TEXT NOT NULL,
    file_hash        CHAR(64) NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'), -- SHA-256, lowercase hex
    source_format    TEXT NOT NULL CHECK (source_format IN ('csv', 'json')),
    imported_by      UUID REFERENCES users(id) ON DELETE SET NULL,
    status           TEXT NOT NULL DEFAULT 'RUNNING'
                     CHECK (status IN ('RUNNING', 'COMPLETED_WITH_ERRORS', 'COMPLETED', 'FAILED')),
    records_read     INTEGER NOT NULL DEFAULT 0,
    records_loaded   INTEGER NOT NULL DEFAULT 0, -- inserted + updated
    records_flagged  INTEGER NOT NULL DEFAULT 0, -- rows with at least one import_errors entry
    records_inserted INTEGER NOT NULL DEFAULT 0,
    records_updated  INTEGER NOT NULL DEFAULT 0,
    records_skipped  INTEGER NOT NULL DEFAULT 0,
    records_rejected INTEGER NOT NULL DEFAULT 0,
    summary          TEXT,
    started_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at     TIMESTAMPTZ
);

-- Duplicate lookup before an import. Not unique: failed runs may be retried.
CREATE INDEX IF NOT EXISTS idx_import_history_file ON import_history(source_file, file_hash);

CREATE TABLE IF NOT EXISTS import_errors (
    id              BIGSERIAL PRIMARY KEY,
    batch_id        UUID NOT NULL REFERENCES import_history(id) ON DELETE RESTRICT,
    source_file     TEXT NOT NULL,
    source_row      INTEGER CHECK (source_row > 0), -- CSV row or JSON position; NULL for file-level errors
    business_key    TEXT,                           -- e.g., invoice number, if available
    error_code      VARCHAR(64) NOT NULL,           -- stable code or category
    error_message   TEXT NOT NULL,
    raw_record      JSONB,                          -- confidential: never log
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_import_errors_batch_row ON import_errors(batch_id, source_row);


-- ============================================================================
-- 3. CHART OF ACCOUNTS
-- ============================================================================

CREATE TABLE IF NOT EXISTS chart_of_accounts (
    account_code    VARCHAR(20) PRIMARY KEY,
    name            TEXT NOT NULL,
    account_type    VARCHAR(32) NOT NULL
                    CHECK (account_type IN ('asset', 'liability', 'revenue', 'expense')),
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    batch_id        UUID REFERENCES import_history(id) ON DELETE SET NULL,
    source_file     TEXT NOT NULL,
    source_row      INTEGER NOT NULL CHECK (source_row > 0),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- ============================================================================
-- 4. PARTNERS: CUSTOMERS & SUPPLIERS
-- ============================================================================

CREATE TABLE IF NOT EXISTS partners (
    partner_no      VARCHAR(32) PRIMARY KEY,
    name            TEXT NOT NULL,
    partner_type    VARCHAR(16) NOT NULL CHECK (partner_type IN ('customer', 'supplier')),
    country         VARCHAR(4),
    vat_id          VARCHAR(32),
    iban            VARCHAR(42),
    email           CITEXT,
    contact_person  TEXT,
    city            TEXT,
    created_date    DATE,
    batch_id        UUID REFERENCES import_history(id) ON DELETE SET NULL,
    source_file     TEXT NOT NULL,
    source_row      INTEGER NOT NULL CHECK (source_row > 0),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_partners_type ON partners(partner_type);
CREATE INDEX IF NOT EXISTS idx_partners_country ON partners(country);
CREATE INDEX IF NOT EXISTS idx_partners_vat_id ON partners(vat_id);


-- ============================================================================
-- 5. FX RATES (from fx_rates.csv)
-- ============================================================================

CREATE TABLE IF NOT EXISTS fx_rates (
    id              BIGSERIAL PRIMARY KEY,
    rate_date       DATE NOT NULL,
    currency        VARCHAR(8) NOT NULL,
    rate            NUMERIC(18, 6) NOT NULL CHECK (rate > 0), -- units of currency per 1 EUR, i.e. USD per 1 EUR
    batch_id        UUID REFERENCES import_history(id) ON DELETE SET NULL,
    source_file     TEXT NOT NULL,
    source_row      INTEGER NOT NULL CHECK (source_row > 0),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_fx_rates_date_currency UNIQUE (rate_date, currency)
);

CREATE INDEX IF NOT EXISTS idx_fx_rates_currency_date ON fx_rates(currency, rate_date);


-- ============================================================================
-- 6. INVOICES & BANK TRANSACTIONS
-- ============================================================================

CREATE TABLE IF NOT EXISTS invoices (
    invoice_no          VARCHAR(64) PRIMARY KEY, -- e.g., 'RE-2026-00213', 'ER-L00125-01369'
    partner_no          VARCHAR(32) REFERENCES partners(partner_no) ON DELETE RESTRICT,
    invoice_date        DATE NOT NULL,           -- Datum
    due_date            DATE,                    -- Faellig
    currency            VARCHAR(8) NOT NULL,     -- Waehrung ('EUR', 'USD')
    direction           VARCHAR(16) NOT NULL
                        CONSTRAINT ck_invoices_direction CHECK (direction IN ('receivable', 'payable')),
    -- Amounts are never negative. A credit note is marked by document_type only.
    net_amount          NUMERIC(14, 2) NOT NULL, -- Netto
    vat_rate_pct        NUMERIC(5, 2) NOT NULL,  -- USt-Satz (e.g., 19, 7, 0)
    vat_amount          NUMERIC(14, 2) NOT NULL, -- USt
    gross_amount        NUMERIC(14, 2) NOT NULL, -- Brutto
    document_type       VARCHAR(32) NOT NULL,    -- Art ('Rechnung', 'Gutschrift')
    description         TEXT,                    -- Beschreibung
    status              VARCHAR(32) NOT NULL,    -- Status ('open', 'corrected', etc.)
    CONSTRAINT ck_invoices_amounts CHECK (net_amount >= 0 AND vat_amount >= 0 AND gross_amount >= 0),
    -- Optional accounting & audit enrichment
    offset_account_code VARCHAR(20) REFERENCES chart_of_accounts(account_code) ON DELETE RESTRICT,
    batch_id            UUID REFERENCES import_history(id) ON DELETE SET NULL,
    source_file         TEXT NOT NULL,
    source_row          INTEGER NOT NULL CHECK (source_row > 0),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_invoices_partner_no ON invoices(partner_no);
CREATE INDEX IF NOT EXISTS idx_invoices_invoice_date ON invoices(invoice_date);
CREATE INDEX IF NOT EXISTS idx_invoices_due_date ON invoices(due_date);
CREATE INDEX IF NOT EXISTS idx_invoices_status ON invoices(status);
CREATE INDEX IF NOT EXISTS idx_invoices_document_type ON invoices(document_type);

CREATE TABLE IF NOT EXISTS bank_transactions (
    id                    BIGSERIAL PRIMARY KEY,
    external_tx_id        TEXT NOT NULL UNIQUE,    -- Transaction ID from JSON
    booking_date          DATE NOT NULL,
    value_date            DATE,
    currency              VARCHAR(8) NOT NULL,
    amount                NUMERIC(14, 2) NOT NULL  -- Never negative, see transaction_type
                          CONSTRAINT ck_bank_tx_amount CHECK (amount >= 0),
    transaction_type      VARCHAR(16) NOT NULL     -- credit: money in, debit: money out
                          CONSTRAINT ck_bank_tx_type CHECK (transaction_type IN ('credit', 'debit')),
    counterparty_name     TEXT,
    counterparty_iban     VARCHAR(42),
    remittance_info       TEXT,                    -- Original reference text
    document_references   TEXT[] NOT NULL DEFAULT '{}', -- Invoice numbers found in that text
    matched_invoice_no    VARCHAR(64) REFERENCES invoices(invoice_no) ON DELETE SET NULL,
    account_code          VARCHAR(20) REFERENCES chart_of_accounts(account_code) ON DELETE SET NULL,
    reconciliation_status VARCHAR(24) NOT NULL DEFAULT 'unmatched'
                          CHECK (reconciliation_status IN ('unmatched', 'suggested', 'matched', 'manual_review')),
    raw_payload           JSONB NOT NULL DEFAULT '{}'::jsonb,
    batch_id              UUID REFERENCES import_history(id) ON DELETE SET NULL,
    source_file           TEXT NOT NULL,
    source_row            INTEGER NOT NULL CHECK (source_row > 0),
    created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_bank_tx_booking_date ON bank_transactions(booking_date);
CREATE INDEX IF NOT EXISTS idx_bank_tx_iban ON bank_transactions(counterparty_iban);
CREATE INDEX IF NOT EXISTS idx_bank_tx_matched_invoice ON bank_transactions(matched_invoice_no);
CREATE INDEX IF NOT EXISTS idx_bank_tx_recon_status ON bank_transactions(reconciliation_status);


-- ============================================================================
-- UPGRADE of databases created before direction and transaction_type existed. Runs in
-- one transaction with the views, so signs and views never disagree. No-op otherwise.
-- ============================================================================
BEGIN;

ALTER TABLE invoices ADD COLUMN IF NOT EXISTS direction VARCHAR(16);
UPDATE invoices
SET net_amount = ABS(net_amount),
    vat_amount = ABS(vat_amount),
    gross_amount = ABS(gross_amount),
    direction = CASE WHEN document_type = 'Gutschrift' OR invoice_no LIKE 'ER-%'
                     THEN 'payable' ELSE 'receivable' END
WHERE direction IS NULL;
ALTER TABLE invoices
    ALTER COLUMN direction SET NOT NULL,
    DROP CONSTRAINT IF EXISTS ck_invoices_direction,
    ADD CONSTRAINT ck_invoices_direction CHECK (direction IN ('receivable', 'payable')),
    DROP CONSTRAINT IF EXISTS ck_invoices_amounts,
    ADD CONSTRAINT ck_invoices_amounts
        CHECK (net_amount >= 0 AND vat_amount >= 0 AND gross_amount >= 0);

ALTER TABLE bank_transactions ADD COLUMN IF NOT EXISTS transaction_type VARCHAR(16);
ALTER TABLE bank_transactions
    ADD COLUMN IF NOT EXISTS document_references TEXT[] NOT NULL DEFAULT '{}';
UPDATE bank_transactions t
SET transaction_type = CASE WHEN amount < 0 THEN 'debit' ELSE 'credit' END,
    amount = ABS(amount),
    document_references = ARRAY(
        -- Same pattern as ingestion/bank_transactions.py, in order of appearance.
        SELECT m.ref
        FROM (
            SELECT r.match[1] AS ref, MIN(r.position) AS position
            FROM regexp_matches(
                t.remittance_info, '\m((?:RE|ER)-[A-Z0-9]+(?:-[A-Z0-9]+)*)(?!-?\w)', 'g'
            ) WITH ORDINALITY AS r(match, position)
            GROUP BY 1
        ) m
        ORDER BY m.position
    )
WHERE transaction_type IS NULL;
ALTER TABLE bank_transactions
    ALTER COLUMN transaction_type SET NOT NULL,
    DROP CONSTRAINT IF EXISTS ck_bank_tx_type,
    ADD CONSTRAINT ck_bank_tx_type CHECK (transaction_type IN ('credit', 'debit')),
    DROP CONSTRAINT IF EXISTS ck_bank_tx_amount,
    ADD CONSTRAINT ck_bank_tx_amount CHECK (amount >= 0);


-- ============================================================================
-- 7. REPORTING VIEWS
-- ============================================================================

-- ============================================================================
-- vw_invoice_payment_allocations: which payment settles which invoice
--
-- Derived on every query, nothing is stored. One row per payment and invoice;
-- amount has the currency and sign of the payment. match_method says why:
--   confirmed        reconciliation_status 'matched' with a matched_invoice_no
--   reference        the text names exactly one invoice, and money moved in the
--                    direction that invoice expects. The whole payment counts, also
--                    if the amount differs: verified_status reports the difference
--   split_reference  the text names several invoices in the payment's currency, and
--                    their amounts add up to the payment exactly
-- Only 'unmatched' payments are derived: 'suggested' and 'manual_review' wait for a
-- decision. An amount or a name alone never makes a match, and a text that names an
-- unknown invoice makes none at all.
-- ============================================================================
CREATE OR REPLACE VIEW :"db_schema".vw_invoice_payment_allocations AS
WITH signed AS (
    -- Stored amounts are positive: money out becomes negative again here.
    SELECT
        id, currency, reconciliation_status, matched_invoice_no, document_references,
        CASE WHEN transaction_type = 'debit' THEN -amount ELSE amount END AS amount
    FROM bank_transactions
),
named AS (
    SELECT DISTINCT t.id, t.amount, t.currency, r.invoice_no
    FROM signed t
    CROSS JOIN LATERAL unnest(t.document_references) AS r(invoice_no)
    WHERE t.reconciliation_status = 'unmatched'
),
expected AS (
    SELECT
        n.id,
        n.amount,
        n.invoice_no,
        n.currency IS NOT DISTINCT FROM i.currency AS same_currency,
        -- What the invoice expects on the bank account: money out is negative.
        CASE WHEN i.invoice_no LIKE 'ER-%' THEN -1 ELSE 1 END
            * CASE WHEN i.document_type = 'Gutschrift'
                   THEN -ABS(i.gross_amount) ELSE i.gross_amount END AS expected_amount
    FROM named n
    LEFT JOIN invoices i ON i.invoice_no = n.invoice_no
),
per_payment AS (
    -- Window functions instead of a self-join: the planner badly underestimates the
    -- number of payments here and would compare every pair of rows.
    SELECT
        e.*,
        COUNT(*) OVER w AS invoices,
        COUNT(e.expected_amount) OVER w AS known_invoices,
        SUM(e.expected_amount) OVER w AS total,
        BOOL_AND(e.same_currency) OVER w AS all_same_currency
    FROM expected e
    WINDOW w AS (PARTITION BY e.id)
)
SELECT
    t.id AS transaction_id,
    t.matched_invoice_no AS invoice_no,
    t.amount,
    'confirmed' AS match_method
FROM signed t
WHERE t.reconciliation_status = 'matched'
  AND t.matched_invoice_no IS NOT NULL
UNION ALL
SELECT
    p.id,
    p.invoice_no,
    CASE WHEN p.invoices = 1 THEN p.amount ELSE p.expected_amount END,
    CASE WHEN p.invoices = 1 THEN 'reference' ELSE 'split_reference' END
FROM per_payment p
WHERE p.known_invoices = p.invoices -- every named invoice exists
  AND CASE
          WHEN p.invoices = 1 THEN SIGN(p.amount) = SIGN(p.expected_amount)
          ELSE p.all_same_currency AND p.total = p.amount
      END;

-- ============================================================================
-- vw_invoice_financials: exactly one row per invoice
--
-- FX        rate = units of foreign currency per 1 EUR, so EUR = amount / rate.
--           The latest rate on or before invoice_date or booking_date is used.
--           No rate means NULL, never zero.
-- Signs     Stored amounts are never negative. "Signed" amounts make credit notes
--           (Gutschrift) negative. Payments count as negative if transaction_type is
--           'debit', which vw_invoice_payment_allocations already applies.
--           Payments are turned into the invoice's sign: receipts settle customer
--           invoices, outgoing payments settle supplier invoices, and refunds
--           (the opposite direction) settle credit notes or reverse a payment.
-- Payments  From vw_invoice_payment_allocations.
-- Verified  verified_status compares the invoice with its payments. The status in
--           the invoice file (invoices.status) is not used.
-- Customer  From the invoice number: RE- is a customer, ER- a supplier invoice. Not
--           invoices.direction, which is 'payable' for customer credit notes too.
-- ============================================================================
CREATE OR REPLACE VIEW :"db_schema".vw_invoice_financials AS
WITH invoice_base AS (
    SELECT
        i.*,
        p.name AS partner_name,
        p.partner_type,
        i.invoice_no LIKE 'RE-%' AS is_customer,
        i.invoice_no LIKE 'ER-%' AS is_supplier,
        i.document_type = 'Gutschrift' AS is_credit_note,
        CASE WHEN i.document_type = 'Gutschrift'
             THEN -ABS(i.gross_amount) ELSE i.gross_amount END AS gross_signed
    FROM invoices i
    LEFT JOIN partners p ON p.partner_no = i.partner_no
),
invoice_fx AS (
    SELECT
        b.*,
        CASE WHEN b.currency = 'EUR' THEN 1::NUMERIC ELSE r.rate END AS fx_rate,
        r.rate_date AS fx_rate_date
    FROM invoice_base b
    LEFT JOIN LATERAL (
        SELECT f.rate, f.rate_date
        FROM fx_rates f
        WHERE b.currency <> 'EUR'
          AND f.currency = b.currency
          AND f.rate_date <= b.invoice_date
        ORDER BY f.rate_date DESC
        LIMIT 1
    ) r ON TRUE
),
confirmed_transactions AS (
    SELECT
        a.invoice_no AS matched_invoice_no,
        t.currency,
        t.booking_date,
        a.match_method,
        CASE WHEN a.invoice_no LIKE 'ER-%' THEN -a.amount ELSE a.amount END
            AS settlement_amount
    FROM vw_invoice_payment_allocations a
    JOIN bank_transactions t ON t.id = a.transaction_id
),
transaction_fx AS (
    SELECT
        t.*,
        ROUND(
            t.settlement_amount
            / CASE WHEN t.currency = 'EUR' THEN 1::NUMERIC ELSE r.rate END,
            2
        ) AS settlement_amount_eur
    FROM confirmed_transactions t
    LEFT JOIN LATERAL (
        SELECT f.rate
        FROM fx_rates f
        WHERE t.currency <> 'EUR'
          AND f.currency = t.currency
          AND f.rate_date <= t.booking_date
        ORDER BY f.rate_date DESC
        LIMIT 1
    ) r ON TRUE
),
invoice_payments AS (
    -- Aggregated before the join, so that payments never multiply invoices.
    SELECT
        matched_invoice_no,
        COUNT(*) AS transaction_count,
        MAX(booking_date) AS latest_transaction_date,
        SUM(settlement_amount) AS paid,
        STRING_AGG(DISTINCT match_method, ', ' ORDER BY match_method) AS match_methods,
        MIN(currency) AS min_currency,
        MAX(currency) AS max_currency,
        COUNT(*) FILTER (WHERE settlement_amount_eur IS NULL) AS missing_rates,
        CASE WHEN COUNT(*) = COUNT(settlement_amount_eur)
             THEN SUM(settlement_amount_eur) END AS paid_eur
    FROM transaction_fx
    GROUP BY matched_invoice_no
),
invoice_totals AS (
    SELECT
        i.*,
        COALESCE(p.transaction_count, 0) AS transaction_count,
        p.latest_transaction_date,
        p.match_methods,
        ROUND(i.gross_amount / i.fx_rate, 2) AS gross_eur,
        ROUND(i.gross_signed / i.fx_rate, 2) AS gross_eur_signed,
        (p.min_currency <> i.currency OR p.max_currency <> i.currency) IS TRUE
            AS has_currency_mismatch,
        -- A missing partner is not a conflict; a partner of the other kind is.
        (i.is_customer AND i.partner_type = 'supplier'
            OR i.is_supplier AND i.partner_type = 'customer') IS TRUE
            AS has_direction_conflict,
        CASE
            WHEN p.matched_invoice_no IS NULL THEN 0
            WHEN p.min_currency = i.currency AND p.max_currency = i.currency THEN p.paid
        END AS paid,
        CASE WHEN p.matched_invoice_no IS NULL THEN 0 ELSE p.paid_eur END AS paid_eur,
        i.fx_rate IS NULL OR COALESCE(p.missing_rates, 0) > 0 AS is_missing_rate
    FROM invoice_fx i
    LEFT JOIN invoice_payments p ON p.matched_invoice_no = i.invoice_no
),
invoice_balances AS (
    SELECT
        t.*,
        t.gross_signed - t.paid AS pending,
        t.gross_eur_signed - t.paid_eur AS pending_eur,
        -- With one currency the balance is settled in that currency and then
        -- converted, so exchange differences never look like open amounts.
        CASE WHEN t.has_currency_mismatch THEN t.gross_eur_signed - t.paid_eur
             ELSE ROUND((t.gross_signed - t.paid) / t.fx_rate, 2)
        END AS pending_eur_signed,
        -- Compared in one unit: the invoice currency, or EUR if payments differ.
        CASE WHEN t.has_currency_mismatch THEN t.gross_eur_signed ELSE t.gross_signed
        END AS due_compared,
        CASE WHEN t.has_currency_mismatch THEN t.paid_eur ELSE t.paid
        END AS paid_compared,
        -- Same-currency amounts are exact cents; converted ones carry rounding.
        CASE WHEN t.has_currency_mismatch THEN 0.01 ELSE 0.005 END AS tolerance
    FROM invoice_totals t
),
invoice_status AS (
    SELECT
        b.*,
        CASE
            WHEN b.has_direction_conflict THEN 'requires_review'
            WHEN b.due_compared IS NULL OR b.paid_compared IS NULL THEN 'requires_review'
            WHEN ABS(b.due_compared - b.paid_compared) <= b.tolerance THEN 'completed'
            -- The rest could be an exchange difference, so finance decides.
            WHEN b.has_currency_mismatch THEN 'requires_review'
            WHEN b.paid_compared = 0 THEN 'pending'
            -- Money moved in the wrong direction for this document.
            WHEN SIGN(b.paid_compared) <> SIGN(b.due_compared) THEN 'requires_review'
            WHEN ABS(b.paid_compared) < ABS(b.due_compared) THEN 'partially_completed'
            ELSE 'overpaid'
        END AS transaction_status,
        -- A missing rate must not hide that the invoice itself is open.
        COALESCE(b.due_compared - b.paid_compared, b.pending, b.gross_signed)
            > b.tolerance AS is_open,
        CASE WHEN b.is_credit_note THEN -1 ELSE 1 END
            * COALESCE(b.due_compared - b.paid_compared, b.pending, b.gross_signed)
            > b.tolerance AS is_outstanding
    FROM invoice_balances b
)
SELECT
    s.invoice_no AS invoice_number,
    s.invoice_date,
    s.due_date,
    s.document_type AS invoice_type,
    s.partner_no AS partner_number,
    s.partner_name,
    s.partner_type,
    s.currency,
    s.gross_amount,
    s.gross_eur AS gross_amount_eur,
    s.paid AS paid_amount,
    s.paid_eur AS paid_amount_eur,
    s.pending AS pending_amount,
    s.pending_eur AS pending_amount_eur,
    s.transaction_status,
    s.transaction_count,
    s.latest_transaction_date,
    s.fx_rate,
    s.fx_rate_date,
    CASE
        WHEN s.is_missing_rate THEN 'missing_rate'
        WHEN s.currency = 'EUR' AND NOT s.has_currency_mismatch THEN 'not_required'
        ELSE 'available'
    END AS fx_status,
    CASE
        WHEN s.transaction_status = 'requires_review' THEN 'requires_review'
        WHEN s.transaction_count = 0 THEN 'unverified'
        WHEN s.transaction_status = 'completed' THEN 'verified'
        ELSE 'amount_mismatch'
    END AS verified_status,
    s.batch_id,
    s.source_file,
    s.source_row,
    s.created_at,
    s.updated_at,
    s.is_customer AS is_customer_invoice,
    s.is_supplier AS is_supplier_invoice,
    s.is_credit_note,
    s.is_open,
    -- CURRENT_DATE of the database session. For another reporting date use
    -- is_open AND due_date < :reporting_date, as in dashboard_kpis.sql.
    (s.is_open AND s.due_date < CURRENT_DATE) IS TRUE AS is_overdue,
    CASE WHEN s.is_open AND s.due_date < CURRENT_DATE
         THEN CURRENT_DATE - s.due_date ELSE 0 END AS days_overdue,
    s.transaction_status = 'completed' AS is_fully_paid,
    s.transaction_status = 'partially_completed' AS is_partially_paid,
    s.is_missing_rate AS is_missing_fx_rate,
    1 AS invoice_count,
    s.gross_eur_signed AS gross_amount_eur_signed,
    s.pending_eur_signed AS pending_amount_eur_signed,
    s.pending_eur - s.pending_eur_signed AS fx_difference_eur,
    s.has_currency_mismatch,
    s.has_direction_conflict,
    s.match_methods,
    -- Charts and KPIs: every document is on one side with a positive balance. Credit
    -- notes are payable.
    s.direction,
    CASE WHEN s.is_credit_note THEN -s.pending_eur_signed ELSE s.pending_eur_signed END
        AS balance_eur,
    s.is_outstanding
FROM invoice_status s;

COMMENT ON VIEW :"db_schema".vw_invoice_financials IS
    'One row per invoice. Use pending_amount_eur_signed for balances; see docs/invoice-financials-view.md.';

-- ============================================================================
-- vw_unmatched_payments: TODO list of payments that need a decision
--
-- Payments that settle no invoice, or an invoice whose payments differ from its amount
-- (amount_differs). The same rule as in the bank reconciliation chart. Contains customer data: do not
-- export it into the repository. The counterparty IBAN is left out on purpose.
-- ============================================================================
CREATE OR REPLACE VIEW :"db_schema".vw_unmatched_payments AS
WITH assigned AS (
    SELECT
        a.transaction_id,
        BOOL_AND(f.transaction_status = 'completed') AS is_equal,
        STRING_AGG(a.invoice_no, ', ' ORDER BY a.invoice_no) AS invoice_numbers
    FROM vw_invoice_payment_allocations a
    JOIN vw_invoice_financials f ON f.invoice_number = a.invoice_no
    GROUP BY a.transaction_id
)
SELECT
    t.id AS transaction_id,
    t.external_tx_id,
    t.booking_date,
    t.amount,
    t.currency,
    t.counterparty_name,
    t.remittance_info,
    CASE
        WHEN a.transaction_id IS NOT NULL THEN 'amount_differs'
        WHEN t.reconciliation_status = 'matched' THEN 'matched_without_invoice'
        WHEN t.reconciliation_status <> 'unmatched' THEN 'awaiting_decision'
        -- An exact number, but unknown, in the wrong direction or not adding up.
        WHEN cardinality(t.document_references) > 0 THEN 'reference_not_usable'
        WHEN t.remittance_info ~* '\m(RE|ER)[ _/.-]*[0-9L]' THEN 'similar_reference'
        ELSE 'no_reference'
    END AS review_reason,
    t.source_file,
    t.source_row,
    t.transaction_type,
    a.invoice_numbers -- only with amount_differs
FROM bank_transactions t
LEFT JOIN assigned a ON a.transaction_id = t.id
WHERE a.is_equal IS DISTINCT FROM TRUE;

-- ============================================================================
-- vw_import_metrics: exactly one row, independent of invoices
--
-- Every table is aggregated on its own, so no join can repeat a count. Warnings
-- are not errors. File-level errors (no source_row) describe a FAILED run and are
-- counted as that run only. A retry of the same file content replaces the
-- rejections of earlier runs.
-- ============================================================================
CREATE OR REPLACE VIEW :"db_schema".vw_import_metrics AS
WITH latest_runs AS (
    SELECT DISTINCT ON (source_file, file_hash) id
    FROM import_history
    WHERE status IN ('COMPLETED', 'COMPLETED_WITH_ERRORS')
    ORDER BY source_file, file_hash, started_at DESC
),
rejected AS (
    SELECT DISTINCT e.batch_id, e.source_row
    FROM import_errors e
    JOIN latest_runs r ON r.id = e.batch_id
    WHERE e.source_row IS NOT NULL
      AND e.error_code NOT LIKE 'WARNING\_%'
)
SELECT
    (SELECT COUNT(*) FROM rejected) AS rejected_records,
    h.failed_imports,
    h.unresolved_failed_imports,
    (SELECT COUNT(*) FROM rejected) + h.failed_imports AS import_errors,
    (SELECT COUNT(*) FROM import_errors WHERE error_code LIKE 'WARNING\_%') AS warnings,
    b.unmatched_transactions,
    h.last_import_started_at,
    h.last_import_completed_at,
    i.latest_invoice_date,
    b.latest_booking_date,
    GREATEST(i.latest_invoice_date, b.latest_booking_date, f.latest_rate_date)
        AS latest_business_date,
    GREATEST(
        i.updated_at, b.updated_at, f.updated_at,
        (SELECT MAX(updated_at) FROM partners),
        (SELECT MAX(updated_at) FROM chart_of_accounts)
    ) AS latest_record_changed_at
FROM (
    SELECT
        COUNT(*) FILTER (WHERE r.status = 'FAILED') AS failed_imports,
        COUNT(*) FILTER (
            WHERE r.status = 'FAILED'
              AND NOT EXISTS (
                  SELECT 1 FROM import_history later
                  WHERE later.source_file = r.source_file
                    AND later.started_at > r.started_at
                    AND later.status IN ('COMPLETED', 'COMPLETED_WITH_ERRORS')
              )
        ) AS unresolved_failed_imports,
        MAX(r.started_at) AS last_import_started_at,
        MAX(r.completed_at)
            FILTER (WHERE r.status IN ('COMPLETED', 'COMPLETED_WITH_ERRORS'))
            AS last_import_completed_at
    FROM import_history r
) h
CROSS JOIN (
    SELECT
        COUNT(*) FILTER (
            WHERE t.id NOT IN (SELECT transaction_id FROM vw_invoice_payment_allocations)
        ) AS unmatched_transactions,
        MAX(t.booking_date) AS latest_booking_date,
        MAX(t.updated_at) AS updated_at
    FROM bank_transactions t
) b
CROSS JOIN (
    SELECT MAX(invoice_date) AS latest_invoice_date, MAX(updated_at) AS updated_at
    FROM invoices
) i
CROSS JOIN (
    SELECT MAX(rate_date) AS latest_rate_date, MAX(updated_at) AS updated_at
    FROM fx_rates
) f;

COMMIT;


-- ============================================================================
-- 8. SEED DATA
-- ============================================================================

-- Seed an initial admin user account without an active session.
-- Replace '<argon2_or_bcrypt_hash>' with a real password hash generated
-- by your application (e.g., Argon2id or bcrypt)—never store plaintext passwords.
INSERT INTO users (
    email,
    password_hash,
    session_token,
    session_expiry,
    last_login_at
)
VALUES (
    'admin@agentf.com',
    '$2y$12$VsKMYvfAZrKbawinYF4y4u5Er7QABZavPsz5NlnU5UU5XJNfojtWe',
    NULL,
    NULL,
    NULL
)
ON CONFLICT (email) DO NOTHING; -- Avoid failing if the admin account already exists
