DROP TABLE IF EXISTS wow_indicatorhistory_monthly;

-- Monthly version of wow_indicators; matching and de-duplication follow the
-- same rules, and de-duplication comes first so that both tables pick the same
-- copy of an event. Events without a usable month appear only in the totals.
--
-- Only the year and month are parsed: a day such as 2024-02-30 would otherwise
-- abort the whole build.
CREATE TABLE wow_indicatorhistory_monthly AS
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
),
-- Count per building and month first, then give every parcel its building's row.
events AS (
    SELECT p.pin, e.month, e.permits, 0 AS violations, 0 AS violations_open, 0 AS requests
    FROM (
        SELECT pin10, month, count(*) AS permits
        FROM permits_expanded
        WHERE pin10 <> '' AND month IS NOT NULL
        GROUP BY pin10, month
    ) AS e
    JOIN wow_parcels AS p USING (pin10)

    UNION ALL

    SELECT p.pin, e.month, 0, e.violations, e.violations_open, 0
    FROM (
        SELECT
            building_key,
            month,
            count(*) AS violations,
            count(*) FILTER (WHERE violation_status ILIKE 'open%') AS violations_open
        FROM violations_unique
        WHERE month IS NOT NULL
        GROUP BY building_key, month
    ) AS e
    JOIN wow_parcels AS p USING (building_key)

    UNION ALL

    SELECT p.pin, e.month, 0, 0, 0, e.requests
    FROM (
        SELECT building_key, month, count(*) AS requests
        FROM requests_unique
        WHERE month IS NOT NULL
        GROUP BY building_key, month
    ) AS e
    JOIN wow_parcels AS p USING (building_key)
)
SELECT
    pin,
    month,
    sum(permits)::int AS permits_total,
    sum(violations)::int AS violations_total,
    sum(violations_open)::int AS violations_open,
    sum(requests)::int AS service_requests_total
FROM events
GROUP BY pin, month;

CREATE INDEX ON wow_indicatorhistory_monthly (pin, month);
CREATE INDEX ON wow_indicatorhistory_monthly (pin);
