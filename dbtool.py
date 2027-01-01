import os
import sys
import argparse
import csv
import time
import yaml
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Iterable, Iterator, Any, Dict, List, Tuple, Literal
from urllib.parse import urlparse

from csv_limits import set_max_csv_field_size_limit
from load_audit import build_run_id, ensure_load_audit_table, record_load_audit
from portfoliograph.table import export_portfolios_table_json, populate_portfolios_table

ROOT_DIR = Path(__file__).parent.resolve()


def load_repo_env() -> bool:
    try:
        from dotenv import load_dotenv

        load_dotenv()
        dotenv_loaded = True
    except ModuleNotFoundError:
        dotenv_loaded = False

    env_path = ROOT_DIR / ".env"
    if env_path.exists():
        with env_path.open() as handle:
            for line in handle:
                raw = line.strip()
                if not raw or raw.startswith("#") or "=" not in raw:
                    continue
                key, value = raw.split("=", 1)
                os.environ.setdefault(key, value)

    return dotenv_loaded


dotenv_loaded = load_repo_env()

SQL_DIR = ROOT_DIR / "sql"
WOW_YML = yaml.full_load((ROOT_DIR / "who-owns-what.yml").read_text())
TESTS_DIR = ROOT_DIR / "tests"

set_max_csv_field_size_limit()

# Just an alias for our database connection.
DbConnection = Any


class DbContext(tuple):
    def __new__(cls, host: str, database: str, user: str, password: str, port: int):
        values = (host, database, user, password, port)
        return super().__new__(cls, values)  # type: ignore[arg-type]

    @property
    def host(self) -> str:
        return self[0]

    @property
    def database(self) -> str:
        return self[1]

    @property
    def user(self) -> str:
        return self[2]

    @property
    def password(self) -> str:
        return self[3]

    @property
    def port(self) -> int:
        return self[4]

    @staticmethod
    def from_url(url: str) -> "DbContext":
        parsed = urlparse(url)
        if parsed.scheme != "postgres":
            raise ValueError("Database URL schema must be postgres")
        if parsed.username is None:
            raise ValueError("Database URL must have a username")
        if parsed.password is None:
            raise ValueError("Database URL must have a password")
        if parsed.hostname is None:
            raise ValueError("Database URL must have a hostname")
        database = parsed.path[1:]
        if not database:
            raise ValueError("Database URL must have a database name")
        port = parsed.port or 5432
        return DbContext(
            host=parsed.hostname,
            database=database,
            user=parsed.username,
            password=parsed.password,
            port=port,
        )

    def psycopg2_connect_kwargs(self) -> Dict[str, Any]:
        return dict(
            user=self.user,
            password=self.password,
            host=self.host,
            database=self.database,
            port=self.port,
        )

    def connection(self) -> DbConnection:
        import psycopg2

        tries_left = 5
        secs_between_tries = 2

        def connect():
            return psycopg2.connect(**self.psycopg2_connect_kwargs())

        while tries_left > 1:
            try:
                return connect()
            except psycopg2.OperationalError:
                print("Failed to connect to db, retrying...")
                time.sleep(secs_between_tries)
                tries_left -= 1
        return connect()

    def get_pg_env_and_args(self) -> Tuple[Dict[str, str], List[str]]:
        env = os.environ.copy()
        env["PGPASSWORD"] = self.password
        args = [
            "-h",
            self.host,
            "-p",
            str(self.port),
            "-U",
            self.user,
            "-d",
            self.database,
        ]
        return (env, args)


@dataclass(frozen=True)
class DatasetSpec:
    name: str
    table: str
    csv_filename: str
    columns: List[Tuple[str, str]]
    primary_key: str | None = None


DATASETS: Dict[str, DatasetSpec] = {
    "chi_parcels": DatasetSpec(
        name="chi_parcels",
        table="chi_parcels",
        csv_filename="chi_parcels.csv",
        columns=[
            ("pin", "text"),
            ("pin10", "text"),
            ("year", "text"),
            ("class", "text"),
            ("triad_name", "text"),
            ("triad_code", "text"),
            ("township_name", "text"),
            ("township_code", "text"),
            ("nbhd_code", "text"),
            ("tax_code", "text"),
            ("zip_code", "text"),
            ("lon", "text"),
            ("lat", "text"),
            ("x_3435", "text"),
            ("y_3435", "text"),
            ("census_block_group_geoid", "text"),
            ("census_block_geoid", "text"),
            ("census_congressional_district_geoid", "text"),
            ("census_congressional_district_num", "text"),
            ("census_county_subdivision_geoid", "text"),
            ("census_place_geoid", "text"),
            ("census_puma_geoid", "text"),
            ("census_school_district_elementary_geoid", "text"),
            ("census_school_district_secondary_geoid", "text"),
            ("census_school_district_unified_geoid", "text"),
            ("census_state_representative_geoid", "text"),
            ("census_state_representative_num", "text"),
            ("census_state_senate_geoid", "text"),
            ("census_state_senate_num", "text"),
            ("census_tract_geoid", "text"),
            ("census_zcta_geoid", "text"),
            ("census_data_year", "text"),
            ("census_acs5_congressional_district_geoid", "text"),
            ("census_acs5_congressional_district_num", "text"),
            ("census_acs5_county_subdivision_geoid", "text"),
            ("census_acs5_place_geoid", "text"),
            ("census_acs5_puma_geoid", "text"),
            ("census_acs5_school_district_elementary_geoid", "text"),
            ("census_acs5_school_district_secondary_geoid", "text"),
            ("census_acs5_school_district_unified_geoid", "text"),
            ("census_acs5_state_representative_geoid", "text"),
            ("census_acs5_state_representative_num", "text"),
            ("census_acs5_state_senate_geoid", "text"),
            ("census_acs5_state_senate_num", "text"),
            ("census_acs5_tract_geoid", "text"),
            ("census_acs5_data_year", "text"),
            ("cook_board_of_review_district_num", "text"),
            ("cook_board_of_review_district_data_year", "text"),
            ("cook_commissioner_district_num", "text"),
            ("cook_commissioner_district_data_year", "text"),
            ("cook_judicial_district_num", "text"),
            ("cook_judicial_district_data_year", "text"),
            ("cook_municipality_num", "text"),
            ("cook_municipality_name", "text"),
            ("cook_municipality_data_year", "text"),
            ("ward_num", "text"),
            ("ward_chicago_data_year", "text"),
            ("ward_evanston_data_year", "text"),
            ("chicago_community_area_num", "text"),
            ("chicago_community_area_name", "text"),
            ("chicago_community_area_data_year", "text"),
            ("chicago_industrial_corridor_num", "text"),
            ("chicago_industrial_corridor_name", "text"),
            ("chicago_industrial_corridor_data_year", "text"),
            ("chicago_police_district_num", "text"),
            ("chicago_police_district_data_year", "text"),
            ("econ_coordinated_care_area_num", "text"),
            ("econ_coordinated_care_area_data_year", "text"),
            ("econ_enterprise_zone_num", "text"),
            ("econ_enterprise_zone_data_year", "text"),
            ("econ_industrial_growth_zone_num", "text"),
            ("econ_industrial_growth_zone_data_year", "text"),
            ("econ_qualified_opportunity_zone_num", "text"),
            ("econ_qualified_opportunity_zone_data_year", "text"),
            ("econ_central_business_district_num", "text"),
            ("econ_central_business_district_data_year", "text"),
            ("env_flood_fema_sfha", "text"),
            ("env_flood_fema_data_year", "text"),
            ("env_flood_fs_factor", "text"),
            ("env_flood_fs_risk_direction", "text"),
            ("env_flood_fs_data_year", "text"),
            ("env_ohare_noise_contour_no_buffer_bool", "text"),
            ("env_ohare_noise_contour_half_mile_buffer_bool", "text"),
            ("env_ohare_noise_contour_data_year", "text"),
            ("env_airport_noise_dnl", "text"),
            ("env_airport_noise_data_year", "text"),
            ("school_elementary_district_geoid", "text"),
            ("school_elementary_district_name", "text"),
            ("school_secondary_district_geoid", "text"),
            ("school_secondary_district_name", "text"),
            ("school_unified_district_geoid", "text"),
            ("school_unified_district_name", "text"),
            ("school_school_year", "text"),
            ("school_data_year", "text"),
            ("tax_municipality_num", "text"),
            ("tax_municipality_name", "text"),
            ("tax_school_elementary_district_num", "text"),
            ("tax_school_elementary_district_name", "text"),
            ("tax_school_secondary_district_num", "text"),
            ("tax_school_secondary_district_name", "text"),
            ("tax_school_unified_district_num", "text"),
            ("tax_school_unified_district_name", "text"),
            ("tax_community_college_district_num", "text"),
            ("tax_community_college_district_name", "text"),
            ("tax_fire_protection_district_num", "text"),
            ("tax_fire_protection_district_name", "text"),
            ("tax_library_district_num", "text"),
            ("tax_library_district_name", "text"),
            ("tax_park_district_num", "text"),
            ("tax_park_district_name", "text"),
            ("tax_sanitation_district_num", "text"),
            ("tax_sanitation_district_name", "text"),
            ("tax_special_service_area_num", "text"),
            ("tax_special_service_area_name", "text"),
            ("tax_tif_district_num", "text"),
            ("tax_tif_district_name", "text"),
            ("tax_data_year", "text"),
            ("access_cmap_walk_id", "text"),
            ("access_cmap_walk_nta_score", "text"),
            ("access_cmap_walk_total_score", "text"),
            ("access_cmap_walk_data_year", "text"),
            ("misc_subdivision_id", "text"),
            ("misc_subdivision_data_year", "text"),
            ("row_id", "text"),
        ],
    ),
    "chi_owners": DatasetSpec(
        name="chi_owners",
        table="chi_owners",
        csv_filename="chi_owners.csv",
        columns=[
            ("pin", "text"),
            ("pin10", "text"),
            ("year", "text"),
            ("prop_address_full", "text"),
            ("prop_address_city_name", "text"),
            ("prop_address_state", "text"),
            ("prop_address_zipcode_1", "text"),
            ("mail_address_name", "text"),
            ("mail_address_full", "text"),
            ("mail_address_city_name", "text"),
            ("mail_address_state", "text"),
            ("mail_address_zipcode_1", "text"),
            ("row_id", "text"),
        ],
    ),
    "chi_permits": DatasetSpec(
        name="chi_permits",
        table="chi_permits",
        csv_filename="chi_permits.csv",
        columns=[
            ("id", "text"),
            ("permit_", "text"),
            ("permit_status", "text"),
            ("permit_milestone", "text"),
            ("permit_type", "text"),
            ("review_type", "text"),
            ("application_start_date", "text"),
            ("issue_date", "text"),
            ("processing_time", "text"),
            ("street_number", "text"),
            ("street_direction", "text"),
            ("street_name", "text"),
            ("work_type", "text"),
            ("work_description", "text"),
            ("permit_condition", "text"),
            ("building_fee_paid", "text"),
            ("zoning_fee_paid", "text"),
            ("other_fee_paid", "text"),
            ("subtotal_paid", "text"),
            ("building_fee_unpaid", "text"),
            ("zoning_fee_unpaid", "text"),
            ("other_fee_unpaid", "text"),
            ("subtotal_unpaid", "text"),
            ("building_fee_waived", "text"),
            ("building_fee_subtotal", "text"),
            ("zoning_fee_subtotal", "text"),
            ("other_fee_subtotal", "text"),
            ("zoning_fee_waived", "text"),
            ("other_fee_waived", "text"),
            ("subtotal_waived", "text"),
            ("total_fee", "text"),
            ("contact_1_type", "text"),
            ("contact_1_name", "text"),
            ("contact_1_city", "text"),
            ("contact_1_state", "text"),
            ("contact_1_zipcode", "text"),
            ("contact_2_type", "text"),
            ("contact_2_name", "text"),
            ("contact_2_city", "text"),
            ("contact_2_state", "text"),
            ("contact_2_zipcode", "text"),
            ("contact_3_type", "text"),
            ("contact_3_name", "text"),
            ("contact_3_city", "text"),
            ("contact_3_state", "text"),
            ("contact_3_zipcode", "text"),
            ("contact_4_type", "text"),
            ("contact_4_name", "text"),
            ("contact_4_city", "text"),
            ("contact_4_state", "text"),
            ("contact_4_zipcode", "text"),
            ("contact_5_type", "text"),
            ("contact_5_name", "text"),
            ("contact_5_city", "text"),
            ("contact_5_state", "text"),
            ("contact_5_zipcode", "text"),
            ("contact_6_type", "text"),
            ("contact_6_name", "text"),
            ("contact_6_city", "text"),
            ("contact_6_state", "text"),
            ("contact_6_zipcode", "text"),
            ("contact_7_type", "text"),
            ("contact_7_name", "text"),
            ("contact_7_city", "text"),
            ("contact_7_state", "text"),
            ("contact_7_zipcode", "text"),
            ("contact_8_type", "text"),
            ("contact_8_name", "text"),
            ("contact_8_city", "text"),
            ("contact_8_state", "text"),
            ("contact_8_zipcode", "text"),
            ("contact_9_type", "text"),
            ("contact_9_name", "text"),
            ("contact_9_city", "text"),
            ("contact_9_state", "text"),
            ("contact_9_zipcode", "text"),
            ("contact_10_type", "text"),
            ("contact_10_name", "text"),
            ("contact_10_city", "text"),
            ("contact_10_state", "text"),
            ("contact_10_zipcode", "text"),
            ("contact_11_type", "text"),
            ("contact_11_name", "text"),
            ("contact_11_city", "text"),
            ("contact_11_state", "text"),
            ("contact_11_zipcode", "text"),
            ("contact_12_type", "text"),
            ("contact_12_name", "text"),
            ("contact_12_city", "text"),
            ("contact_12_state", "text"),
            ("contact_12_zipcode", "text"),
            ("contact_13_type", "text"),
            ("contact_13_name", "text"),
            ("contact_13_city", "text"),
            ("contact_13_state", "text"),
            ("contact_13_zipcode", "text"),
            ("contact_14_type", "text"),
            ("contact_14_name", "text"),
            ("contact_14_city", "text"),
            ("contact_14_state", "text"),
            ("contact_14_zipcode", "text"),
            ("contact_15_type", "text"),
            ("contact_15_name", "text"),
            ("contact_15_city", "text"),
            ("contact_15_state", "text"),
            ("contact_15_zipcode", "text"),
            ("reported_cost", "text"),
            ("pin_list", "text"),
            ("community_area", "text"),
            ("census_tract", "text"),
            ("ward", "text"),
            ("xcoordinate", "text"),
            ("ycoordinate", "text"),
            ("latitude", "text"),
            ("longitude", "text"),
            ("location", "text"),
        ],
    ),
    "chi_violations": DatasetSpec(
        name="chi_violations",
        table="chi_violations",
        csv_filename="chi_violations.csv",
        columns=[
            ("id", "text"),
            ("violation_last_modified_date", "text"),
            ("violation_date", "text"),
            ("violation_code", "text"),
            ("violation_status", "text"),
            ("violation_status_date", "text"),
            ("violation_description", "text"),
            ("violation_location", "text"),
            ("violation_inspector_comments", "text"),
            ("violation_ordinance", "text"),
            ("inspector_id", "text"),
            ("inspection_number", "text"),
            ("inspection_status", "text"),
            ("inspection_waived", "text"),
            ("inspection_category", "text"),
            ("department_bureau", "text"),
            ("address", "text"),
            ("street_number", "text"),
            ("street_direction", "text"),
            ("street_name", "text"),
            ("street_type", "text"),
            ("property_group", "text"),
            ("ssa", "text"),
            ("latitude", "text"),
            ("longitude", "text"),
            ("location", "text"),
        ],
    ),
    "chi_311": DatasetSpec(
        name="chi_311",
        table="chi_311",
        csv_filename="chi_311.csv",
        columns=[
            ("sr_number", "text"),
            ("sr_type", "text"),
            ("sr_short_code", "text"),
            ("created_department", "text"),
            ("owner_department", "text"),
            ("status", "text"),
            ("origin", "text"),
            ("created_date", "text"),
            ("last_modified_date", "text"),
            ("closed_date", "text"),
            ("street_address", "text"),
            ("city", "text"),
            ("state", "text"),
            ("zip_code", "text"),
            ("street_number", "text"),
            ("street_direction", "text"),
            ("street_name", "text"),
            ("street_type", "text"),
            ("duplicate", "text"),
            ("legacy_record", "text"),
            ("legacy_sr_number", "text"),
            ("parent_sr_number", "text"),
            ("community_area", "text"),
            ("ward", "text"),
            ("electrical_district", "text"),
            ("electricity_grid", "text"),
            ("police_sector", "text"),
            ("police_district", "text"),
            ("police_beat", "text"),
            ("precinct", "text"),
            ("sanitation_division_days", "text"),
            ("created_hour", "text"),
            ("created_day_of_week", "text"),
            ("created_month", "text"),
            ("x_coordinate", "text"),
            ("y_coordinate", "text"),
            ("latitude", "text"),
            ("longitude", "text"),
            ("location", "text"),
        ],
    ),
    "chi_foreclosed_rental_properties": DatasetSpec(
        name="chi_foreclosed_rental_properties",
        table="chi_foreclosed_rental_properties",
        csv_filename="chi_foreclosed_rental_properties.csv",
        columns=[
            ("id", "text"),
            ("property_address", "text"),
            ("submission_date", "text"),
            ("owner_name", "text"),
            ("owner_date", "text"),
            ("owner_management_agent_name", "text"),
            ("owner_notices_agent_name", "text"),
            ("owner_notices_agent_phone", "text"),
            ("owner_notices_agent_email", "text"),
            ("owner_address", "text"),
            ("owner_city", "text"),
            ("owner_state", "text"),
            ("owner_zip", "text"),
            ("owner_management_agent_address", "text"),
            ("owner_management_agent_city", "text"),
            ("owner_management_agent_state", "text"),
            ("owner_management_agent_zip", "text"),
            ("location", "text"),
        ],
    ),
    "chi_geographies": DatasetSpec(
        name="chi_geographies",
        table="chi_geographies",
        csv_filename="chi_geographies.csv",
        columns=[
            ("geo_type", "text"),
            ("area_num_1", "text"),
            ("area_numbe", "text"),
            ("community", "text"),
            ("edit_date", "text"),
            ("globalid", "text"),
            ("objectid", "text"),
            ("shape_area", "text"),
            ("shape_len", "text"),
            ("st_area_sh", "text"),
            ("st_length_", "text"),
            ("the_geom", "text"),
            ("ward", "text"),
            ("ward_id", "text"),
            ("zip", "text"),
        ],
    ),
}


# Rows without these are useless: nothing else identifies the parcel.
KEY_COLUMNS = {"chi_parcels": "pin", "chi_owners": "pin"}

# A download cut short can still look like a valid file. Refuse one that would
# lose most of a loaded table, unless the operator says that is intended.
MIN_ROWS_TO_COMPARE = 1000
MIN_KEPT_FRACTION = 1 / 3


class ChiDbBuilder:
    db: DbContext
    conn: DbConnection
    data_dir: Path
    is_testing: bool
    run_id: str

    def __init__(
        self, db: DbContext, is_testing: bool, data_dir: Path | None = None
    ) -> None:
        self.db = db
        self.is_testing = is_testing
        self.holds_refresh_lock = False

        if data_dir is None:
            if is_testing:
                data_dir = ROOT_DIR / "tests" / "data"
            else:
                data_dir = ROOT_DIR / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir = data_dir

        self.conn = db.connection()
        self.run_id = build_run_id("core-test" if is_testing else "core")
        ensure_load_audit_table(self.conn)

    @contextmanager
    def only_refresh(self) -> Iterator[None]:
        """Hold the refresh lock: two at once would mix up each other's tables.

        The lock belongs to the connection that does the writing, so losing that
        connection ends both together. A build holds the lock throughout, and the
        loads inside that build share it.
        """
        if self.holds_refresh_lock:
            yield
            return

        with self.conn:
            with self.conn.cursor() as cursor:
                cursor.execute("SELECT pg_try_advisory_lock(hashtext('wow-refresh'))")
                if not cursor.fetchone()[0]:
                    raise RuntimeError("Another data refresh is already running.")
        self.holds_refresh_lock = True
        try:
            yield
        except BaseException:
            try:
                self.conn.rollback()  # an aborted transaction would refuse the unlock
                self.release_refresh_lock()
            except Exception as error:
                # The connection is gone, and the lock with it. Report what went
                # wrong first, not this.
                print(f"Could not release the refresh lock: {error}")
            raise
        else:
            self.release_refresh_lock()
        finally:
            self.holds_refresh_lock = False

    def release_refresh_lock(self) -> None:
        with self.conn:
            with self.conn.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_unlock(hashtext('wow-refresh'))")

    def do_tables_exist(self, *names: str) -> bool:
        with self.conn:
            for name in names:
                with self.conn.cursor() as cursor:
                    cursor.execute(f"SELECT to_regclass('public.{name}')")
                    if cursor.fetchone()[0] is None:
                        return False
        return True

    def create_table(self, cursor: Any, spec: DatasetSpec, name: str) -> None:
        column_defs = [f"{name} {sql_type}" for name, sql_type in spec.columns]
        if spec.primary_key:
            column_defs.append(f"PRIMARY KEY ({spec.primary_key})")
        columns_sql = ",\n    ".join(column_defs)
        cursor.execute(f"CREATE TABLE IF NOT EXISTS {name} ({columns_sql})")

    def stage_csv(
        self, spec: DatasetSpec, csv_path: Path, staged: IO[str]
    ) -> tuple[list[str], int]:
        """Copy the columns we know into `staged`; return them and the row count.

        Staging lets us check the file, and ignore legacy columns that are no
        longer in the schema, before touching the existing table.
        """
        key = KEY_COLUMNS.get(spec.name)
        with csv_path.open("r", newline="", encoding="utf-8", errors="replace") as f:
            # Strict, so that a file ending inside a quoted value is an error.
            reader = csv.DictReader(f, strict=True)
            if not reader.fieldnames:
                raise ValueError(f"{csv_path} is missing a CSV header row.")

            known_columns = {name for name, _ in spec.columns}
            columns = [name for name in reader.fieldnames if name in known_columns]
            if not columns or (key and key not in columns):
                raise ValueError(
                    f"{csv_path} lacks the columns needed for table {spec.table}."
                )

            writer = csv.DictWriter(staged, fieldnames=columns)
            writer.writeheader()
            row_count = 0
            for row in reader:
                # DictReader pads short rows with None and files extras under None.
                if None in row or None in row.values():
                    raise ValueError(
                        f"{csv_path} line {reader.line_num} has the wrong number of"
                        f" columns; keeping the existing {spec.table}."
                    )
                values = {name: row.get(name) or "" for name in columns}
                if not (values[key] if key else any(values.values())):
                    continue
                row_count += 1
                writer.writerow(values)

        if row_count == 0:
            raise ValueError(
                f"{csv_path} has no usable rows; keeping the existing {spec.table}."
            )
        staged.seek(0)
        return columns, row_count

    def check_not_truncated(self, spec: DatasetSpec, row_count: int) -> None:
        if os.environ.get("WOW_ALLOW_SHRINK") == "1":
            return
        if not self.do_tables_exist(spec.table):
            return
        with self.conn:
            with self.conn.cursor() as cursor:
                cursor.execute(f"SELECT count(*) FROM {spec.table}")
                current = cursor.fetchone()[0]
        if current >= MIN_ROWS_TO_COMPARE and row_count < current * MIN_KEPT_FRACTION:
            raise ValueError(
                f"{spec.csv_filename} has {row_count} rows but {spec.table} already has"
                f" {current}; keeping it. Set WOW_ALLOW_SHRINK=1 if this is intended."
            )

    def load_csv(self, spec: DatasetSpec) -> None:
        """Replace a table with its CSV, or leave the table as it was."""
        with self.only_refresh():
            self._load_csv(spec)

    def _load_csv(self, spec: DatasetSpec) -> None:
        csv_path = self.data_dir / spec.csv_filename
        if not csv_path.exists():
            print(
                f"Skipping {spec.name}: {csv_path.name} not found in {self.data_dir}."
            )
            with self.conn:
                with self.conn.cursor() as cursor:
                    self.create_table(cursor, spec, spec.table)
            record_load_audit(
                self.conn,
                dataset_name=spec.name,
                table_name=spec.table,
                row_count=0,
                source_ref=str(csv_path),
                run_id=self.run_id,
                status="skipped",
                details={"reason": "source_csv_missing", "is_testing": self.is_testing},
            )
            return

        try:
            with tempfile.NamedTemporaryFile(
                mode="w+", newline="", encoding="utf-8"
            ) as staged:
                columns, row_count = self.stage_csv(spec, csv_path, staged)
                self.check_not_truncated(spec, row_count)

                # Load beside the live table, then swap, so that readers wait
                # only for the rename and a failure leaves the old rows.
                incoming = f"{spec.table}_incoming"
                with self.conn:
                    with self.conn.cursor() as cursor:
                        cursor.execute(f"DROP TABLE IF EXISTS {incoming}")
                        self.create_table(cursor, spec, incoming)
                        cursor.copy_expert(
                            f"COPY {incoming} ({','.join(columns)})"
                            " FROM STDIN WITH CSV HEADER",
                            staged,
                        )
                with self.conn:
                    with self.conn.cursor() as cursor:
                        cursor.execute("SET LOCAL lock_timeout = '30s'")
                        cursor.execute(f"DROP TABLE IF EXISTS {spec.table}")
                        cursor.execute(f"ALTER TABLE {incoming} RENAME TO {spec.table}")
        except Exception as error:
            record_load_audit(
                self.conn,
                dataset_name=spec.name,
                table_name=spec.table,
                row_count=0,
                source_ref=str(csv_path),
                run_id=self.run_id,
                status="failed",
                details={
                    "reason": "load_failed",
                    "error": str(error),
                    "is_testing": self.is_testing,
                },
            )
            raise
        record_load_audit(
            self.conn,
            dataset_name=spec.name,
            table_name=spec.table,
            row_count=row_count,
            source_ref=str(csv_path),
            run_id=self.run_id,
            status="success",
            details={
                "is_testing": self.is_testing,
                "columns_loaded": columns,
                "loader": "core",
            },
        )
        print(f"Loaded {spec.name} from {csv_path.name}.")

    def ensure_dataset(self, name: str) -> None:
        print(f"Ensuring Chicago dataset '{name}' is loaded...")
        self.load_csv(DATASETS[name])

    def ensure_supplemental_tables(self) -> None:
        """Create empty tax-sale and recorder tables on a fresh database.

        The summary SQL reads them, but only scripts/load_supplemental_data.py
        fills them, and that needs this build to have run first.
        """
        for table, sql_file in [
            ("chi_tax_sale_annual", "create_tax_sale_tables.sql"),
            ("chi_recorder_documents", "create_recorder_tables.sql"),
        ]:
            if not self.do_tables_exist(table):
                self.run_sql_file(SQL_DIR / sql_file)

    def run_sql_file(self, sqlpath: Path) -> None:
        sql = sqlpath.read_text()
        with self.conn:
            with self.conn.cursor() as cursor:
                cursor.execute(sql)

    def build(self) -> None:
        with self.only_refresh():
            self._build()

    def _build(self) -> None:
        if self.is_testing:
            print("Loading the database with Chicago test data.")
        else:
            print("Loading the database with Chicago data (this could take a while).")

        for dataset in get_dataset_dependencies(for_api=True):
            self.ensure_dataset(dataset)

        self.ensure_supplemental_tables()

        for sqlpath in get_sqlfile_paths("pre"):
            print(f"Running {sqlpath.name}...")
            self.run_sql_file(sqlpath)

        with self.conn:
            populate_portfolios_table(self.conn)

        for sqlpath in get_sqlfile_paths("post"):
            print(f"Running {sqlpath.name}...")
            self.run_sql_file(sqlpath)


def create_missing_tables(conn: DbConnection, specs: Iterable[Any]) -> None:
    """Run the SQL file of each supplemental table that does not exist yet.

    Those files start by dropping their tables, so an existing table is left alone:
    its rows are replaced only once the new ones have loaded.
    """
    for spec in specs:
        with conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT to_regclass(%s)", [spec.table])
                if cursor.fetchone()[0] is None:
                    print(f"Creating {spec.table}...")
                    cursor.execute((SQL_DIR / spec.sql_create_file).read_text())


def get_dataset_dependencies(for_api: bool) -> List[str]:
    result = WOW_YML["dependencies"]
    if for_api:
        result += WOW_YML["api_dependencies"]
    return result


def get_sqlfile_paths(type: Literal["pre", "post", "all"]) -> List[Path]:
    pre_sql = [SQL_DIR / sqlfile for sqlfile in WOW_YML["wow_pre_sql"]]
    post_sql = [SQL_DIR / sqlfile for sqlfile in WOW_YML["wow_post_sql"]]
    if type == "pre":
        return pre_sql
    if type == "post":
        return post_sql
    return pre_sql + post_sql


def dbshell(db: DbContext):
    env, args = db.get_pg_env_and_args()
    import subprocess

    retval = subprocess.call(["psql", *args], env=env)
    sys.exit(retval)


def loadtestdata(db: DbContext):
    ChiDbBuilder(db, is_testing=True).build()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers()

    parser.add_argument(
        "-u",
        "--database-url",
        help="Set database URL. Defaults to the DATABASE_URL env variable.",
        default=os.environ.get("DATABASE_URL", ""),
    )

    parser_exportgraph = subparsers.add_parser("exportgraph")
    parser_exportgraph.set_defaults(cmd="exportgraph")
    parser_exportgraph.add_argument(
        "-o", "--outfile", help="JSON filename to export to.", default="portfolios.json"
    )

    parser_loadtestdata = subparsers.add_parser("loadtestdata")
    parser_loadtestdata.set_defaults(cmd="loadtestdata")

    parser_builddb = subparsers.add_parser("builddb")
    parser_builddb.add_argument(
        "--update",
        action="store_true",
        help="Accepted for existing scripts; every build refreshes the datasets.",
    )
    parser_builddb.set_defaults(cmd="builddb")

    parser_dbshell = subparsers.add_parser("dbshell")
    parser_dbshell.set_defaults(cmd="dbshell")

    args = parser.parse_args()

    database_url: str = args.database_url

    if not database_url:
        print(
            "Please define DATABASE_URL in the environment or pass one in\n"
            "via the --database-url option."
        )
        if dotenv_loaded:
            print("You can also define it in a .env file.")
        else:
            print(
                'If you run "pip install dotenv", you can also define it '
                "in a .env file."
            )
        sys.exit(1)

    db = DbContext.from_url(args.database_url)

    cmd = getattr(args, "cmd", "")

    if cmd == "loadtestdata":
        loadtestdata(db)
    elif cmd == "dbshell":
        dbshell(db)
    elif cmd == "builddb":
        ChiDbBuilder(db, is_testing=False).build()
    elif cmd == "exportgraph":
        with open(args.outfile, "w") as f:
            with db.connection() as conn:
                export_portfolios_table_json(conn, f)
        print(f"Wrote portfolio graph to {args.outfile}.")
    else:
        parser.print_help()
        sys.exit(1)
