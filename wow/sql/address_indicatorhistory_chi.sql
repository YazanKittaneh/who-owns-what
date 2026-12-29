WITH building_history AS (
    -- Parcels in one building repeat its counts, so keep one row per building.
    -- Reading building_key through to_jsonb keeps this working on a database
    -- built before that column existed.
    SELECT
        h.*,
        left(h.pin, 10) AS permit_building,
        coalesce(to_jsonb(p) ->> 'building_key', h.pin) AS address_building
    FROM wow_indicatorhistory_monthly AS h
    LEFT JOIN wow_parcels AS p USING (pin)
    WHERE h.pin = ANY(
        SELECT unnest(pins)
        FROM wow_portfolios
        WHERE %(pin)s = ANY(pins)
    )
),
history AS (
    SELECT
        month,
        sum(permits_total)::int AS permits_total,
        sum(violations_total)::int AS violations_total,
        sum(violations_open)::int AS violations_open,
        sum(service_requests_total)::int AS service_requests_total
    FROM (
        SELECT
            month,
            max(permits_total) AS permits_total,
            0 AS violations_total,
            0 AS violations_open,
            0 AS service_requests_total
        FROM building_history
        GROUP BY month, permit_building

        UNION ALL

        SELECT
            month,
            0,
            max(violations_total),
            max(violations_open),
            max(service_requests_total)
        FROM building_history
        GROUP BY month, address_building
    ) AS per_building
    GROUP BY month
),
first_month AS (
    SELECT coalesce(min(month), date_trunc('month', current_date)::date) AS month
    FROM history
),
time_series AS (
    SELECT generate_series(
        (SELECT month FROM first_month),
        date_trunc('month', current_date)::date,
        interval '1 month'
    )::date AS month
)
SELECT
    to_char(ts.month, 'YYYY-MM') AS month,
    coalesce(h.permits_total, 0) AS permits_total,
    coalesce(h.violations_total, 0) AS violations_total,
    coalesce(h.violations_open, 0) AS violations_open,
    coalesce(h.service_requests_total, 0) AS service_requests_total
FROM time_series AS ts
LEFT JOIN history AS h USING (month)
ORDER BY ts.month ASC;
