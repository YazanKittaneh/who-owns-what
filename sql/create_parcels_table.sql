CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Address key shared by parcels, violations and 311 requests, so that every
-- condo unit in a building matches the events recorded against its street
-- address. Steps, innermost first: tidy case, punctuation and spacing; drop a
-- marked unit ("APT 3", "#3"); drop a bare unit after the street type ("ST 5A");
-- shorten a spelled-out street type.
--
-- Suffix words need a word boundary (or a digit, as in "APT3B"): without it
-- "FL" would swallow FLOURNOY and "STE" would swallow STEWART. A bare unit must
-- contain a digit, so that lettered streets such as AVENUE L stay distinct.
CREATE OR REPLACE FUNCTION wow_building_key(_address text)
RETURNS text AS $$
    SELECT nullif(
        CASE substring(street from '\S+$')
            WHEN 'STREET' THEN regexp_replace(street, 'STREET$', 'ST')
            WHEN 'AVENUE' THEN regexp_replace(street, 'AVENUE$', 'AVE')
            WHEN 'BOULEVARD' THEN regexp_replace(street, 'BOULEVARD$', 'BLVD')
            WHEN 'PLACE' THEN regexp_replace(street, 'PLACE$', 'PL')
            WHEN 'ROAD' THEN regexp_replace(street, 'ROAD$', 'RD')
            WHEN 'DRIVE' THEN regexp_replace(street, 'DRIVE$', 'DR')
            WHEN 'COURT' THEN regexp_replace(street, 'COURT$', 'CT')
            WHEN 'PARKWAY' THEN regexp_replace(street, 'PARKWAY$', 'PKWY')
            WHEN 'TERRACE' THEN regexp_replace(street, 'TERRACE$', 'TER')
            ELSE street
        END,
        ''
    )
    FROM (
        SELECT trim(regexp_replace(
            regexp_replace(
                regexp_replace(
                    trim(translate(replace(upper(coalesce(_address, '')), '#', ' #'), '.,', '  ')),
                    '\s+', ' ', 'g'
                ),
                '\s(#|(APT|UNIT|SUITE|STE|FL|FLOOR|RM|ROOM|PH)(\M|\d)|P-?\d).*$',
                ''
            ),
            '(\s(ST|STREET|AVE|AVENUE|BLVD|BOULEVARD|PL|PLACE|RD|ROAD|DR|DRIVE|CT|COURT|PKWY|PARKWAY|TER|TERRACE))\s(\d\w*|[A-Z]\d+)$',
            '\1'
        )) AS street
    ) AS tidy;
$$ LANGUAGE SQL IMMUTABLE PARALLEL SAFE;

DROP TABLE IF EXISTS wow_parcels CASCADE;

CREATE TABLE wow_parcels AS
WITH latest_parcels AS (
    SELECT DISTINCT ON (pin)
        *
    FROM chi_parcels
    ORDER BY
        pin,
        NULLIF(regexp_replace(year::text, '\.0+$', ''), '')::int DESC NULLS LAST
),
latest_owners AS (
    SELECT DISTINCT ON (pin)
        *
    FROM chi_owners
    ORDER BY
        pin,
        NULLIF(regexp_replace(year::text, '\.0+$', ''), '')::int DESC NULLS LAST
),
parcels_with_owner AS (
    SELECT
        p.pin,
        p.pin10,
        p.class,
        p.zip_code,
        p.lat,
        p.lon,
        p.ward_num,
        p.chicago_community_area_name,
        p.census_tract_geoid,
        o.prop_address_full,
        o.prop_address_city_name,
        o.prop_address_state,
        o.prop_address_zipcode_1,
        o.mail_address_name,
        o.mail_address_full,
        o.mail_address_city_name,
        o.mail_address_state,
        o.mail_address_zipcode_1,
        o.row_id
    FROM latest_parcels AS p
    LEFT JOIN latest_owners AS o ON o.pin = p.pin
)
SELECT
    p.pin,
    substring(p.prop_address_full from '^([0-9]+[A-Za-z]?)') AS housenumber,
    nullif(regexp_replace(p.prop_address_full, '^\s*[0-9]+[A-Za-z]?\s+', ''), '') AS streetname,
    p.prop_address_full AS address,
    p.prop_address_city_name AS city,
    p.prop_address_state AS state,
    COALESCE(p.prop_address_zipcode_1, p.zip_code) AS zip,
    NULL::integer AS units_res,
    p.class AS land_class,
    NULL::text AS building_class,
    p.row_id AS owner_id,
    p.mail_address_name AS owner_name,
    p.mail_address_full AS mailing_address,
    p.mail_address_city_name AS mailing_city,
    p.mail_address_state AS mailing_state,
    p.mail_address_zipcode_1 AS mailing_zip,
    NULLIF(p.lat, '')::numeric AS lat,
    NULLIF(p.lon, '')::numeric AS lng,
    CASE
        WHEN NULLIF(p.lat, '') IS NOT NULL AND NULLIF(p.lon, '') IS NOT NULL
        THEN ST_SetSRID(
            ST_MakePoint(
                NULLIF(p.lon, '')::numeric,
                NULLIF(p.lat, '')::numeric
            ),
            4326
        )::geography
    END AS geog,
    p.ward_num AS ward,
    p.chicago_community_area_name AS community_area,
    p.census_tract_geoid AS census_tract,
    p.pin10,
    wow_building_key(p.prop_address_full) AS building_key
FROM parcels_with_owner AS p;

CREATE INDEX ON wow_parcels (pin);
CREATE INDEX ON wow_parcels (owner_id);
CREATE INDEX ON wow_parcels (zip);
CREATE INDEX ON wow_parcels (ward);
CREATE INDEX ON wow_parcels (pin10);
CREATE INDEX ON wow_parcels (building_key);
CREATE INDEX ON wow_parcels (community_area);
CREATE INDEX IF NOT EXISTS wow_parcels_address_trgm_idx ON wow_parcels USING GIN (address gin_trgm_ops);
CREATE INDEX IF NOT EXISTS wow_parcels_address_lower_prefix_idx
    ON wow_parcels (lower(address) text_pattern_ops);
CREATE INDEX IF NOT EXISTS wow_parcels_streetname_lower_prefix_idx
    ON wow_parcels (lower(streetname) text_pattern_ops);
CREATE INDEX IF NOT EXISTS wow_parcels_housenumber_lower_prefix_idx
    ON wow_parcels (lower(housenumber) text_pattern_ops);
CREATE INDEX IF NOT EXISTS wow_parcels_fulladdr_lower_prefix_idx
    ON wow_parcels (
        (coalesce(lower(housenumber), '') || ' ' || coalesce(lower(streetname), '')) text_pattern_ops
    );
CREATE INDEX IF NOT EXISTS wow_parcels_geog_idx ON wow_parcels USING GIST (geog);

-- The count queries that run next join on this table and plan badly without stats.
ANALYZE wow_parcels;
