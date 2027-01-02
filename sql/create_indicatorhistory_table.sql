DROP TABLE IF EXISTS wow_building_history;
-- Replaced by the table above: it repeated every building's months for each of
-- its units, which for the whole city means tens of millions of rows.
DROP TABLE IF EXISTS wow_indicatorhistory_monthly CASCADE;

-- Monthly version of wow_indicators, with one row per building and month.
-- `building` is 'permit:<10-digit PIN>' for permits and 'address:<building key>'
-- for violations and 311 requests, the two ways events are matched to parcels.
--
-- Matching and de-duplication follow the same rules as wow_indicators, and
-- de-duplication comes first so that both tables pick the same copy of an event.
-- Events without a usable month appear only in the totals.
--
-- Only the year and month are parsed: a day such as 2024-02-30 would otherwise
-- abort the whole build.
CREATE TABLE wow_building_history AS
WITH permits_expanded AS (
    SELECT DISTINCT ON (permit_key, pin10)
        coalesce(nullif(cp.id, ''), 'row:' || cp.ctid::text) AS permit_key,
        left(regexp_replace(pin_value, '\D', '', 'g'), 10) AS pin10,
        CASE WHEN cp.issue_date ~ '^(19|20)[0-9]{2}-(0[1-9]|1[0-2])([^0-9]|$)' THEN (left(cp.issue_date, 7) || '-01')::date END AS month
    FROM chi_permits AS cp
    CROSS JOIN LATERAL regexp_split_to_table(coalesce(cp.pin_list, ''), '\|') AS pin_value
    ORDER BY permit_key, pin10, month NULLS LAST
),
violations_unique AS (
    SELECT DISTINCT ON (coalesce(nullif(id, ''), 'row:' || ctid::text))
        wow_building_key(
            concat_ws(' ', street_number, street_direction, street_name, street_type)
        ) AS building_key,
        CASE WHEN violation_date ~ '^(19|20)[0-9]{2}-(0[1-9]|1[0-2])([^0-9]|$)' THEN (left(violation_date, 7) || '-01')::date END AS month,
        violation_status
    FROM chi_violations
    ORDER BY
        coalesce(nullif(id, ''), 'row:' || ctid::text),
        violation_last_modified_date DESC NULLS LAST
),
requests_unique AS (
    SELECT DISTINCT ON (coalesce(nullif(sr_number, ''), 'row:' || ctid::text))
        wow_building_key(
            concat_ws(' ', street_number, street_direction, street_name, street_type)
        ) AS building_key,
        CASE WHEN created_date ~ '^(19|20)[0-9]{2}-(0[1-9]|1[0-2])([^0-9]|$)' THEN (left(created_date, 7) || '-01')::date END AS month
    FROM chi_311
    ORDER BY
        coalesce(nullif(sr_number, ''), 'row:' || ctid::text),
        last_modified_date DESC NULLS LAST
)
SELECT
    'permit:' || pin10 AS building,
    month,
    count(*)::int AS permits_total,
    0 AS violations_total,
    0 AS violations_open,
    0 AS service_requests_total
FROM permits_expanded
WHERE month IS NOT NULL AND pin10 IN (SELECT pin10 FROM wow_parcels)
GROUP BY pin10, month

UNION ALL

SELECT
    'address:' || building_key,
    month,
    0,
    sum(violations)::int,
    sum(violations_open)::int,
    sum(requests)::int
FROM (
    SELECT
        building_key,
        month,
        1 AS violations,
        (coalesce(violation_status, '') ILIKE 'open%')::int AS violations_open,
        0 AS requests
    FROM violations_unique

    UNION ALL

    SELECT building_key, month, 0, 0, 1
    FROM requests_unique
) AS events
WHERE month IS NOT NULL AND building_key IN (SELECT building_key FROM wow_parcels)
GROUP BY building_key, month;

CREATE INDEX ON wow_building_history (building, month);
