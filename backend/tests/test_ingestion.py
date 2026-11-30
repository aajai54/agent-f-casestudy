"""Reading, normalizing and validating. All data here is made up."""

import datetime as dt
import json
from decimal import Decimal

import pytest

from cli import BANK_TRANSACTIONS_MAPPING, CHART_OF_ACCOUNTS_MAPPING
from ingestion import (
    bank_transactions,
    chart_of_accounts,
    forex_rates,
    invoices,
    normalize,
)
from ingestion.base import ImportFileError, Issue, SourceRecord
from ingestion.persistence import to_json
from ingestion.readers import detect_encoding, read_csv, read_transactions_json
from ingestion.validation import build_plan, validate


def accounts_csv(content, encoding="utf-8-sig"):
    return read_csv(content.encode("utf-8"), CHART_OF_ACCOUNTS_MAPPING, encoding)


@pytest.mark.parametrize("d", ["\t", ";", ","])
@pytest.mark.parametrize("bom", ["", "﻿"])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_csv_is_read_with_any_delimiter(d, bom, newline):
    rows = [f"account{d}name{d}type", f'1000{d}"a{d}b"{d}asset', "", f"2000{d}x{d}asset"]
    records = accounts_csv(bom + newline.join(rows))
    assert [record.row for record in records] == [2, 4]
    assert records[0].values == {"account_code": "1000", "name": f"a{d}b", "account_type": "asset"}


@pytest.mark.parametrize(
    ("content", "code"),
    [
        ("", "EMPTY_FILE"),
        ("account,name\n", "HEADER_MISMATCH"),
        ("account,name,type,extra\n", "HEADER_MISMATCH"),
        ("account,name,type,type\n", "HEADER_MISMATCH"),
        ('account,name,type\n1,"open,asset\n', "INVALID_CSV"),
    ],
)
def test_unusable_csv_fails(content, code):
    with pytest.raises(ImportFileError) as error:
        accounts_csv(content)
    assert error.value.code == code


def test_wrong_encoding_is_not_guessed():
    content = "account,name,type\n1,Müller,asset\n".encode("cp1252")
    with pytest.raises(ImportFileError) as error:
        read_csv(content, CHART_OF_ACCOUNTS_MAPPING, "utf-8-sig")
    assert error.value.code == "INVALID_ENCODING"
    records = read_csv(content, CHART_OF_ACCOUNTS_MAPPING, "cp1252")
    assert records[0].values["name"] == "Müller"


@pytest.mark.parametrize(
    ("source", "detected", "name"),
    [
        ("utf-8", "utf-8-sig", "äöüÄÖÜß€"),
        ("utf-8-sig", "utf-8-sig", "äöüÄÖÜß€"),
        ("cp1252", "cp1252", "äöüÄÖÜß€"),
        ("cp1252", "cp1252", "„Spaß“ – Größe"),
        # Printable latin-1 text has the same bytes in cp1252, so both agree.
        ("latin-1", "cp1252", "äöüÄÖÜß"),
        # 0x81 is undefined in cp1252.
        ("latin-1", "latin-1", "ä\x81"),
        ("ascii", "utf-8-sig", "plain"),
    ],
)
def test_encoding_is_detected_and_characters_survive(source, detected, name):
    content = f"account,name,type\n1,{name},asset\n".encode(source)
    assert detect_encoding(content) == detected
    (record,) = read_csv(content, CHART_OF_ACCOUNTS_MAPPING, detected)
    assert record.values["name"] == name


@pytest.mark.parametrize("source", ["utf-8", "utf-8-sig", "cp1252"])
def test_json_characters_survive(source):
    content = (
        '{"account_iban":"X","currency":"EUR","transactions":[{"counterparty_name":"äöüß€"}]}'
    ).encode(source)
    (record,) = read_transactions_json(
        content, BANK_TRANSACTIONS_MAPPING, detect_encoding(content)
    )
    assert record.values["counterparty_name"] == "äöüß€"


@pytest.mark.parametrize("char", "äöüÄÖÜß€")
@pytest.mark.parametrize("other", ["cp1252", "latin-1"])
def test_mixed_encodings_are_refused(char, other):
    with pytest.raises(ImportFileError) as error:
        detect_encoding(char.encode("utf-8") + b"\n" + "ä".encode(other))
    assert error.value.code == "MIXED_ENCODING"


def test_malformed_row_does_not_stop_the_file():
    records = accounts_csv("account,name,type\n1,x\n2,y,asset\n")
    assert records[0].error and records[1].error is None


def bank_json(transactions, **top):
    document = {"account_iban": "X", "currency": "EUR", "transactions": transactions} | top
    return read_transactions_json(json.dumps(document).encode(), BANK_TRANSACTIONS_MAPPING, "utf-8-sig")


def test_json_amounts_are_exact_and_statement_data_is_kept():
    content = b'{"account_iban":"X","currency":"EUR","transactions":[{"id":7,"amount":-0.10}]}'
    (record,) = read_transactions_json(content, BANK_TRANSACTIONS_MAPPING, "utf-8-sig")
    assert record.values["amount"] == Decimal("-0.10")
    assert record.raw["account_iban"] == "X"
    assert to_json(record.raw)["transaction"]["amount"] == "-0.10"


def test_bad_transactions_are_rejected_individually():
    records = bank_json(["text", {"id": "1", "surprise": 1}, {"id": "2"}])
    assert [bool(record.error) for record in records] == [True, True, False]


@pytest.mark.parametrize("content", [b"{", b"[]", b'{"transactions":[]}', b"NaN"])
def test_unusable_json_fails(content):
    with pytest.raises(ImportFileError):
        read_transactions_json(content, BANK_TRANSACTIONS_MAPPING, "utf-8-sig")


@pytest.mark.parametrize(
    ("value", "expected"),
    [("1.234,56", "1234.56"), ("-0,5", "-0.5"), ("1234,56", "1234.56"), ("1.234", "1234"), (" 19 ", "19")],
)
def test_german_numbers(value, expected):
    assert normalize.german_decimal(value) == Decimal(expected)


@pytest.mark.parametrize("value", ["1234.56", "1,234.56", "12.34", "1.23,4", "abc", "1,", "+1", "19%", "١"])
def test_ambiguous_german_numbers_are_rejected(value):
    with pytest.raises(ValueError):
        normalize.german_decimal(value)


@pytest.mark.parametrize("value", ["1,08", "1e5", "NaN", "", " "])
def test_plain_numbers(value):
    if not value.strip():
        assert normalize.plain_decimal(value) is None
    else:
        with pytest.raises(ValueError):
            normalize.plain_decimal(value)


@pytest.mark.parametrize("value", ["2026-01-31", "31.01.2026"])
def test_dates(value):
    assert normalize.date(value) == dt.date(2026, 1, 31)


@pytest.mark.parametrize("value", ["01/31/2026", "2026-02-30", "31.1.26", "20260131", True, 1.5])
def test_unknown_dates_are_rejected(value):
    with pytest.raises(ValueError):
        normalize.date(value)


def account(row, code="1000", name="a", kind="asset"):
    values = {"account_code": code, "name": name, "account_type": kind}
    return SourceRecord(row, values, values)


def test_last_row_wins_and_earlier_rows_are_recorded():
    rows = [account(2), account(3, name="b"), account(4), account(5, code="2000")]
    plan = build_plan(chart_of_accounts.SPEC, rows)
    assert [c.source.row for c in plan.to_load] == [4, 5]
    assert [c.source.row for c in plan.repeats] == [2]
    ((candidate, issue),) = plan.rejected
    assert (candidate.source.row, issue.code) == (3, "SUPERSEDED_IN_FILE")


def test_invalid_last_row_does_not_resurrect_an_earlier_one():
    plan = build_plan(chart_of_accounts.SPEC, [account(2), account(3, kind="nonsense")])
    assert [c.source.row for c in plan.to_load] == [3]
    assert isinstance(validate(chart_of_accounts.SPEC, plan.to_load[0]), Issue)


def test_rows_that_fail_to_parse_are_not_treated_as_repeats():
    def rate(row, value):
        values = {"rate_date": "2026-01-01", "currency": "USD", "rate": value}
        return SourceRecord(row, values, values)

    plan = build_plan(forex_rates.SPEC, [rate(2, "x"), rate(3, "y")])
    assert not plan.repeats and len(plan.rejected) == 1


@pytest.mark.parametrize("code", ["", "  ", None])
def test_missing_key_is_rejected(code):
    plan = build_plan(chart_of_accounts.SPEC, [account(2, code=code)])
    assert not plan.to_load
    assert plan.rejected[0][1].code == "VALIDATION_ERROR"


def test_every_row_has_exactly_one_outcome():
    rows = [account(n, code=str(n % 7), name=str(n % 3)) for n in range(2, 100)]
    plan = build_plan(chart_of_accounts.SPEC, rows)
    outcomes = [*plan.to_load, *plan.repeats, *(c for c, _ in plan.rejected)]
    assert sorted(c.source.row for c in outcomes) == list(range(2, 100))
    assert len({c.key for c in plan.to_load}) == len(plan.to_load)


def invoice(**changes):
    values = {
        "invoice_no": "RE-1", "partner_no": "K1", "invoice_date": "31.01.2026", "due_date": "",
        "currency": "EUR", "net_amount": "1.000,00", "vat_rate_pct": "19", "vat_amount": "190,00",
        "gross_amount": "1.190,00", "document_type": "Rechnung", "description": "", "status": "s",
    } | changes  # fmt: skip
    plan = build_plan(invoices.SPEC, [SourceRecord(2, values, values)])
    return validate(invoices.SPEC, plan.to_load[0])


@pytest.mark.parametrize(
    ("changes", "codes"),
    [
        ({}, []),
        ({"gross_amount": "1.190,01"}, []),
        ({"gross_amount": "1.190,02"}, ["WARNING_TOTAL_MISMATCH"]),
        ({"document_type": "Gutschrift", "net_amount": "-1.000,00", "vat_amount": "-190,00", "gross_amount": "-1.190,00"}, []),
        ({"partner_no": ""}, ["WARNING_NO_PARTNER"]),
    ],
)
def test_invoice_warnings(changes, codes):
    assert [issue.code for issue in invoices.warnings(invoice(**changes))] == codes


def test_all_problems_are_reported_without_values():
    issue = invoice(currency="SECRET", net_amount="SECRET", invoice_date="SECRET")
    assert all(name in issue.message for name in ("currency", "net_amount", "invoice_date"))
    assert "SECRET" not in issue.message


def test_nul_characters_are_removed_from_raw_records():
    assert "\x00" not in json.dumps(to_json({"a\x00": ["b\x00"]}), ensure_ascii=False)


def row(number, net="100,00", status="open", date="2026-01-31", **changes):
    values = {
        "invoice_no": "RE-1", "partner_no": "K1", "invoice_date": date, "due_date": "", "currency": "EUR",
        "net_amount": net, "vat_rate_pct": "0", "vat_amount": "0", "gross_amount": net,
        "document_type": "Rechnung", "description": "", "status": status,
    } | changes  # fmt: skip
    return SourceRecord(number, values, values)


def outcome(*rows):
    plan = build_plan(invoices.SPEC, rows)
    assert not plan.repeats
    losers = {c.source.row: i.code for c, i in plan.rejected}
    assert len(plan.to_load) + len(plan.rejected) == len(rows)
    return [c.source.row for c in plan.to_load], losers


D, C, L, I = "DUPLICATE", "Added Corrected Data", "Added Latest Record", "Invalid Data"


@pytest.mark.parametrize(
    ("rows", "loaded", "losers"),
    [
        # same amount, same date
        ([row(2), row(3)], [2], {3: D}),
        ([row(2, date="31.01.2026"), row(3, date="2026-01-31")], [2], {3: D}),
        ([row(2, "1.000,00"), row(3, "1000,00")], [2], {3: D}),
        ([row(2), row(3), row(4)], [2], {3: D, 4: D}),
        ([row(2), row(3, status="corrected")], [3], {2: D}),
        ([row(2), row(3, status="paid")], [2], {3: D}),
        # different amount, one corrected
        ([row(2, "1,00"), row(3, "2,00", "corrected")], [3], {2: C}),
        ([row(2, "2,00", "corrected"), row(3, "1,00")], [2], {3: C}),
        ([row(2, "2,00", "corrected", "2026-01-01"), row(3, "1,00", date="2026-02-02")], [2], {3: C}),
        ([row(2, "1,00"), row(3, "2,00", "corrected"), row(4, "3,00")], [3], {2: C, 4: C}),
        ([row(2, "1,00"), row(3, "1,00", "paid", "2026-02-02"), row(4, "2,00", "corrected")], [4], {2: C, 3: C}),
        # different amount, same status
        ([row(2, "1,00"), row(3, "2,00")], [3], {2: L}),
        ([row(2, "1,00", "corrected"), row(3, "2,00", "corrected")], [3], {2: L}),
        ([row(2, "1,00"), row(3, "2,00"), row(4, "3,00")], [4], {2: L, 3: L}),
        ([row(2, "1,00", "corrected"), row(3, "2,00", "corrected"), row(4, "9,00")], [3], {2: L, 4: C}),
        ([row(2), row(3, currency="USD")], [3], {2: L}),
        # everything else
        ([row(2), row(3, date="2026-02-01")], [], {2: I, 3: I}),
        ([row(2, "1,00"), row(3, "2,00", "paid")], [], {2: I, 3: I}),
    ],
)
def test_duplicate_invoice_rules(rows, loaded, losers):
    assert outcome(*rows) == (loaded, losers)


def test_invalid_duplicate_never_competes():
    bad = row(3, "x")
    assert outcome(row(2), bad) == ([2], {3: "VALIDATION_ERROR"})
    assert outcome(bad, row(4, "x")) == ([], {3: "VALIDATION_ERROR", 4: "VALIDATION_ERROR"})


def test_conflict_names_the_rows_and_the_reason_but_no_values():
    plan = build_plan(invoices.SPEC, [row(2), row(7, date="2026-02-01")])
    for _, issue in plan.rejected:
        assert "2, 7" in issue.message
        assert "different invoice dates" in issue.message
        assert "100" not in issue.message


@pytest.mark.parametrize(
    ("number", "kind", "direction"),
    [
        ("RE-1", "Rechnung", "receivable"),
        ("RE-1", "Gutschrift", "payable"),
        ("ER-1", "Rechnung", "payable"),
        ("ER-1", "Gutschrift", "payable"),
    ],
)
def test_direction(number, kind, direction):
    assert invoice(invoice_no=number, document_type=kind).direction == direction


@pytest.mark.parametrize("sign", ["", "-"])
def test_credit_note_amounts_become_positive(sign):
    record = invoice(document_type="Gutschrift", net_amount=f"{sign}1.000,00", vat_amount=f"{sign}190,00", gross_amount=f"{sign}1.190,00")
    assert (record.net_amount, record.vat_amount, record.gross_amount) == (Decimal(1000), Decimal(190), Decimal(1190))


@pytest.mark.parametrize(
    "changes",
    [
        {"net_amount": "-1.000,00", "vat_amount": "-190,00", "gross_amount": "-1.190,00"},
        {"net_amount": "-1.000,00"},
        {"document_type": "Gutschrift", "vat_amount": "-190,00"},
    ],
)
def test_signs_without_a_clear_meaning_are_rejected(changes):
    assert isinstance(invoice(**changes), Issue)


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Zahlung RE-2026-00478 danke", ["RE-2026-00478"]),
        ("RE-1 und ER-L00125-01369, RE-1", ["RE-1", "ER-L00125-01369"]),
        ("ER-2 vor RE-1", ["ER-2", "RE-1"]),
        ("(RE-1) Nr.RE-2. INV/RE-3/2026 RE-4-", ["RE-1", "RE-2", "RE-3", "RE-4"]),
        ("re-1 RE 1 RE1 XRE-1 RE-1x RE-1-2x RE-1_ RE-1ü RE-", []),
        ("", []),
        (None, []),
    ],
)
def test_references_are_extracted(text, found):
    assert bank_transactions.extract_references(text) == found


def transaction(amount, reference="Zahlung RE-2026-00478 danke"):
    values = {
        "external_tx_id": "t", "booking_date": "2026-01-01", "value_date": None, "amount": amount,
        "currency": "EUR", "counterparty_name": None, "counterparty_iban": None, "remittance_info": reference,
    }  # fmt: skip
    plan = build_plan(bank_transactions.SPEC, [SourceRecord(1, values, values)])
    return validate(bank_transactions.SPEC, plan.to_load[0])


@pytest.mark.parametrize(("amount", "kind"), [("5.50", "credit"), ("-5.50", "debit")])
def test_transaction_type_comes_from_the_sign(amount, kind):
    record = transaction(Decimal(amount))
    assert (record.amount, record.transaction_type) == (Decimal("5.50"), kind)
    assert record.document_references == ["RE-2026-00478"]
    assert record.remittance_info == "Zahlung RE-2026-00478 danke"


@pytest.mark.parametrize("amount", [Decimal(0), Decimal("-0.00"), None, "x"])
def test_transaction_without_a_usable_amount_is_rejected(amount):
    assert isinstance(transaction(amount), Issue)
