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
   ocean verifications --filter "vr.score > 9" --limit 20

5. Find benchmark test cases (queries benchmark_test_cases table):
   ocean tasks --limit 10
   
6. Query user_query field from benchmark_test_cases:
   ocean tasks --filter "user_query LIKE '%spreadsheet%'" --limit 10

7. Find executions with long duration:
   ocean db executions --filter "t.duration_ms > 30000" --limit 10

8. Find recent executions:
   ocean db executions --filter "t.started_at > NOW() - INTERVAL '7 days'" --limit 20

9. Find executions with multiple conditions (aggregate + non-aggregate):
   ocean db executions --where "t.code_execution_environment = 'excel'" --having "AVG(vr.score) > 8"

10. Export results to JSON (with full agent trace and verification details):
   ocean db executions --filter "AVG(vr.score) > 9" --format json > results.json

11. Export to JSON without verification traces (lighter output):
    ocean db executions --filter "avg_verification_score > 7" --format json --exclude verifications > results_light.json

12. Export to JSON excluding only verifier agent traces (keep verification scores but remove conversation history):
    ocean db executions --filter "t.task_id = 'Task_35'" --format json --exclude verifications.verifier_agent_trace > results_medium.json

13. Export to JSON excluding agent message history but keeping other agent info:
    ocean db executions --filter "t.task_id = 'Task_35'" --format json --exclude agent_trace.message_history > results_no_messages.json

14. Export to JSON with only basic data (exclude both agent traces and verifications):
    ocean db executions --filter "t.task_id = 'Task_35'" --format json --exclude verifications agent_trace > results_basic.json

15. Get CSV output:
    ocean verifications --filter "vr.score > 8" --format csv > verifications.csv

16. Execute raw SQL queries (supports any PostgreSQL syntax including JSONB):
    ocean db raw "SELECT t.id, at.langgraph_trace->'runs'->0->'metadata'->>'client_id' as client_id FROM traces t JOIN agent_traces at ON t.agent_trace_id = at.id WHERE t.code_execution_environment = 'excel' LIMIT 5"
    
17. Complex JSONB queries:
    ocean db raw "SELECT t.*, at.langgraph_trace->'metadata' as metadata FROM traces t JOIN agent_traces at ON t.agent_trace_id = at.id WHERE at.langgraph_trace @> '{\"source\": \"langsmith\"}' LIMIT 10"

18. Export raw query results to JSON:
    ocean db raw "SELECT * FROM traces WHERE source = 'user' LIMIT 100" --format json > user_traces.json

19. Use the flexible alias system for common queries:
    ocean db alias client-id client_id=b8221680_run_20250929_065412_2
    
    # Pattern matching with LIKE operator:
    ocean db alias client-id client_id=%run_20250929% operator=LIKE
    ocean db alias client-pattern pattern=run_20250929 limit=50
    
    # Benchmark run ID search (now returns full agent_trace and verification scores):
    ocean db alias benchmark-run-id 1d609651_longcut_20251001_181620
    ocean db alias benchmark-run-id 1d609651_longcut_20251001_181620 --format json  # Now includes full verification details!
    ocean db alias benchmark-run-id benchmark_run_id=%longcut% operator=LIKE
    
    # Generic field search with any operator:
    ocean db alias search field=t.benchmark_run_id value=longcut-benchmark operator==
    ocean db alias search field=t.duration_ms value=30000 operator=>
    ocean db alias search field=at.agent_name value=%shortcut% operator=LIKE

20. List all available aliases:
    ocean db alias --list

21. Show an alias query without executing:
    ocean db alias --show client-id

Available table aliases in filter conditions:
- t: traces table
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
  * Complete verification details with verifier agent traces
  * All metadata and timing information
- Alias and raw queries that return trace data are automatically enriched with full verification details
- Perfect for detailed analysis and processing with tools like jq

Field Exclusion:
- Use --exclude to remove specific fields from JSON output
- Supports nested field exclusion with dot notation (e.g., 'verifications.verifier_agent_trace')
- Top-level exclusions: 'verifications', 'agent_trace', 'verification_ids'
- Nested exclusions: 'verifications.verifier_agent_trace', 'agent_trace.message_history'
- Multiple fields: --exclude verifications agent_trace
- Mixed exclusions: --exclude agent_trace.message_history verifications.verifier_agent_trace
- Useful for fine-grained control over output size and content
    """
    print(examples)
