DROP FUNCTION IF EXISTS get_agg_info_from_pin(text);

-- Portfolio totals. Parcels in one building repeat that building's counts, so
-- take one row per building before summing. client/src/components/
-- SummaryCalculation.ts applies the same rule in the browser.
CREATE OR REPLACE FUNCTION get_agg_info_from_pin(_pin text)
RETURNS TABLE (
    parcels integer,
    units_res integer,
    permits_total integer,
    violations_open integer,
    violations_total integer,
    requests_311_total integer
) AS $$
    WITH portfolio AS (
        SELECT
            p.pin,
            p.units_res,
            coalesce(nullif(p.pin10, ''), 'pin:' || p.pin) AS permit_building,
            coalesce(p.building_key, 'pin:' || p.pin) AS address_building,
            i.permits_total,
            i.violations_open,
            i.violations_total,
            i.requests_311_total
        FROM wow_parcels AS p
        LEFT JOIN wow_indicators AS i USING (pin)
        WHERE p.pin = ANY(
            SELECT unnest(pins)
            FROM wow_portfolios
            WHERE _pin = ANY(pins)
        )
    ),
    by_permit_building AS (
        SELECT max(permits_total) AS permits_total
        FROM portfolio
        GROUP BY permit_building
    ),
    by_address AS (
        SELECT
            max(violations_open) AS violations_open,
            max(violations_total) AS violations_total,
            max(requests_311_total) AS requests_311_total
        FROM portfolio
        GROUP BY address_building
    )
    SELECT
        (SELECT count(*) FROM portfolio)::integer,
        (SELECT coalesce(sum(units_res), 0) FROM portfolio)::integer,
        (SELECT coalesce(sum(permits_total), 0) FROM by_permit_building)::integer,
        coalesce(sum(violations_open), 0)::integer,
        coalesce(sum(violations_total), 0)::integer,
        coalesce(sum(requests_311_total), 0)::integer
    FROM by_address;
$$ LANGUAGE SQL;
