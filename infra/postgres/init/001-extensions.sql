-- Runs once, when the database volume is first created.
-- The postgis/postgis image already enables PostGIS in the default database;
-- this makes the dependency explicit and idempotent.
CREATE EXTENSION IF NOT EXISTS postgis;
