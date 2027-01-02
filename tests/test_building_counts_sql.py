"""Violation, 311 and permit counts for buildings with several parcels.

All addresses, PINs and owners here are invented.
"""
from pathlib import Path

import pytest

from .factories.chi_311 import Chi311
from .factories.chi_geographies import ChiGeographies
from .factories.chi_owners import ChiOwners
from .factories.chi_parcels import ChiParcels
from .factories.chi_permits import ChiPermits
from .factories.chi_violations import ChiViolations

ROOT = Path(__file__).resolve().parents[1]
CONDO_PIN10 = "1000000001"
CONDO_PINS = [f"{CONDO_PIN10}{unit:04d}" for unit in range(1, 21)]
HOUSE_PIN10 = "1000000002"
HOUSE_PIN = f"{HOUSE_PIN10}0000"
PULASKI_PIN = "10000000030000"
ODD_DATE_PIN = "99999999990000"


def parcel(pin):
    return ChiParcels(pin=pin, pin10=pin[:10], year="2024", lon="-87.63", lat="41.88")


def owner(pin, address):
    return ChiOwners(
        pin=pin,
        pin10=pin[:10],
        year="2024",
        prop_address_full=address,
        mail_address_name="SYNTHETIC HOLDINGS LLC",
        mail_address_full="1 EXAMPLE PLZ",
        row_id=f"OWN-{pin}",
    )


def violation(id, number, street, status="OPEN", date="2024-03-05", modified=""):
    return ChiViolations(
        id=id,
        violation_date=date,
        violation_last_modified_date=modified,
        violation_status=status,
        street_number=number,
        street_direction="N",
        street_name=street,
        street_type="ST",
    )


class TestBuildingCounts:
    @pytest.fixture(autouse=True, scope="class")
    def build(self, db, nycdb_ctx):
        pins = CONDO_PINS + [HOUSE_PIN, PULASKI_PIN, ODD_DATE_PIN]
        nycdb_ctx.write_csv("chi_parcels.csv", [parcel(pin) for pin in pins])
        nycdb_ctx.write_csv(
            "chi_owners.csv",
            [
                owner(pin, f"100 N SAMPLE ST UNIT {i}")
                for i, pin in enumerate(CONDO_PINS, 1)
            ]
            + [
                owner(HOUSE_PIN, "200  N SAMPLE ST"),
                owner(PULASKI_PIN, "300 N PULASKI ST"),
            ],
        )
        nycdb_ctx.write_csv("chi_geographies.csv", [ChiGeographies(geo_type="ward")])
        nycdb_ctx.write_csv(
            "chi_permits.csv",
            [
                # Covers both buildings, and names the condo twice.
                ChiPermits(
                    id="P1",
                    issue_date="2024-03-01",
                    pin_list=f"{CONDO_PIN10} | {HOUSE_PIN10} | 10-00-000-001-0007",
                ),
                # The same permit downloaded twice.
                ChiPermits(id="P1", issue_date="2024-03-01", pin_list=CONDO_PIN10),
                # A day that does not exist must not abort the build.
                ChiPermits(id="P2", issue_date="2024-02-30", pin_list=PULASKI_PIN[:10]),
                ChiPermits(id="P3", issue_date="0000-01-01", pin_list=""),
                # Not a date: must not be read as December.
                ChiPermits(id="P4", issue_date="2024-123", pin_list="9999999999"),
            ],
        )
        nycdb_ctx.write_csv(
            "chi_violations.csv",
            [
                violation("V1", "100", "SAMPLE"),
                violation("V2", "200", "SAMPLE", modified="2024-03-06"),
                # A later copy of V2: counted once, with its newest status.
                violation("V2", "200", "SAMPLE", "COMPLIED", modified="2024-05-01"),
                # The newest copy lost its date: totals and history must agree on it.
                violation("V5", "300", "PULASKI", modified="2024-03-06"),
                violation("V5", "300", "PULASKI", "COMPLIED", "", "2024-05-01"),
                violation("V3", "300", "PULASKI"),
                # Another street at the same number, which must match nothing.
                violation("V4", "300", "PAULINA"),
            ],
        )
        nycdb_ctx.write_csv(
            "chi_311.csv",
            [
                Chi311(
                    sr_number="SR1",
                    created_date="2024-03-09",
                    street_number="100",
                    street_direction="N",
                    street_name="SAMPLE",
                    street_type="ST",
                )
            ]
            * 2,
        )
        nycdb_ctx.build_everything()

    @pytest.fixture(autouse=True)
    def connect(self, db):
        self.db = db

    def query(self, sql, *params):
        with self.db.cursor() as cur:
            cur.execute(sql, params)
            return [dict(row) for row in cur.fetchall()]

    def test_each_unit_shows_its_buildings_counts(self):
        rows = self.query(
            "SELECT * FROM wow_indicators WHERE pin LIKE %s", CONDO_PIN10 + "%"
        )
        assert len(rows) == 20
        for row in rows:
            assert row["violations_total"] == row["violations_open"] == 1
            assert row["requests_311_total"] == 1
            assert row["permits_total"] == 1

    def test_repeated_source_rows_count_once_with_the_latest_status(self):
        [row] = self.query("SELECT * FROM wow_indicators WHERE pin = %s", HOUSE_PIN)
        assert row["violations_total"] == 1
        assert row["violations_open"] == 0
        assert row["permits_total"] == 1

    def test_streets_that_begin_like_a_unit_marker_are_not_merged(self):
        [row] = self.query("SELECT * FROM wow_indicators WHERE pin = %s", PULASKI_PIN)
        assert row["violations_total"] == 2
        assert row["violations_open"] == 1

    def test_portfolio_totals_count_each_building_once(self):
        [row] = self.query("SELECT * FROM get_agg_info_from_pin(%s)", HOUSE_PIN)
        assert row["parcels"] == 22
        assert row["violations_total"] == 4
        assert row["violations_open"] == 2
        assert row["requests_311_total"] == 1
        # P1 covers two buildings and counts once for each; P2 adds one more.
        assert row["permits_total"] == 3

    @pytest.mark.parametrize(
        "sql_file",
        [
            "address_indicatorhistory_chi.sql",
            "address_indicatorhistory_chi_with_ihs.sql",
        ],
    )
    def test_portfolio_timeline_counts_each_building_once(self, sql_file):
        sql = (ROOT / "wow" / "sql" / sql_file).read_text()
        with self.db.connect() as conn:
            with conn.cursor() as cur:
                cur.execute((ROOT / "sql" / "create_ihs_tables.sql").read_text())
                cur.execute(sql, {"pin": HOUSE_PIN})
                names = [column.name for column in cur.description]
                months = [dict(zip(names, row)) for row in cur.fetchall()]
            conn.rollback()

        march = next(m for m in months if m["month"] == "2024-03")
        assert march["permits_total"] == 2
        assert march["violations_total"] == 3
        assert march["violations_open"] == 2
        assert march["service_requests_total"] == 1

    def test_timeline_uses_the_building_recorded_for_each_parcel(self):
        sql = (ROOT / "wow" / "sql" / "address_indicatorhistory_chi.sql").read_text()
        with self.db.connect() as conn:
            with conn.cursor() as cur:
                # Not guessed from the PIN: this parcel no longer names its building.
                cur.execute(
                    "UPDATE wow_parcels SET pin10 = '' WHERE pin = %s", [HOUSE_PIN]
                )
                cur.execute(sql, {"pin": HOUSE_PIN})
                march = next(row for row in cur.fetchall() if row[0] == "2024-03")
            conn.rollback()
        assert march[1] == 1  # only the condo's permit is left

    def test_history_agrees_with_the_totals(self):
        rows = self.query(
            """
            SELECT i.pin
            FROM wow_indicators AS i
            JOIN wow_parcels AS p USING (pin)
            LEFT JOIN (
                SELECT building, sum(permits_total) AS permits
                FROM wow_building_history
                GROUP BY building
            ) AS permit ON permit.building = 'permit:' || p.pin10
            LEFT JOIN (
                SELECT
                    building,
                    sum(violations_total) AS violations,
                    sum(violations_open) AS violations_open,
                    sum(service_requests_total) AS requests
                FROM wow_building_history
                GROUP BY building
            ) AS address ON address.building = 'address:' || p.building_key
            WHERE i.pin <> %s AND (
                i.permits_total <> coalesce(permit.permits, 0)
                OR i.violations_open <> coalesce(address.violations_open, 0)
                OR i.requests_311_total <> coalesce(address.requests, 0)
                -- V5's newest copy has no date, so only the total includes it.
                OR i.violations_total
                    <> coalesce(address.violations, 0) + (i.pin = %s)::int
            )
            """,
            ODD_DATE_PIN,
            PULASKI_PIN,
        )
        assert rows == []

    def test_history_keeps_one_row_per_building_and_month(self):
        rows = self.query(
            "SELECT * FROM wow_building_history WHERE building = 'address:100 N SAMPLE ST'"
        )
        assert len(rows) == 1  # not one for each of the 20 units

    def test_a_malformed_date_is_left_out_of_the_history(self):
        rows = self.query(
            "SELECT * FROM wow_building_history WHERE building = %s",
            f"permit:{ODD_DATE_PIN[:10]}",
        )
        assert rows == []
        [row] = self.query("SELECT * FROM wow_indicators WHERE pin = %s", ODD_DATE_PIN)
        assert row["permits_total"] == 1

    def test_address_api_exposes_the_building_key(self):
        rows = self.query("SELECT * FROM get_assoc_addrs_from_pin(%s)", CONDO_PINS[0])
        keys = {row["building_key"] for row in rows}
        assert keys == {"100 N SAMPLE ST", "200 N SAMPLE ST", "300 N PULASKI ST"}

    @pytest.mark.parametrize(
        "address,expected",
        [
            ("100 N Sample St Apt 3B", "100 N SAMPLE ST"),
            ("100 N SAMPLE ST APT3B", "100 N SAMPLE ST"),
            ("100 N SAMPLE ST APT. 3", "100 N SAMPLE ST"),
            ("100 N SAMPLE ST #3", "100 N SAMPLE ST"),
            ("100 N SAMPLE ST STE 200", "100 N SAMPLE ST"),
            ("100 N SAMPLE ST FL 2", "100 N SAMPLE ST"),
            ("100 N SAMPLE ST P-12", "100 N SAMPLE ST"),
            ("100 N SAMPLE ST, UNIT 2", "100 N SAMPLE ST"),
            ("100 N SAMPLE ST 1205", "100 N SAMPLE ST"),
            ("100 N SAMPLE ST#2", "100 N SAMPLE ST"),
            ("100 N SAMPLE STREET PH1", "100 N SAMPLE ST"),
            ("5000 S PHILLIPS AVE", "5000 S PHILLIPS AVE"),
            ("100 N SAMPLE ST B2", "100 N SAMPLE ST"),
            ("100 E SOUTH WATER STREET", "100 E SOUTH WATER ST"),
            ("100 N SAMPLE AVENUE 3N", "100 N SAMPLE AVE"),
            ("9700 S AVENUE L", "9700 S AVENUE L"),
            ("3500 N ST LOUIS AVE", "3500 N ST LOUIS AVE"),
            ("100 E 55TH ST", "100 E 55TH ST"),
            ("  100   N SAMPLE  ST ", "100 N SAMPLE ST"),
            ("4000 W FLOURNOY ST", "4000 W FLOURNOY ST"),
            ("5000 S STEWART AVE", "5000 S STEWART AVE"),
            ("1500 N PAULINA ST UNIT 2", "1500 N PAULINA ST"),
            ("", None),
            (None, None),
        ],
    )
    def test_building_key(self, address, expected):
        [row] = self.query("SELECT wow_building_key(%s) AS key", address)
        assert row["key"] == expected
