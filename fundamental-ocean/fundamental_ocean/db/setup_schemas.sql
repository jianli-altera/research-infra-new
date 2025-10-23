-- Database Schema Setup for Development Isolation
--
-- This script creates separate PostgreSQL schemas for development and production:
-- - 'dev' schema: For local development and testing
-- - 'public' schema: For production (already exists by default)
--
-- Schema-based isolation provides:
-- 1. Safe local development without affecting production data
-- 2. Same database instance (simplified connection management)
-- 3. Schema-level permissions and access control
-- 4. Clear separation via search_path configuration

-- Create development schema if it doesn't exist
CREATE SCHEMA IF NOT EXISTS dev;

-- Grant permissions to postgres user (adjust as needed for your setup)
GRANT ALL ON SCHEMA dev TO postgres;
GRANT ALL ON ALL TABLES IN SCHEMA dev TO postgres;
GRANT ALL ON ALL SEQUENCES IN SCHEMA dev TO postgres;

-- Set default privileges for future tables
ALTER DEFAULT PRIVILEGES IN SCHEMA dev GRANT ALL ON TABLES TO postgres;
ALTER DEFAULT PRIVILEGES IN SCHEMA dev GRANT ALL ON SEQUENCES TO postgres;

-- The 'public' schema is the default production schema and already exists
-- No need to create it explicitly

-- Note: After running this, you need to run Alembic migrations
-- for each schema separately:
--
-- For dev:
--   ENV=dev alembic upgrade head
--
-- For production:
--   ENV=prod alembic upgrade head
