CREATE TABLE IF NOT EXISTS ihs_indicators (
    indicator_slug text,
    indicator_title text,
    property_type text,
    area_slug text,
    geography_name text,
    year text,
    value numeric,
    is_percentage boolean
);

CREATE INDEX IF NOT EXISTS ihs_indicators_indicator_slug_idx ON ihs_indicators (indicator_slug);
CREATE INDEX IF NOT EXISTS ihs_indicators_geography_name_idx ON ihs_indicators (geography_name);
CREATE INDEX IF NOT EXISTS ihs_indicators_year_idx ON ihs_indicators (year);
CREATE INDEX IF NOT EXISTS ihs_indicators_geography_name_year_idx ON ihs_indicators (geography_name, year);
