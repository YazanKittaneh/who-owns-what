CREATE TABLE IF NOT EXISTS bor_search_results (
    address text,
    pin text,
    year text,
    prop_no text,
    trunk_no text,
    seq_no text,
    result_id text,
    searched_at timestamp DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS bor_search_results_pin_idx ON bor_search_results (pin);
CREATE INDEX IF NOT EXISTS bor_search_results_year_idx ON bor_search_results (year);
CREATE INDEX IF NOT EXISTS bor_search_results_address_idx ON bor_search_results (address);
