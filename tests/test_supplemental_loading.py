"""A bad supplemental file must never empty a table that already has data."""
import csv

import psycopg2
import pytest

from dbtool import create_missing_tables
from load_audit import ensure_load_audit_table
from scripts import load_source_expansion, load_supplemental_data

from .nycdb_context import TEST_DB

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

    def load(number, extra=""):
        header = ",".join(f'"{source}"' for source, _, _ in spec.columns)
        row = ",".join(
            number if kind == "numeric" else "1" for _, _, kind in spec.columns
        )
        path = tmp_path / spec.csv_relpath
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(header + "\n" + (f"{row}{extra}\n" if number else ""))
        create_missing_tables(conn, [spec])
        module.load_dataset(conn, tmp_path, spec, "test")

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
        load("1", extra='"oops')  # ends inside a quoted value
    assert count() == 1
    load("2")
    assert count() == 1
