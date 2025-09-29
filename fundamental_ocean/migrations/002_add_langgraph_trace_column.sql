-- Migration 002: Add langgraph_trace column to agent_traces
-- Created: 2025-09-29
-- Description: Add langgraph_trace JSONB column to store full LangSmith/LangGraph trace data

-- Add langgraph_trace column to agent_traces table if it doesn't exist
ALTER TABLE agent_traces 
ADD COLUMN IF NOT EXISTS langgraph_trace JSONB;

-- Add comment for documentation
COMMENT ON COLUMN agent_traces.langgraph_trace IS 'Full LangSmith/LangGraph trace data for user execution traces';
