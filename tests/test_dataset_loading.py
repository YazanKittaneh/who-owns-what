"""A bad or missing download must never empty a table that already has data."""
import csv

import psycopg2
import pytest

import dbtool

from .factories.chi_geographies import ChiGeographies
from .factories.chi_parcels import ChiParcels
from .nycdb_context import TEST_DB

HEADER_ONLY = "geo_type,ward,ward_id\n"
NO_KNOWN_COLUMNS = "surprise\n1\n"
BLANK_ROW = 'geo_type,ward,ward_id\n"","",""\n'
ENDS_INSIDE_A_VALUE = 'geo_type,ward,ward_id\nward,"7'
ENDS_INSIDE_A_ROW = "geo_type,ward,ward_id\nward,7"
EXTRA_VALUE = "geo_type,ward,ward_id\nward,7,7,7\n"


class TestDatasetLoading:
    @pytest.fixture(autouse=True)
    def load_one_row(self, db, nycdb_ctx):
        self.db = db
        self.ctx = nycdb_ctx
        nycdb_ctx.write_csv("chi_geographies.csv", [ChiGeographies(ward="42")])
        nycdb_ctx.load_dataset("chi_geographies")

    @property
    def csv_path(self):
        return self.ctx.root_dir / "chi_geographies.csv"

    def query_one(self, sql):
        with self.db.cursor() as cur:
            cur.execute(sql)
            return cur.fetchone()[0]

    @pytest.mark.parametrize(
        "contents",
        [
            "",
            HEADER_ONLY,
            NO_KNOWN_COLUMNS,
            BLANK_ROW,
            ENDS_INSIDE_A_VALUE,
            ENDS_INSIDE_A_ROW,
            EXTRA_VALUE,
        ],
    )
    def test_an_unusable_file_keeps_the_rows_and_is_recorded_as_failed(self, contents):
        self.csv_path.write_text(contents)

        with pytest.raises((ValueError, csv.Error)):
            self.ctx.load_dataset("chi_geographies")

        assert self.query_one("SELECT ward FROM chi_geographies") == "42"
        assert self.last_status() == "failed"

    def test_a_missing_file_keeps_the_rows(self):
        self.csv_path.unlink()
        self.ctx.load_dataset("chi_geographies")
        assert self.query_one("SELECT ward FROM chi_geographies") == "42"
        assert self.last_status() == "skipped"

    def test_a_good_file_replaces_the_rows(self):
        self.ctx.write_csv("chi_geographies.csv", [ChiGeographies(ward="1")])
        self.ctx.load_dataset("chi_geographies")
        assert (
            self.query_one("SELECT string_agg(ward, ',') FROM chi_geographies") == "1"
        )
        assert self.last_status() == "success"

    def test_parcels_without_a_pin_are_not_usable_rows(self):
        self.ctx.write_csv("chi_parcels.csv", [ChiParcels(pin="1" * 14)])
        self.ctx.load_dataset("chi_parcels")
        self.ctx.write_csv("chi_parcels.csv", [ChiParcels(pin="", zip_code="60601")])
        with pytest.raises(ValueError):
            self.ctx.load_dataset("chi_parcels")
        assert self.query_one("SELECT pin FROM chi_parcels") == "1" * 14

    def test_a_much_smaller_file_needs_the_operators_say_so(self, monkeypatch):
        rows = [ChiGeographies(ward=str(i)) for i in range(1200)]
        self.ctx.write_csv("chi_geographies.csv", rows)
        self.ctx.load_dataset("chi_geographies")

        self.ctx.write_csv("chi_geographies.csv", rows[:300])
        with pytest.raises(ValueError, match="WOW_ALLOW_SHRINK"):
            self.ctx.load_dataset("chi_geographies")
        assert self.query_one("SELECT count(*) FROM chi_geographies") == 1200

        monkeypatch.setenv("WOW_ALLOW_SHRINK", "1")
        self.ctx.load_dataset("chi_geographies")
        assert self.query_one("SELECT count(*) FROM chi_geographies") == 300

    def test_readers_are_not_blocked_while_rows_are_copied(self, monkeypatch):
        seen = []
        create_table = self.ctx.builder.create_table

        def read_during_load(cursor, spec, name):
            create_table(cursor, spec, name)
            seen.append(
                self.query_one(
                    "SET lock_timeout = '1s'; SELECT ward FROM chi_geographies"
                )
            )

        monkeypatch.setattr(self.ctx.builder, "create_table", read_during_load)
        self.ctx.write_csv("chi_geographies.csv", [ChiGeographies(ward="9")])
        self.ctx.load_dataset("chi_geographies")
        assert seen == ["42"]
        assert self.query_one("SELECT ward FROM chi_geographies") == "9"

    def test_a_second_refresh_is_refused_while_one_is_running(self):
        other = dbtool.ChiDbBuilder(TEST_DB, is_testing=True)
        try:
            with other.only_refresh():
                with pytest.raises(RuntimeError, match="already running"):
                    self.ctx.load_dataset("chi_geographies")
        finally:
            other.conn.close()
        self.ctx.load_dataset("chi_geographies")  # the lock was released

    def test_a_missing_file_changes_nothing_while_another_refresh_runs(self):
        self.csv_path.unlink()
        audits = "SELECT count(*) FROM data_load_audit"
        before = self.query_one(audits)
        other = dbtool.ChiDbBuilder(TEST_DB, is_testing=True)
        try:
            with other.only_refresh():
                with pytest.raises(RuntimeError, match="already running"):
                    self.ctx.load_dataset("chi_geographies")
        finally:
            other.conn.close()
        assert self.query_one(audits) == before

    def test_a_failed_statement_keeps_its_error_and_releases_the_lock(self):
        builder = self.ctx.builder
        with pytest.raises(psycopg2.errors.UndefinedTable):
            with builder.only_refresh():
                # Leaves the connection in an aborted transaction.
                builder.conn.cursor().execute("SELECT * FROM no_such_table")
        builder.conn.rollback()

        other = dbtool.ChiDbBuilder(TEST_DB, is_testing=True)
        try:
            with other.only_refresh():
                pass
        finally:
            other.conn.close()

    def test_losing_the_connection_stops_the_writes_and_frees_the_lock(self):
        builder = dbtool.ChiDbBuilder(TEST_DB, is_testing=True)
        other = dbtool.ChiDbBuilder(TEST_DB, is_testing=True)
        try:
            with pytest.raises(ZeroDivisionError):  # the first error, not the cleanup's
                with builder.only_refresh():
                    pid = builder.conn.get_backend_pid()
                    with self.db.cursor() as cur:
                        cur.execute("SELECT pg_terminate_backend(%s, 5000)", [pid])
                    with pytest.raises(psycopg2.Error):
                        builder.do_tables_exist("chi_geographies")
                    1 / 0
            with other.only_refresh():
                pass
        finally:
            builder.conn.close()
            other.conn.close()

    def last_status(self):
        return self.query_one(
            "SELECT status FROM data_load_audit ORDER BY loaded_at DESC LIMIT 1"
        )
