-- Migration 007: Add repodata table
-- Created: 2025-10-08
-- Description: Create repodata table to store repository information

-- First ensure UUID extension is available (safe to call multiple times)
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Create repodata table
CREATE TABLE IF NOT EXISTS repodata (id UUID PRIMARY KEY DEFAULT uuid_generate_v4(), repo_name TEXT NOT NULL, repo_url TEXT NOT NULL, repo_commit TEXT NOT NULL, repo_commit_timestamp TIMESTAMP WITH TIME ZONE NOT NULL, metadata JSONB, created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(), updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(), UNIQUE(repo_name, repo_commit));

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_repodata_repo_name ON repodata(repo_name);

CREATE INDEX IF NOT EXISTS idx_repodata_repo_commit ON repodata(repo_commit);

CREATE INDEX IF NOT EXISTS idx_repodata_commit_timestamp ON repodata(repo_commit_timestamp);

-- Add comments to describe the table and columns
COMMENT ON TABLE repodata IS 'Stores repository metadata including commit information and timestamps';

COMMENT ON COLUMN repodata.repo_name IS 'Name of the repository';

COMMENT ON COLUMN repodata.repo_url IS 'URL of the repository';

COMMENT ON COLUMN repodata.repo_commit IS 'Git commit hash';

COMMENT ON COLUMN repodata.repo_commit_timestamp IS 'Timestamp of the commit';

COMMENT ON COLUMN repodata.metadata IS 'Additional metadata as JSON (branch info, tags, etc.)';