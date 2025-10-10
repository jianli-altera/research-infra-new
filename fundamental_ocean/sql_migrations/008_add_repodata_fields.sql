-- Migration 008: Add common metadata fields to repodata table
-- Created: 2025-10-10
-- Description: Add top-level fields for common git metadata

-- Add new columns to repodata table
ALTER TABLE repodata
ADD COLUMN IF NOT EXISTS commit_author_name TEXT,
ADD COLUMN IF NOT EXISTS commit_author_email TEXT,
ADD COLUMN IF NOT EXISTS commit_message TEXT,
ADD COLUMN IF NOT EXISTS branch TEXT,
ADD COLUMN IF NOT EXISTS tags TEXT[];

-- Create indexes for commonly queried fields
CREATE INDEX IF NOT EXISTS idx_repodata_branch ON repodata(branch);
CREATE INDEX IF NOT EXISTS idx_repodata_commit_author_name ON repodata(commit_author_name);

-- Add comments to describe the new columns
COMMENT ON COLUMN repodata.commit_author_name IS 'Name of the commit author';
COMMENT ON COLUMN repodata.commit_author_email IS 'Email of the commit author';
COMMENT ON COLUMN repodata.commit_message IS 'Full commit message';
COMMENT ON COLUMN repodata.branch IS 'Branch where this commit exists (not the base/target branch for merges)';
COMMENT ON COLUMN repodata.tags IS 'Array of tags associated with this commit';
