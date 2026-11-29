ALTER TABLE contract_appendices ADD COLUMN IF NOT EXISTS field_name VARCHAR(64);
ALTER TABLE contract_appendices ADD COLUMN IF NOT EXISTS before_value NUMERIC(18, 2);
ALTER TABLE contract_appendices ADD COLUMN IF NOT EXISTS after_value NUMERIC(18, 2);
