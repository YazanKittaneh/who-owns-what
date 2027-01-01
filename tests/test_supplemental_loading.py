"""A bad supplemental file must never empty a table that already has data."""
import csv
import json
import re
from dataclasses import replace
from pathlib import Path

import psycopg2
import pytest

from dbtool import create_missing_tables
from load_audit import ensure_load_audit_table
from scripts import load_source_expansion, load_supplemental_data
from supplemental_csv import checked_copy

from .nycdb_context import TEST_DB, TEST_DB_URL

ROOT = Path(__file__).resolve().parents[1]
RECORDER = next(
    spec
    for spec in load_supplemental_data.SUPPLEMENTAL_DATASETS
    if spec.table == "chi_recorder_documents"
)
IHS = next(
    spec
    for spec in load_source_expansion.EXPANSION_DATASETS
    if spec.table == "ihs_indicators"
)


@pytest.fixture(
    params=[(load_supplemental_data, RECORDER), (load_source_expansion, IHS)]
)
def loader(request, db, tmp_path):
    module, spec = request.param
    conn = TEST_DB.connection()
    ensure_load_audit_table(conn)

    def load(number, extra="", header=None, source_rows=1, copies=1):
        names = [source for source, _, _ in spec.columns]
        header = ",".join(f'"{name}"' for name in (header(names) if header else names))
        row = ",".join(
            number if kind == "numeric" else "1" for _, _, kind in spec.columns
        )
        path = tmp_path / spec.csv_relpath
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(header + "\n" + (f"{row}{extra}\n" if number else "") * copies)
        create_missing_tables(conn, [spec])
        listed = replace(spec, source_rows=source_rows)
        module.load_dataset(conn, tmp_path, listed, "test")

    def count():
        with conn.cursor() as cursor:
            cursor.execute(f"SELECT count(*) FROM {spec.table}")
            return cursor.fetchone()[0]

    yield load, count
    conn.close()


def test_a_failed_reload_keeps_the_rows(loader):
    load, count = loader
    load("1")
    assert count() == 1
    with pytest.raises(psycopg2.Error):
        load("not a number")
    with pytest.raises(ValueError):
        load("")  # a header and nothing else
    with pytest.raises(ValueError):
        load("1", extra=",1")  # one value too many
    with pytest.raises(csv.Error):
        load('"oops')  # ends inside a quoted value
    with pytest.raises(ValueError):
        load("1", source_rows=2)  # ends early, at the end of a row
    with pytest.raises(ValueError):
        load("1", header=lambda names: ["other", *names[1:]])
    with pytest.raises(ValueError):
        load("1", header=lambda names: [names[1], *names[1:]])
    assert count() == 1
    load("2")
    assert count() == 1


def test_a_smaller_file_replaces_the_rows_only_when_asked(loader, monkeypatch):
    load, count = loader
    load("1", copies=3)
    with pytest.raises(ValueError):
        load("1", copies=2)
    assert count() == 3
    monkeypatch.setenv("WOW_ALLOW_SHRINK", "1")
    load("1", copies=2)
    assert count() == 2


def test_the_count_that_came_with_a_download_is_the_one_that_counts(tmp_path):
    spec = replace(IHS, source_rows=2)
    path = tmp_path / spec.csv_relpath
    path.parent.mkdir()
    header = ",".join(name for name, _, _ in spec.columns)
    path.write_text(header + "\n" + 3 * (",".join("1" for _ in spec.columns) + "\n"))

    def rows():
        with checked_copy(tmp_path, spec) as (_, count):
            return count

    assert rows() == 3
    path.with_suffix(".rows").write_text("3\n")
    assert rows() == 3
    path.with_suffix(".rows").write_text("4\n")
    with pytest.raises(ValueError):
        rows()
    path.with_suffix(".rows").write_text("1\n")  # a wrong answer
    spec = replace(spec, source_rows=4)
    with pytest.raises(ValueError):
        rows()


def test_a_file_asked_for_by_name_is_never_skipped(db, tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", TEST_DB_URL)
    command = ["load", "--data-dir", str(tmp_path)]
    monkeypatch.setattr("sys.argv", command)
    load_source_expansion.main()
    monkeypatch.setattr("sys.argv", [*command, "--dataset", "ihs_indicators"])
    with pytest.raises(FileNotFoundError):
        load_source_expansion.main()


def test_creating_a_missing_table_keeps_the_rows_of_the_others(db):
    conn = TEST_DB.connection()
    specs = [
        *load_supplemental_data.SUPPLEMENTAL_DATASETS,
        *load_source_expansion.EXPANSION_DATASETS,
    ]
    create_missing_tables(conn, specs)
    for missing in specs:
        with conn, conn.cursor() as cursor:
            for spec in specs:
                cursor.execute(f"TRUNCATE {spec.table}")
                cursor.execute(f"INSERT INTO {spec.table} DEFAULT VALUES")
            cursor.execute(f"DROP TABLE {missing.table} CASCADE")
        create_missing_tables(conn, [missing])
        with conn.cursor() as cursor:
            for spec in specs:
                cursor.execute(f"SELECT count(*) FROM {spec.table}")
                assert cursor.fetchone()[0] == (spec is not missing), spec.table
    conn.close()


def test_damaged_woodstock_notes_keep_the_rows(db, tmp_path):
    conn = TEST_DB.connection()
    ensure_load_audit_table(conn)
    path = tmp_path / "normalized" / "woodstock_metadata.json"
    path.parent.mkdir()
    row = dict.fromkeys(["filename", "year", "sheet_name", "sheet_range"], "x")
    good = row | {"row_count": "1", "column_count": "1"}

    def load(text):
        path.write_text(text)
        load_source_expansion.load_woodstock_metadata(conn, tmp_path, "test")

    load(json.dumps([good]))
    for bad in ('[{"filename"', "[]", json.dumps([good, {"filename": "x"}])):
        with pytest.raises((ValueError, KeyError)):
            load(bad)
        with conn, conn.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM woodstock_mortgage_metadata")
            assert cursor.fetchone()[0] == 1
    conn.close()


def test_every_listed_row_count_matches_the_notes_beside_the_files():
    notes = (ROOT / "data" / "supplemental-20260329" / "README.md").read_text()
    for spec in load_supplemental_data.SUPPLEMENTAL_DATASETS:
        about = notes.split(f"`{spec.csv_relpath}`", 1)[1]
        listed = re.search(r"rows at download time: `(\d+)`", about)
        assert listed and int(listed[1]) == spec.source_rows, spec.name
