#!/usr/bin/env python3
"""
Example queries and usage documentation for the CLI.
"""


def show_examples():
    """Show example queries."""
    examples = """
Example Usage:

1. Find executions with high average verification scores:
   ocean db executions --filter "avg_verification_score > 9" --limit 10
   OR: ocean db executions --filter "AVG(vr.score) > 9" --limit 10

2. Find executions for a specific task:
   ocean db executions --filter "t.task_id = 'Task_35'" --limit 5

3. Find executions by agent and environment:
   ocean db executions --filter "at.agent_name = 'shortcut' AND t.code_execution_environment = 'excel'"

4. Find verification results with scores above 9:
   ocean db verifications --filter "vr.score > 9" --limit 20

5. Find benchmark test cases (queries benchmark_test_cases table):
   ocean db tasks --limit 10
   
6. Query user_query field from benchmark_test_cases:
   ocean db tasks --filter "user_query LIKE '%spreadsheet%'" --limit 10

7. Find executions with long duration:
   ocean db executions --filter "t.duration_ms > 30000" --limit 10

8. Find recent executions:
   ocean db executions --filter "t.started_at > NOW() - INTERVAL '7 days'" --limit 20

9. Find executions with multiple conditions (aggregate + non-aggregate):
   ocean db executions --where "t.code_execution_environment = 'excel'" --having "AVG(vr.score) > 8"

10. Export results to JSON (with full agent trace and verification details):
   ocean db executions --filter "AVG(vr.score) > 9" --format json > results.json
   # Note: executions now include a 'verifications' field with full verification details

11. Query executions and access full verification data:
    # Using SDK:
    executions = ocean.executions.query(benchmark_run_id="abc123")
    for exec in executions:
        print(f"Execution {exec['trace_id']} has {len(exec['verifications'])} verifications")
        for ver in exec['verifications']:
            print(f"  - Score: {ver['score']}, Type: {ver['verification_type']}")

12. Full verification details include verifier agent traces when available:
    # Each verification in exec['verifications'] contains:
    # - verification_id, score, type, reason
    # - verification timestamps and duration
    # - verifier_agent_trace (if a verifier agent was used)

15. Get CSV output:
    ocean db verifications --filter "vr.score > 8" --format csv > verifications.csv

16. Execute raw SQL queries (supports any PostgreSQL syntax including JSONB):
    ocean db raw "SELECT t.id, at.langgraph_trace->'runs'->0->'metadata'->>'client_id' as client_id FROM executions t, unnest(t.agent_trace_ids) AS trace_id JOIN agent_traces at ON at.id = trace_id WHERE t.code_execution_environment = 'excel' LIMIT 5"
    
17. Complex JSONB queries:
    ocean db raw "SELECT t.*, at.langgraph_trace->'metadata' as metadata FROM executions t, unnest(t.agent_trace_ids) AS trace_id JOIN agent_traces at ON at.id = trace_id WHERE at.langgraph_trace @> '{\"source\": \"langsmith\"}' LIMIT 10"

18. Export raw query results to JSON:
    ocean db raw "SELECT * FROM executions WHERE source = 'user' LIMIT 100" --format json > user_traces.json

Available table aliases in filter conditions:
- t: executions table
- at: agent_traces table
- vr: verification_results table
- benchmark_test_cases: benchmark_test_cases table (for tasks query)

Common columns for filtering:
NON-AGGREGATE (use in --filter or --where):
- t.task_id, t.benchmark_run_id, t.duration_ms, t.code_execution_environment
- at.agent_name, at.model
- vr.score, vr.type, vr.verification_id

AGGREGATE (use in --filter or --having):
- AVG(vr.score), COUNT(vr.verification_id), MIN(vr.score), MAX(vr.score)
- avg_verification_score, verification_count, min_verification_score, max_verification_score

Advanced Usage:
- Use --filter for simple conditions (automatically determines WHERE vs HAVING)
- Use --where and --having separately for complex queries with both types of conditions
- Combine multiple conditions with AND, OR, parentheses

JSON Output Features:
- When using --format json, the CLI provides enriched data including:
  * Full agent trace content (complete conversation history, tools, model info)
  * Complete verification details with verifier agent traces (NEW: full verifications in 'verifications' field)
  * All metadata and timing information
- executions.query() now returns full verification details for each execution
- Perfect for detailed analysis and processing with tools like jq
    """
    print(examples)
