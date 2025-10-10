-- Migration: Add metadata column to benchmark_test_cases table
-- Date: 2025-10-07
-- Description: Adds JSONB metadata column to benchmark_test_cases table if it doesn't exist

-- Check if column exists and add it if not
-- Using a simpler approach that's compatible with the migration runner
ALTER TABLE benchmark_test_cases 
ADD COLUMN IF NOT EXISTS metadata JSONB;

-- Add a comment to describe the column
COMMENT ON COLUMN benchmark_test_cases.metadata IS 'Stores additional metadata including source, original task info, and other properties';