-- Migration 006: Convert trace_id to trace_ids in execution_analysis table
-- Created: 2025-01-09
-- Description: Convert trace_id column from single string to list of strings to match models.py

-- Step 1: Add new trace_ids column as JSONB to store list of strings
ALTER TABLE execution_analysis ADD COLUMN trace_ids JSONB;

-- Step 2: Migrate existing data from trace_id to trace_ids
-- Convert single trace_id values to single-element arrays
UPDATE execution_analysis
SET trace_ids = CASE
    WHEN trace_id IS NOT NULL THEN jsonb_build_array(trace_id)
    ELSE NULL
END;

-- Step 3: Update constraint to check trace_ids instead of trace_id
-- Drop old constraint if it exists
ALTER TABLE execution_analysis DROP CONSTRAINT IF EXISTS execution_analysis_has_identifier;

-- Add new constraint
ALTER TABLE execution_analysis ADD CONSTRAINT execution_analysis_has_identifier CHECK (
    benchmark_run_id IS NOT NULL OR (trace_ids IS NOT NULL AND jsonb_array_length(trace_ids) > 0)
);

-- Step 4: Drop the old trace_id column
ALTER TABLE execution_analysis DROP COLUMN trace_id;

-- Step 5: Update indexes
-- Drop old index
DROP INDEX IF EXISTS idx_execution_analysis_trace_id;

-- Create new index for trace_ids (using GIN index for JSONB array operations)
CREATE INDEX IF NOT EXISTS idx_execution_analysis_trace_ids ON execution_analysis USING GIN (trace_ids);

-- Step 6: Update comments
COMMENT ON COLUMN execution_analysis.trace_ids IS 'Reference to trace IDs for user executions (stored as JSONB array)';
