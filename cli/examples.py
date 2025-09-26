#!/usr/bin/env python3
"""
Example queries and usage documentation for the CLI.
"""


def show_examples():
    """Show example queries."""
    examples = """
Example Usage:

1. Find executions with high average verification scores:
   python -m cli executions --filter "avg_verification_score > 9" --limit 10
   OR: python -m cli executions --filter "AVG(vr.score) > 9" --limit 10

2. Find executions for a specific task:
   python -m cli executions --filter "t.task_id = 'Task_35'" --limit 5

3. Find executions by agent and environment:
   python -m cli executions --filter "at.agent_name = 'shortcut' AND t.code_execution_environment = 'excel'"

4. Find verification results with scores above 9:
   python -m cli verifications --filter "vr.score > 9" --limit 20

5. Find tasks with high average scores:
   python -m cli tasks --filter "AVG(vr.score) > 8" --limit 10

6. Find executions with long duration:
   python -m cli executions --filter "t.duration_ms > 30000" --limit 10

7. Find recent executions:
   python -m cli executions --filter "t.started_at > NOW() - INTERVAL '7 days'" --limit 20

8. Find executions with multiple conditions (aggregate + non-aggregate):
   python -m cli executions --where "t.code_execution_environment = 'excel'" --having "AVG(vr.score) > 8"

9. Export results to JSON (with full agent trace and verification details):
   python -m cli executions --filter "AVG(vr.score) > 9" --format json > results.json

10. Export to JSON without verification traces (lighter output):
    python -m cli executions --filter "avg_verification_score > 7" --format json --exclude verifications > results_light.json

11. Export to JSON excluding only verifier agent traces (keep verification scores but remove conversation history):
    python -m cli executions --filter "t.task_id = 'Task_35'" --format json --exclude verifications.verifier_agent_trace > results_medium.json

12. Export to JSON excluding agent message history but keeping other agent info:
    python -m cli executions --filter "t.task_id = 'Task_35'" --format json --exclude agent_trace.message_history > results_no_messages.json

13. Export to JSON with only basic data (exclude both agent traces and verifications):
    python -m cli executions --filter "t.task_id = 'Task_35'" --format json --exclude verifications agent_trace > results_basic.json

14. Get CSV output:
    python -m cli verifications --filter "vr.score > 8" --format csv > verifications.csv

Available table aliases in filter conditions:
- t: traces table
- at: agent_traces table  
- vr: verification_results table
- tasks: tasks table (for tasks query)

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
