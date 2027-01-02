CREATE TABLE IF NOT EXISTS chi_tax_sale_annual (
    tax_sale_year text,
    pin text,
    classification text,
    township_name text,
    sold_at_sale text,
    tax_amount_offered numeric,
    penalty_amount_offered numeric,
    total_tax_and_penalty_amount_offered numeric,
    cost numeric,
    total_amount_paid numeric,
    total_amount_forfeited numeric,
    winning_bid_percent numeric,
    buyer_name text,
    location_1 text
);

CREATE TABLE IF NOT EXISTS chi_tax_sale_scavenger (
    tax_sale_year text,
    pin text,
    from_year text,
    to_year text,
    total_amount_paid numeric,
    sold_at_sale text,
    vol text,
    township_name text,
    buyer_number text,
    buyer_name text,
    location_1 text
);

CREATE INDEX IF NOT EXISTS chi_tax_sale_annual_pin_idx ON chi_tax_sale_annual (pin);
CREATE INDEX IF NOT EXISTS chi_tax_sale_scavenger_pin_idx ON chi_tax_sale_scavenger (pin);
CREATE INDEX IF NOT EXISTS chi_tax_sale_annual_tax_sale_year_idx ON chi_tax_sale_annual (tax_sale_year);
CREATE INDEX IF NOT EXISTS chi_tax_sale_scavenger_tax_sale_year_idx ON chi_tax_sale_scavenger (tax_sale_year);
