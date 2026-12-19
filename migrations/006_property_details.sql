-- Optional manual Supabase migration; auto migration also runs on app startup.
-- Back up first. No data is deleted; existing values stay unchanged.
BEGIN;
ALTER TABLE properties ADD COLUMN IF NOT EXISTS bedrooms INTEGER;
ALTER TABLE properties ADD COLUMN IF NOT EXISTS bathrooms INTEGER;
ALTER TABLE properties ADD COLUMN IF NOT EXISTS living_rooms INTEGER;
ALTER TABLE properties ADD COLUMN IF NOT EXISTS size_m2 FLOAT;
ALTER TABLE properties ADD COLUMN IF NOT EXISTS floors INTEGER;
ALTER TABLE properties ADD COLUMN IF NOT EXISTS floor_number INTEGER;
ALTER TABLE properties ADD COLUMN IF NOT EXISTS land_length_m FLOAT;
ALTER TABLE properties ADD COLUMN IF NOT EXISTS land_width_m FLOAT;
ALTER TABLE properties ADD COLUMN IF NOT EXISTS parking_spaces INTEGER;
ALTER TABLE properties ADD COLUMN IF NOT EXISTS furnishing VARCHAR(20);
ALTER TABLE properties ADD COLUMN IF NOT EXISTS electricity VARCHAR(20);
ALTER TABLE properties ADD COLUMN IF NOT EXISTS water VARCHAR(20);
ALTER TABLE properties ADD COLUMN IF NOT EXISTS availability VARCHAR(20);
ALTER TABLE properties ADD COLUMN IF NOT EXISTS available_from VARCHAR(10);
ALTER TABLE properties ADD COLUMN IF NOT EXISTS rental_deposit FLOAT;
ALTER TABLE properties ADD COLUMN IF NOT EXISTS street_name VARCHAR(120);
ALTER TABLE properties ADD COLUMN IF NOT EXISTS nearby_landmarks VARCHAR(500);
ALTER TABLE properties ADD COLUMN IF NOT EXISTS location_verified_at VARCHAR(19);
COMMIT;
