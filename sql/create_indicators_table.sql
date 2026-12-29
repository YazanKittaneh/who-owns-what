DROP TABLE IF EXISTS wow_indicators;

-- Each parcel shows the counts for its building, so every unit of a condo
-- carries the same violation total. Never sum these across parcels directly:
-- count each building once (see agg_function.sql).
--
-- Source rows are de-duplicated on their natural key because paged downloads
-- can repeat a record. Rows without a key are all kept.
CREATE TABLE wow_indicators AS
WITH permits_expanded AS (
    -- One permit can list several parcels: "1704100001 | 1704100002".
    SELECT DISTINCT
        coalesce(nullif(cp.id, ''), 'row:' || cp.ctid::text) AS permit_key,
        left(regexp_replace(pin_value, '\D', '', 'g'), 10) AS pin10
    FROM chi_permits AS cp
    CROSS JOIN LATERAL regexp_split_to_table(coalesce(cp.pin_list, ''), '\|') AS pin_value
),
permits AS (
    SELECT pin10, count(*) AS permits_total
    FROM permits_expanded
    WHERE pin10 <> ''
    GROUP BY pin10
),
violations_unique AS (
    SELECT DISTINCT ON (coalesce(nullif(id, ''), 'row:' || ctid::text))
        wow_building_key(
            concat_ws(' ', street_number, street_direction, street_name, street_type)
        ) AS building_key,
        violation_status
    FROM chi_violations
    ORDER BY
        coalesce(nullif(id, ''), 'row:' || ctid::text),
        violation_last_modified_date DESC NULLS LAST
),
violations AS (
    SELECT
        building_key,
        count(*) AS violations_total,
        count(*) FILTER (WHERE violation_status ILIKE 'open%') AS violations_open
    FROM violations_unique
    WHERE building_key IS NOT NULL
    GROUP BY building_key
),
requests_unique AS (
    SELECT DISTINCT ON (coalesce(nullif(sr_number, ''), 'row:' || ctid::text))
        wow_building_key(
            concat_ws(' ', street_number, street_direction, street_name, street_type)
        ) AS building_key
    FROM chi_311
    ORDER BY
        coalesce(nullif(sr_number, ''), 'row:' || ctid::text),
        last_modified_date DESC NULLS LAST
),
requests AS (
    SELECT building_key, count(*) AS requests_311_total
    FROM requests_unique
    WHERE building_key IS NOT NULL
    GROUP BY building_key
)
SELECT
    p.pin,
    coalesce(permits.permits_total, 0) AS permits_total,
    coalesce(violations.violations_open, 0) AS violations_open,
    coalesce(violations.violations_total, 0) AS violations_total,
    coalesce(requests.requests_311_total, 0) AS requests_311_total
FROM wow_parcels AS p
LEFT JOIN permits USING (pin10)
LEFT JOIN violations USING (building_key)
LEFT JOIN requests USING (building_key);

CREATE INDEX ON wow_indicators (pin);
