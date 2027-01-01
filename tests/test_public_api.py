"""What the API returns to the public, to admins, and on an empty database.

The endpoints run their real SQL against the test database. Every owner, phone
number and email here is invented.
"""
import json
from pathlib import Path

import psycopg2
import pytest
from django.db import ProgrammingError
from django.http import QueryDict
from django.test import RequestFactory, override_settings

import dbtool
from wow import apiutil, dbutil, views, views_entity
from wow.forms import MapViewportForm, NearbyPropertiesForm

from .nycdb_context import TEST_DB

SQL_DIR = Path(__file__).resolve().parents[1] / "sql"
PIN = "12345678901234"
NEIGHBOR_PIN = "12345678911234"
PHONE = "312-555-0100"
EMAIL = "owner@example.com"
SKIP_TRACE = "SYNTHETIC-SKIP-TRACE"
PRIVATE_VALUES = [PHONE, EMAIL, SKIP_TRACE]

PUBLIC_ENDPOINTS = [
    views.address_query,
    views.address_buildinginfo,
    views.address_nearby,
    views_entity.parcel_entities,
]
ADMIN_ENDPOINTS = [
    (views_entity.entity_search, {"q": "synthetic"}),
    (views_entity.entity_contacts, {"entity_id": "1"}),
]


@pytest.fixture(autouse=True)
def api_uses_test_db(db, monkeypatch):
    conn = TEST_DB.connection()
    conn.autocommit = True
    # dbutil unwraps Django's cursor to reach psycopg2's.
    monkeypatch.setattr(
        dbutil.psycopg2.extras, "register_default_jsonb", lambda _: None
    )
    monkeypatch.setattr(dbutil, "connections", {"wow": DjangoLikeConnection(conn)})
    monkeypatch.setattr(views, "connections", {"wow": conn})
    monkeypatch.setattr(views_entity, "connections", {"wow": conn})
    with override_settings(ADMIN_API_TOKEN="admin-secret", RATELIMIT_ENABLE=False):
        yield conn
    conn.close()


class DjangoLikeConnection:
    def __init__(self, conn):
        self.conn = conn

    def cursor(self):
        return DjangoLikeCursor(self.conn.cursor())


class DjangoLikeCursor:
    def __init__(self, cursor):
        self.cursor = cursor

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.cursor.close()

    def execute(self, *args):
        try:
            self.cursor.execute(*args)
        except psycopg2.ProgrammingError as error:
            raise ProgrammingError(str(error)) from error  # as Django reports it

    def __getattr__(self, name):
        return getattr(self.cursor, name)


@pytest.fixture(scope="module")
def loaded(db):
    builder = dbtool.ChiDbBuilder(TEST_DB, is_testing=True)
    builder.build()
    builder.conn.close()
    with db.cursor() as cur:
        cur.execute((SQL_DIR / "create_contact_tables.sql").read_text())
        cur.execute(
            """
            -- A neighbour, so that nearby results are not empty.
            INSERT INTO wow_parcels
                (pin, pin10, address, owner_id, owner_name, mailing_address, lat, lng, geog)
            SELECT %(neighbor)s, left(%(neighbor)s, 10), '102 SAMPLE ST', owner_id, owner_name,
                mailing_address, lat, lng, geog
            FROM wow_parcels;
            INSERT INTO canonical_entities (id, entity_type, canonical_name, normalized_name)
            VALUES (1, 'business', 'SYNTHETIC HOLDINGS', 'synthetic holdings');
            INSERT INTO entity_parcel_mappings
                (entity_id, pin, mapping_confidence, source_system)
            VALUES (1, %(pin)s, 90, 'test');
            INSERT INTO entity_aliases
                (entity_id, alias_name, normalized_alias, source_system)
            SELECT DISTINCT 1, owner_name, lower(owner_name), 'test' FROM wow_parcels;
            INSERT INTO entity_contacts (
                entity_id, contact_type, contact_value, normalized_value,
                source_system, confidence_score, is_primary
            ) VALUES
                (1, 'phone', %(phone)s, %(phone)s, 'test', 95, true),
                (1, 'email', %(email)s, %(email)s, 'test', 95, true);
            INSERT INTO propstream_parcel_records (pin, records)
            VALUES (
                %(pin)s,
                jsonb_build_array(jsonb_build_object('Owner', %(trace)s::text))
            );
            """,
            {
                "pin": PIN,
                "neighbor": NEIGHBOR_PIN,
                "phone": PHONE,
                "email": EMAIL,
                "trace": SKIP_TRACE,
            },
        )


def get(view, params, token=None):
    headers = {"HTTP_AUTHORIZATION": f"Token {token}"} if token else {}
    return view(RequestFactory().get("/", params, **headers))


@pytest.mark.parametrize("token", [None, "wrong"])
@pytest.mark.parametrize("view", PUBLIC_ENDPOINTS)
def test_public_callers_get_the_page_without_contact_details(loaded, view, token):
    response = get(view, {"pin": PIN}, token)
    body = response.content.decode()
    assert response.status_code == 200
    assert PIN in body
    if view in (views.address_nearby, views_entity.parcel_entities):
        assert NEIGHBOR_PIN in body
    for value in PRIVATE_VALUES:
        assert value not in body


@pytest.mark.parametrize("view", PUBLIC_ENDPOINTS)
def test_admins_still_get_contact_details_uncached(loaded, view):
    response = get(view, {"pin": PIN}, "admin-secret")
    body = response.content.decode()
    assert any(value in body for value in PRIVATE_VALUES)
    assert "no-store" in response["Cache-Control"]


@pytest.mark.parametrize("view,params", ADMIN_ENDPOINTS)
def test_entity_lookups_need_the_admin_token(loaded, view, params):
    assert get(view, params).status_code == 401
    assert get(view, params, "wrong").status_code == 401
    assert get(view, params, "admin-secret").status_code == 200


def test_contacts_stay_hidden_when_no_admin_token_is_configured():
    with override_settings(ADMIN_API_TOKEN=None):
        request = RequestFactory().get("/", HTTP_AUTHORIZATION="Token None")
        assert not apiutil.can_view_contacts(request)


def test_health_reports_data_separately_from_liveness(loaded):
    assert get(views.health_check, {}).status_code == 200
    response = get(views.data_health_check, {})
    body = json.loads(response.content)
    assert response.status_code == 200, body
    assert body["status"] == "ready"
    assert body["last_loaded_at"]


def test_empty_database_is_live_but_has_missing_data(api_uses_test_db):
    with api_uses_test_db.cursor() as cur:
        cur.execute("SET search_path = pg_catalog")  # hides every table we load
    assert get(views.health_check, {}).status_code == 200
    response = get(views.data_health_check, {})
    body = json.loads(response.content)
    assert response.status_code == 503
    assert body["status"] == "missing_data"
    assert "wow_parcels" in body["missing"]


@pytest.mark.parametrize(
    "breakage,reported",
    [
        ("TRUNCATE chi_311", "chi_311"),
        ("TRUNCATE chi_owners", "chi_owners"),
        ("DROP TABLE wow_tax_sale_summary", "get_assoc_addrs_from_pin"),
        ("ALTER TABLE wow_building_history RENAME building TO old", "timeline"),
    ],
)
def test_data_health_notices_empty_feeds_and_broken_queries(
    loaded, api_uses_test_db, breakage, reported
):
    # One transaction, undone at the end, so other tests keep their data.
    api_uses_test_db.autocommit = False
    with api_uses_test_db.cursor() as cur:
        cur.execute(breakage)
    try:
        response = get(views.data_health_check, {})
    finally:
        api_uses_test_db.rollback()
    assert response.status_code == 503
    assert reported in json.loads(response.content)["missing"]


@pytest.mark.parametrize(
    "view,params",
    [
        (views.owner_current, {"owner_name": "ANY"}),
        (views.owner_search_by_area, {"pin": PIN}),
        (views.address_nearby, {"pin": PIN}),
        (views.address_indicatorhistory, {"pin": PIN}),
        (
            views.address_overview_map,
            {"north": 42, "south": 41, "east": -87, "west": -88},
        ),
    ],
)
def test_missing_tables_are_an_outage_not_an_empty_result(
    api_uses_test_db, view, params
):
    with api_uses_test_db.cursor() as cur:
        cur.execute("SET search_path = pg_catalog")
    assert get(view, params).status_code == 503


def test_health_does_not_leak_connection_errors(monkeypatch):
    class Broken:
        def cursor(self):
            raise RuntimeError("password=hunter2")

    monkeypatch.setattr(views, "connections", {"wow": Broken()})
    for view in (views.health_check, views.data_health_check):
        response = get(view, {})
        assert response.status_code == 503
        assert b"hunter2" not in response.content


def test_omitted_options_use_their_documented_defaults():
    nearby = NearbyPropertiesForm(QueryDict(f"pin={PIN}"))
    assert nearby.is_valid()
    assert (nearby.cleaned_data["radius_m"], nearby.cleaned_data["limit"]) == (200, 25)

    viewport = MapViewportForm(QueryDict("north=42&south=41&east=-87&west=-88"))
    assert viewport.is_valid()
    assert viewport.cleaned_data["limit"] == 800
