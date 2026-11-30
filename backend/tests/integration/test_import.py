"""Imports against real PostgreSQL. All data here is made up.

Skipped unless TEST_POSTGRES_* is set. Tables are truncated, so the database name
must end in _test. See backend/README.md.
"""

import json
import os
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

import cli
from database import connection
from ingestion import persistence, runner

pytestmark = pytest.mark.skipif(
    "TEST_POSTGRES_HOST" not in os.environ, reason="TEST_POSTGRES_* is not set"
)


@pytest.fixture
def db(tmp_path):
    def query(sql, **params):
        with connection.get_engine().begin() as c:
            result = c.execute(text(sql), params)
            return result.mappings().all() if result.returns_rows else None

    def write(name, content):
        (tmp_path / name).write_text(content, encoding="utf-8")

    def run(name=None, *extra):
        return cli.main(["export", *(["--file", name] if name else []), *extra])

    def last():
        rows = query("SELECT * FROM import_history ORDER BY started_at DESC LIMIT 1")
        return SimpleNamespace(**rows[0])

    def codes():
        rows = query("SELECT error_code FROM import_errors WHERE batch_id = :b ORDER BY 1", b=last().id)
        return [row["error_code"] for row in rows]

    return SimpleNamespace(query=query, write=write, run=run, last=last, codes=codes)


def partners(*rows):
    header = "partner_no,name,type,country,vat_id,iban,email,contact_person,city,created\n"
    return header + "".join(f"{no},{name},{kind},DE,,,,,,2020-01-01\n" for no, name, kind in rows)


def invoices(*rows):
    header = "Rechnungsnr;Partnernr;Datum;Faellig;Waehrung;Netto;USt-Satz;USt;Brutto;Art;Beschreibung;Status\n"
    return header + "".join(
        f"{no};{partner};31.01.2026;;EUR;{net},00;0;0,00;{net},00;Rechnung;t;s\n"
        for no, partner, net in rows
    )


def bank(*rows, iban="X"):
    items = [
        {"id": i, "booking_date": "2026-01-01", "value_date": None, "amount": a, "currency": "EUR",
         "counterparty_name": None, "counterparty_iban": None, "reference": "Zahlung RE-2026-00478 danke"}
        for i, a in rows
    ]  # fmt: skip
    return json.dumps({"account_iban": iban, "currency": "EUR", "transactions": items})


K1 = partners(("K1", "a", "customer"))


def counts(h):
    return (h.records_read, h.records_inserted, h.records_updated, h.records_skipped, h.records_rejected)


def write_all(db):
    db.write("partners.csv", K1)
    db.write("fx_rates.csv", "date,currency,rate\n2026-01-02,USD,1.0825\n")
    db.write("chart_of_accounts.csv", "account\tname\ttype\n1200\tBank\tasset\n")
    db.write("invoices.csv", invoices(("RE-1", "K1", 100)))
    db.write("bank_transactions.json", bank(("t1", -1.5)))


def test_all_files_in_order_with_lineage(db):
    write_all(db)
    assert db.run() == 0
    runs = db.query("SELECT * FROM import_history ORDER BY started_at")
    assert [r["source_file"] for r in runs] == list(runner.DEFAULT_IMPORT_ORDER)
    assert {r["status"] for r in runs} == {"COMPLETED"}
    assert all(r["completed_at"] and r["batch_name"].endswith("Z") for r in runs)
    for table in ("partners", "fx_rates", "chart_of_accounts", "invoices"):
        (row,) = db.query(f"SELECT * FROM {table}")
        assert row["source_row"] == 2 and row["batch_id"]
    (row,) = db.query("SELECT * FROM bank_transactions")
    assert (str(row["amount"]), row["transaction_type"], row["source_row"]) == ("1.50", "debit", 1)
    assert row["document_references"] == ["RE-2026-00478"]
    assert row["remittance_info"] == "Zahlung RE-2026-00478 danke"
    assert row["raw_payload"]["transaction"]["amount"] == "-1.5"
    (row,) = db.query("SELECT * FROM invoices")
    assert row["direction"] == "receivable"
    (row,) = db.query("SELECT * FROM bank_transactions")
    assert row["raw_payload"]["account_iban"] == "X"


def test_same_file_is_not_imported_twice(db):
    write_all(db)
    assert db.run() == db.run() == 0
    assert db.query("SELECT count(*) AS n FROM import_history")[0]["n"] == 5


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252"])
def test_special_characters_reach_the_database(db, tmp_path, encoding):
    content = partners(("K1", "äöüÄÖÜß€", "customer"))
    (tmp_path / "partners.csv").write_bytes(content.encode(encoding))
    assert db.run("partners.csv") == 0
    assert db.query("SELECT name FROM partners")[0]["name"] == "äöüÄÖÜß€"
    expected = "cp1252" if encoding == "cp1252" else "utf-8-sig"
    assert f"Encoding: {expected}." in db.last().summary


def test_mixed_encoding_fails_without_loading(db, tmp_path):
    content = K1.encode() + "K2,ä".encode() + "ö\n".encode("cp1252")
    (tmp_path / "partners.csv").write_bytes(content)
    assert db.run("partners.csv") == 2
    assert db.codes() == ["MIXED_ENCODING"]
    assert db.query("SELECT * FROM partners") == []


def test_changed_file_updates_only_changed_rows(db):
    db.write("partners.csv", partners(("K1", "a", "customer"), ("K2", "b", "customer")))
    db.run("partners.csv")
    first = db.last().id
    db.write("partners.csv", partners(("K2", "new", "customer"), ("K1", "a", "customer"), ("K3", "c", "supplier")))
    db.run("partners.csv")
    assert counts(db.last()) == (3, 1, 1, 1, 0)
    rows = {r["partner_no"]: r for r in db.query("SELECT * FROM partners")}
    assert rows["K1"]["batch_id"] == first
    assert rows["K2"]["batch_id"] == db.last().id and rows["K2"]["source_row"] == 2


def test_bad_rows_are_recorded_and_good_rows_load(db):
    db.write("partners.csv", partners(("K1", "a", "customer"), ("K2", "b", "nonsense"), ("K3", "", "customer")))
    assert db.run("partners.csv") == 1
    assert db.last().status == "COMPLETED_WITH_ERRORS"
    assert counts(db.last()) == (3, 1, 0, 0, 2)
    (row, _) = db.query("SELECT * FROM import_errors ORDER BY source_row")
    assert (row["source_row"], row["business_key"], row["error_code"]) == (3, "K2", "VALIDATION_ERROR")
    assert row["raw_record"]["type"] == "nonsense"


def test_unknown_partner_is_rejected_and_loads_on_retry(db):
    db.write("partners.csv", K1)
    db.run("partners.csv")
    db.write("invoices.csv", invoices(("RE-1", "K1", 1), ("RE-2", "K2", 2)))
    assert db.run("invoices.csv") == 1
    assert db.codes() == ["Invalid Data"]
    (error,) = db.query("SELECT error_message FROM import_errors")
    assert error["error_message"] == "REFERENCE_NOT_FOUND: partner_no does not exist in partners."
    db.write("partners.csv", partners(("K1", "a", "customer"), ("K2", "b", "customer")))
    db.run("partners.csv")
    assert db.run("invoices.csv") == 0
    assert counts(db.last()) == (2, 1, 0, 1, 0)


def test_sql_foreign_key_is_the_backstop(db, monkeypatch):
    monkeypatch.setattr(persistence, "missing_reference", lambda context, values: None)
    db.write("partners.csv", K1)
    db.run("partners.csv")
    db.write("invoices.csv", invoices(("RE-2", "K2", 2), ("RE-1", "K1", 1)))
    assert db.run("invoices.csv") == 1
    assert counts(db.last()) == (2, 1, 0, 0, 1)
    assert db.codes() == ["Invalid Data"]


def test_database_rejection_is_isolated_to_its_row(db):
    db.write("partners.csv", partners(("K1", "a\x00b", "customer"), ("K2", "b", "customer")))
    assert db.run("partners.csv") == 1
    assert counts(db.last()) == (2, 1, 0, 0, 1)
    assert db.codes() == ["DATABASE_REJECTED"]


def test_last_duplicate_row_wins(db):
    rows = [("K1", "a", "customer"), ("K1", "b", "customer"), ("K1", "c", "customer"), ("K1", "c", "customer")]
    db.write("partners.csv", partners(*rows))
    assert db.run("partners.csv") == 1
    assert counts(db.last()) == (4, 1, 0, 1, 2)
    assert db.query("SELECT name FROM partners")[0]["name"] == "c"


def test_retrying_the_base_file_keeps_newer_delta_values(db):
    db.write("partners.csv", K1)
    db.run("partners.csv")
    db.write("invoices.csv", invoices(("RE-1", "K1", 100), ("RE-2", "K9", 5), ("RE-3", "K1", 3)))
    assert db.run("invoices.csv") == 1
    db.write("invoices_delta_2026-10-31.csv", invoices(("RE-1", "K1", 200)))
    assert db.run("invoices_delta_2026-10-31.csv") == 0
    assert counts(db.last()) == (1, 0, 1, 0, 0)
    assert db.run("invoices.csv") == 1
    assert counts(db.last()) == (3, 0, 0, 2, 1)
    assert db.codes() == ["Invalid Data", "WARNING_NEWER_VALUE_KEPT"]
    amount = db.query("SELECT net_amount FROM invoices WHERE invoice_no = 'RE-1'")
    assert str(amount[0]["net_amount"]) == "200.00"


def test_delta_order_is_enforced(db, capsys):
    db.write("partners.csv", K1)
    db.run("partners.csv")
    late, early = "invoices_delta_2026-11-30.csv", "invoices_delta_2026-10-31.csv"
    for name in ("invoices.csv", late, early):
        db.write(name, invoices(("RE-1", "K1", len(name))))
    assert db.run(late) == 2
    assert db.run("invoices.csv") == db.run(late) == 0
    assert db.run(early) == 2
    assert "later date" in capsys.readouterr().err


def test_reimport_keeps_reconciliation_results(db):
    write_all(db)
    db.run()
    db.query("UPDATE bank_transactions SET account_code = '1200', reconciliation_status = 'matched', matched_invoice_no = 'RE-1'")
    db.query("UPDATE invoices SET offset_account_code = '1200'")
    db.write("bank_transactions.json", bank(("t1", -2.5)))
    db.write("invoices.csv", invoices(("RE-1", "K1", 101)))
    assert db.run("bank_transactions.json") == db.run("invoices.csv") == 0
    (row,) = db.query("SELECT * FROM bank_transactions")
    assert (row["account_code"], row["reconciliation_status"], row["matched_invoice_no"]) == ("1200", "matched", "RE-1")
    assert str(row["amount"]) == "2.50"
    assert db.query("SELECT offset_account_code AS a FROM invoices")[0]["a"] == "1200"


@pytest.mark.parametrize("workers", ["1", "8"])
def test_parallel_load_is_complete_and_deterministic(db, workers):
    db.write("partners.csv", K1)
    db.run("partners.csv")
    rows = [(f"RE-{n % 2500}", "K9" if n % 50 == 0 else "K1", n) for n in range(5000)]
    db.write("invoices.csv", invoices(*rows))
    assert db.run("invoices.csv", "--workers", workers) == 1
    assert counts(db.last()) == (5000, 2450, 0, 0, 2550)
    stored = db.query("SELECT count(*) AS n, min(net_amount) AS low, count(DISTINCT source_row) AS r FROM invoices")[0]
    assert (stored["n"], str(stored["low"]), stored["r"]) == (2450, "2501.00", 2450)


def test_crash_in_one_chunk_counts_only_committed_rows(db, monkeypatch):
    monkeypatch.setattr(runner, "CHUNK_SIZE", 10)
    original = persistence.upsert

    def fail(connection_, context, values, row):
        if values["partner_no"] == "K25":
            raise RuntimeError("SECRET row data")
        return original(connection_, context, values, row)

    monkeypatch.setattr(persistence, "upsert", fail)
    db.write("partners.csv", partners(*((f"K{n}", "n", "customer") for n in range(50))))
    assert db.run("partners.csv", "--workers", "2") == 2
    stored = db.query("SELECT count(*) AS n FROM partners")[0]["n"]
    assert db.last().status == "FAILED" and db.last().records_inserted == stored
    assert "SECRET" not in db.last().summary and db.codes() == ["UNEXPECTED_ERROR"]
    monkeypatch.setattr(persistence, "upsert", original)
    assert db.run("partners.csv") == 0
    assert db.query("SELECT count(*) AS n FROM partners")[0]["n"] == 50


def test_failed_file_stops_later_files(db):
    write_all(db)
    db.write("partners.csv", "wrong,header\n")
    assert db.run() == 2
    assert db.last().source_file == "partners.csv" and db.last().status == "FAILED"
    assert db.codes() == ["HEADER_MISMATCH"]


def test_running_run_blocks_until_recovered(db, capsys):
    db.write("partners.csv", K1)
    db.run("partners.csv")
    db.query("UPDATE import_history SET status = 'RUNNING', completed_at = NULL")
    assert db.run("partners.csv") == 0
    assert "DUPLICATE" in capsys.readouterr().out
    assert cli.main(["recover"]) == 0
    assert db.last().status == "FAILED" and db.last().completed_at
    assert db.run("partners.csv") == 0
    assert counts(db.last()) == (1, 0, 0, 1, 0)


def test_concurrent_import_and_recover_are_refused(db):
    db.write("partners.csv", K1)
    other = create_engine(connection.get_settings().database_url)
    with other.connect() as c:
        c.execute(text(f"SELECT pg_advisory_lock({runner.IMPORT_LOCK})"))
        assert db.run("partners.csv") == cli.main(["recover"]) == 2
    other.dispose()
    assert db.run("partners.csv") == 0


def test_schema_drift_is_detected(db):
    db.write("partners.csv", K1)
    db.query("ALTER TABLE partners ALTER COLUMN city TYPE VARCHAR(5)")
    try:
        assert db.run("partners.csv") == 2
        assert db.codes() == ["SCHEMA_MISMATCH"]
        assert "city may exceed its SQL length" in db.last().summary
    finally:
        db.query("ALTER TABLE partners ALTER COLUMN city TYPE TEXT")


def test_output_contains_no_row_data(db, capsys):
    db.write("partners.csv", partners(("SECRET", "SECRET", "SECRET")))
    db.run("partners.csv")
    captured = capsys.readouterr()
    assert "SECRET" not in captured.out + captured.err


DELTA = "invoices_delta_2026-10-31.csv"


def statuses(*rows):
    """(invoice, amount, status) rows; K9 does not exist, so it keeps a file retryable."""
    lines = invoices(*((no, "K1", net) for no, net, _ in rows)).splitlines(keepends=True)
    body = [line.replace(";t;s", f";t;{row[2]}") for line, row in zip(lines[1:], rows, strict=True)]
    return lines[0] + "".join(body)


def stored(db):
    (row,) = db.query("SELECT * FROM invoices WHERE invoice_no = 'RE-1'")
    return str(row["net_amount"]), row["status"]


@pytest.fixture
def k1(db):
    db.write("partners.csv", K1)
    db.run("partners.csv")


@pytest.mark.parametrize("order", [1, -1])
def test_corrected_beats_open_in_one_file(db, k1, order):
    rows = [("RE-1", 100, "open"), ("RE-1", 120, "corrected")][::order]
    db.write("invoices.csv", statuses(*rows))
    assert db.run("invoices.csv") == 1
    assert stored(db) == ("120.00", "corrected")
    assert counts(db.last()) == (2, 1, 0, 0, 1)


@pytest.mark.parametrize(
    ("base", "delta", "expected", "codes"),
    [
        ("open", "corrected", ("200.00", "corrected"), ["Added Corrected Data"]),
        ("open", "open", ("200.00", "open"), ["Added Latest Record"]),
        ("corrected", "corrected", ("200.00", "corrected"), ["Added Latest Record"]),
        ("corrected", "open", ("100.00", "corrected"), ["Added Corrected Data"]),
        ("open", "paid", ("100.00", "open"), ["Invalid Data"]),
    ],
)
def test_corrected_beats_open_across_files(db, k1, base, delta, expected, codes):
    db.write("invoices.csv", statuses(("RE-1", 100, base)))
    db.write(DELTA, statuses(("RE-1", 200, delta)))
    rejected = expected[0] == "100.00"
    assert db.run("invoices.csv") == 0
    assert db.run(DELTA) == rejected
    assert stored(db) == expected
    assert db.codes() == codes
    h = db.last()
    assert (h.records_updated, h.records_rejected, h.records_flagged) == (not rejected, rejected, 1)


@pytest.mark.parametrize(
    ("delta", "expected"), [("open", ("100.00", "corrected")), ("corrected", ("200.00", "corrected"))]
)
def test_retry_repairs_records_loaded_before_the_rule(db, k1, delta, expected):
    """The state left by the old rule: open loaded, corrected rejected."""
    db.write("invoices.csv", statuses(("RE-1", 100, "corrected"), ("RE-1", 90, "open")))
    db.run("invoices.csv")
    db.query("UPDATE invoices SET status = 'open', net_amount = 90")
    db.write(DELTA, statuses(("RE-1", 200, delta)))
    db.run(DELTA)
    assert db.run("invoices.csv") == 1
    assert stored(db) == expected


def test_retry_repairs_without_a_delta(db, k1):
    db.write("invoices.csv", statuses(("RE-1", 100, "corrected"), ("RE-1", 90, "open"), ("RE-2", 5, "open")))
    db.run("invoices.csv")
    db.query("UPDATE invoices SET status = 'open', net_amount = 90, source_row = 3 WHERE invoice_no = 'RE-1'")
    assert db.run("invoices.csv") == 1
    assert stored(db) == ("100.00", "corrected")
    assert counts(db.last()) == (3, 0, 1, 1, 1)
    assert db.run("invoices.csv") == 1
    assert counts(db.last()) == (3, 0, 0, 2, 1)


def test_replaced_record_is_logged_from_its_own_file(db, k1):
    db.write("invoices.csv", statuses(("RE-2", 1, "open"), ("RE-1", 100, "open")))
    db.write(DELTA, statuses(("RE-1", 200, "open")))
    db.run("invoices.csv")
    db.run(DELTA)
    (error,) = db.query("SELECT * FROM import_errors")
    assert (error["source_file"], error["source_row"], error["business_key"]) == ("invoices.csv", 3, "RE-1")
    assert error["raw_record"]["net_amount"] == "100.00"


def test_later_file_with_the_same_amount_updates_other_fields(db, k1):
    db.write("invoices.csv", statuses(("RE-1", 100, "open")))
    db.write(DELTA, statuses(("RE-1", 100, "paid")))
    db.run("invoices.csv")
    assert db.run(DELTA) == 0
    assert stored(db) == ("100.00", "paid")
    assert db.codes() == []


def test_open_version_with_the_same_amount_does_not_undo_a_correction(db, k1):
    db.write("invoices.csv", statuses(("RE-1", 100, "corrected")))
    db.write(DELTA, statuses(("RE-1", 100, "open")))
    db.run("invoices.csv")
    assert db.run(DELTA) == 0
    assert stored(db) == ("100.00", "corrected")
    assert db.codes() == ["WARNING_PRECEDENCE_KEPT"]


def test_duplicates_in_one_file_are_recorded(db, k1):
    text = statuses(("RE-1", 100, "open"), ("RE-1", 100, "open"), ("RE-2", 1, "open"), ("RE-2", 2, "open"),
                    ("RE-3", 1, "open"), ("RE-3", 2, "corrected"), ("RE-4", 1, "open"), ("RE-4", 2, "paid"))  # fmt: skip
    db.write("invoices.csv", text)
    assert db.run("invoices.csv") == 1
    assert counts(db.last()) == (8, 3, 0, 0, 5)
    assert db.codes() == ["Added Corrected Data", "Added Latest Record", "DUPLICATE", "Invalid Data", "Invalid Data"]
    assert db.run("invoices.csv") == 1
    assert counts(db.last()) == (8, 0, 0, 3, 5)


def test_credit_note_is_stored_positive(db, k1):
    db.write("invoices.csv", invoices(("RE-1", "K1", -100)).replace("Rechnung;t", "Gutschrift;t"))
    assert db.run("invoices.csv") == 0
    (row,) = db.query("SELECT * FROM invoices")
    assert (str(row["net_amount"]), str(row["gross_amount"]), row["direction"]) == ("100.00", "100.00", "payable")
    (row,) = db.query("SELECT * FROM vw_invoice_financials")
    assert str(row["gross_amount_eur_signed"]) == "-100.00"


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE invoices SET net_amount = -1",
        "UPDATE invoices SET vat_amount = -1",
        "UPDATE invoices SET gross_amount = -1",
        "UPDATE invoices SET direction = 'in'",
        "UPDATE invoices SET direction = NULL",
        "UPDATE bank_transactions SET amount = -1",
        "UPDATE bank_transactions SET transaction_type = 'in'",
        "UPDATE bank_transactions SET transaction_type = NULL",
    ],
)
def test_database_enforces_signs_and_types(db, statement):
    write_all(db)
    db.run()
    with pytest.raises(IntegrityError):
        db.query(statement)
