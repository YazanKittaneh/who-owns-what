CREATE TABLE IF NOT EXISTS chi_recorder_documents (
    pin text,
    document_number text,
    document_type text,
    recorded_date text,
    execution_date text,
    consideration_amount numeric,
    street text,
    city text,
    state text,
    zip_code text,
    location text
);

CREATE INDEX IF NOT EXISTS chi_recorder_documents_pin_idx ON chi_recorder_documents (pin);
CREATE INDEX IF NOT EXISTS chi_recorder_documents_document_type_idx ON chi_recorder_documents (document_type);
CREATE INDEX IF NOT EXISTS chi_recorder_documents_recorded_date_idx ON chi_recorder_documents (recorded_date);
