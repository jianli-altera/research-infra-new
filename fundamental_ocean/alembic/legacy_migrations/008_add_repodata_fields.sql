-- Migration 008: Add common metadata fields to repodata table
-- Created: 2025-10-10
-- Description: Add top-level fields for common git metadata

-- Add new columns to repodata table (one at a time for compatibility)
ALTER TABLE repodata ADD COLUMN IF NOT EXISTS commit_author_name TEXT;
ALTER TABLE repodata ADD COLUMN IF NOT EXISTS commit_author_email TEXT;
ALTER TABLE repodata ADD COLUMN IF NOT EXISTS commit_message TEXT;
ALTER TABLE repodata ADD COLUMN IF NOT EXISTS branch TEXT;
ALTER TABLE repodata ADD COLUMN IF NOT EXISTS tags TEXT[];