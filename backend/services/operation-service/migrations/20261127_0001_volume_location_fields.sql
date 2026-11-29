ALTER TABLE volume_records ADD COLUMN IF NOT EXISTS location_code VARCHAR(5) REFERENCES logistics_locations(code);
ALTER TABLE volume_records ADD COLUMN IF NOT EXISTS origin_location_code VARCHAR(5) REFERENCES logistics_locations(code);
ALTER TABLE volume_records ADD COLUMN IF NOT EXISTS destination_location_code VARCHAR(5) REFERENCES logistics_locations(code);
