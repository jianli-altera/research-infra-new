-- Migration 009: Add indexes to repodata fields
-- Created: 2025-10-10
-- Description: Create indexes for commonly queried repodata fields

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_repodata_branch ON repodata(branch);
CREATE INDEX IF NOT EXISTS idx_repodata_commit_author_name ON repodata(commit_author_name);
