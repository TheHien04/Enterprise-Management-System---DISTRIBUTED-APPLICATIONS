ALTER TABLE quote_requests
    ADD COLUMN IF NOT EXISTS package_count INTEGER NULL
        CHECK (package_count IS NULL OR package_count BETWEEN 1 AND 100000),
    ADD COLUMN IF NOT EXISTS gross_weight_kg NUMERIC(10, 3) NULL
        CHECK (gross_weight_kg IS NULL OR gross_weight_kg > 0),
    ADD COLUMN IF NOT EXISTS volume_cbm NUMERIC(10, 3) NULL
        CHECK (volume_cbm IS NULL OR volume_cbm > 0),
    ADD COLUMN IF NOT EXISTS dangerous_goods_status VARCHAR(8) NOT NULL DEFAULT 'UNKNOWN'
        CHECK (dangerous_goods_status IN ('YES', 'NO', 'UNKNOWN')),
    ADD COLUMN IF NOT EXISTS special_handling_instructions VARCHAR(1000) NULL;
