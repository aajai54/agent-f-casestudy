import pytest

import cli
from ingestion.base import Counts
from ingestion.runner import DEFAULT_IMPORT_ORDER, SPECS, FileResult


@pytest.fixture
def export_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("EXPORT_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def imported(monkeypatch):
    """Replace the importer; record which files it was asked to import."""
    calls = []
    statuses = {}

    def fake(engine, schema, paths, mappings, workers, encoding):
        for path in paths:
            calls.append(path.name)
            yield FileResult(path.name, statuses.get(path.name, "COMPLETED"), 1, Counts(inserted=1))

    monkeypatch.setattr(cli, "run_imports", fake)
    fake.calls, fake.statuses = calls, statuses
    return fake


def test_every_mapping_matches_its_schema_and_normalizers():
    assert {spec.table for spec in SPECS.values()} == set(cli.MAPPINGS)
    for spec in SPECS.values():
        columns = set(cli.MAPPINGS[spec.table].values())
        assert columns == set(spec.normalizers)
        assert columns <= set(spec.model.model_fields)


@pytest.mark.parametrize("argv", [["export"], ["export", "--all"]])
def test_default_is_dependency_order(export_dir, imported, argv):
    for name in DEFAULT_IMPORT_ORDER:
        (export_dir / name).touch()
    (export_dir / "invoices_delta_2026-10-31.csv").touch()
    assert cli.main(argv) == 0
    assert imported.calls == list(DEFAULT_IMPORT_ORDER)


@pytest.mark.parametrize("name", ["invoices.csv", "invoices_delta_2026-10-31.csv"])
def test_only_the_named_file_is_imported(export_dir, imported, name):
    (export_dir / name).touch()
    assert cli.main(["export", "--file", name]) == 0
    assert imported.calls == [name]


@pytest.mark.parametrize(
    "name", ["other.csv", "../partners.csv", "/etc/passwd", "", "invoices_delta_x.csv"]
)
def test_unsupported_name_never_falls_back(export_dir, imported, capsys, name):
    for known in DEFAULT_IMPORT_ORDER:
        (export_dir / known).touch()
    assert cli.main(["export", "--file", name]) == 2
    assert imported.calls == []
    assert "Unsupported file" in capsys.readouterr().err


def test_nothing_is_imported_if_a_file_is_missing(export_dir, imported, capsys):
    (export_dir / "partners.csv").touch()
    assert cli.main(["export"]) == 2
    assert imported.calls == []
    assert "fx_rates.csv" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("status", "code"),
    [("COMPLETED", 0), ("DUPLICATE", 0), ("COMPLETED_WITH_ERRORS", 1), ("FAILED", 2)],
)
def test_exit_code_reflects_status(export_dir, imported, status, code):
    (export_dir / "partners.csv").touch()
    imported.statuses["partners.csv"] = status
    assert cli.main(["export", "--file", "partners.csv"]) == code


@pytest.mark.parametrize(
    "argv",
    [[], ["export", "--all", "--file", "x"], ["export", "--workers", "0"], ["export", "--workers", "99"]],
)
def test_invalid_arguments_are_refused(argv):
    with pytest.raises(SystemExit):
        cli.main(argv)
