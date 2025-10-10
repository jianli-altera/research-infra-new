-- Migration 000: Create migration tracking table
-- Created: 2025-09-29
-- Description: Create table to track which migrations have been applied

-- Create migration tracking table
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    filename TEXT NOT NULL,
    description TEXT,
    applied_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    checksum TEXT  -- For integrity checking
);
