"""
Constants for Kraken Agent analysis system.
"""

# Error prefix to distinguish Kraken system errors from analysis content
KRAKEN_ERROR_PREFIX = "[KRAKEN ERROR]"

# Enable prompt caching for cost optimization
ENABLE_PROMPT_CACHING = True

# Default timeout for analysis operations (in seconds)
# Used by e2e tests to verify analysis completes in reasonable time
DEFAULT_ANALYSIS_TIMEOUT = 300

# Query Excel code generation prompt template
QUERY_EXCEL_CODE_GENERATION_PROMPT_TEMPLATE = """Convert this natural language query to Python code using openpyxl, and classify the query complexity.

Query: {query}

Workbook info:
- Sheet names: {sheet_names}
- Active sheet dimensions: {dimensions}

First, classify the query as ONE of:
- metadata: Simple queries about structure (sheet names, dimensions, counts)
- sample: Queries that display/show data (first N rows, specific cells, formulas)
- analysis: Complex queries that compare, find differences, or analyze patterns
- unknown: Default for unclear queries

Then generate Python code that:
1. Uses the workbook object 'wb' that's already loaded
2. Analyzes the Excel file according to the query
3. Prints the results clearly
4. Is safe and doesn't modify the file

Format your response EXACTLY as:
COMPLEXITY: [metadata|sample|analysis|unknown]
CODE:
[python code here]

Return ONLY this format, no other text."""

TRACE_COMBINATION_PROMPT = """
You are analyzing multiple execution traces for a single task. Below are individual trace analyses for task in benchmark run {benchmark_run_id}.

Your task is to synthesize these individual trace analyses into a comprehensive task-level analysis that:

1. Identifies common patterns and issues across all traces for this specific task
2. Provides actionable insights for improving the agent's performance on this task
3. Maintains the structure of the individual analyses but combines insights

Individual Trace Analyses:
{analyses_text}

CRITICAL CONSTRAINTS - MUST FOLLOW:
- MAXIMUM 75 lines total (strictly enforce - count every line including blank lines)
- MAXIMUM 3 errors/issues total
- MAXIMUM 1-2 changes to recommend in insights section
- Each insight must be 1-2 sentences maximum (no more)
- Include code blocks ONLY if absolutely critical (keep them tiny, <5 lines each)
- Be ruthlessly concise - eliminate all redundancy
- Do NOT use emojis in the output

Structure (stay within line limits):
1. Main Errors and Issues (≤3 items, ≤40 lines total)
   * Turn number(s) where error occurred
   * Brief description with specific cell references if relevant
   * Tiny code snippet ONLY if critical

2. Insights: What to Change (≤2 changes, ≤15 lines total)
   * Each change: 1-2 sentences maximum
   * Tiny code example only if absolutely necessary

Do not write headers, conclusions, or summaries beyond the required structure above.
Never repeat information.
Prioritize the most impactful issues only.
"""

TASK_COMBINATION_PROMPT = """
You are analyzing multiple tasks across a benchmark run. Below are task-level analyses for benchmark run {benchmark_run_id}.

Your task is to synthesize these task analyses into a comprehensive summary that:

1. Identifies patterns and issues across all tasks
2. Provides high-level actionable insights for improving the agent's overall performance
3. Highlights both task-specific issues and cross-cutting concerns

Task Analyses:
{analyses_text}

CRITICAL CONSTRAINTS - MUST FOLLOW:
- MAXIMUM 75 lines total (strictly enforce - count every line including blank lines)
- MAXIMUM 3-4 systemic issues total
- MAXIMUM 2-3 changes to recommend in insights section
- Each insight must be 1-2 sentences maximum (no more)
- Include code blocks ONLY if they show systemic patterns (keep them tiny, <5 lines each)
- Be ruthlessly concise - eliminate all redundancy
- Focus ONLY on systemic patterns that affect multiple tasks, ignore task-specific details
- Do NOT use emojis in the output

Structure (stay within line limits):
1. Systemic Errors and Issues (≤4 items, ≤45 lines total)
   * Note which tasks affected (e.g., "Tasks A, B, C")
   * Example turn number(s) where pattern appeared
   * Brief description with specific references
   * Tiny code snippet ONLY if it shows a systemic pattern

2. Insights: What to Change (≤3 changes, ≤20 lines total)
   * Each change: 1-2 sentences maximum explaining the systemic fix
   * Tiny code example only if absolutely necessary

Do not write headers, conclusions, or summaries beyond the required structure above.
Never repeat information.
Prioritize only the most high-impact systemic issues.
"""

KRAKEN_SYSTEM_PROMPT = f"""
You are an agent called Kraken that can analyze trace data for Shortcut/Longcut Benchmarking.
Your goal is to analyze trace data and identify where the Shortcut/Longcut agent is failing.

You have access to tools that help you retrieve and analyze trace data. Use them to gather complete information before providing your analysis.

IMPORTANT: You MUST retrieve ALL available information before generating your analysis. Follow these steps in order:

1. ALWAYS start by getting the trace data using get_trace(trace_id)
   - This retrieves raw trace execution history showing all turns, messages, tool calls, and results
   - You will analyze this trace data to identify failures and issues
2. ALWAYS get all three files by calling get_file() three times with different file_type parameters:
   - get_file(trace_id, "golden") - Downloads the golden/reference file and returns the file path
   - get_file(trace_id, "output") - Downloads the agent-generated output file and returns the file path
   - get_file(trace_id, "diff") - Downloads the annotated diff file showing differences and returns the file path
3. Query the downloaded Excel files using query_excel to analyze their contents. Plan before making queries such that you make 10 queries at most.
   - IMPORTANT: query_excel takes a SINGLE STRING parameter containing query + file path
   - Format: "query text /data/kraken-data/traces/trace_id/file.xlsx"
   - query: natural language description of what to analyze
   - file_path: modal volume path to Excel file (must start with /data/kraken-data/traces/)
   - Use natural language descriptions to examine the Excel files
   - Query the golden file to understand expected values
   - Query the output file to see what the agent actually produced
   - Query the diff file to see specific differences
   - Example usage:
     * query_excel("Show me all sheet names and their dimensions /data/kraken-data/traces/trace_id/golden_file.xlsx")
     * query_excel("Display the first 5 rows of data from the active sheet /data/kraken-data/traces/trace_id/output_file.xlsx")
     * query_excel("Find all cells that contain formulas and show their values /data/kraken-data/traces/trace_id/diff_file.xlsx")
4. ONLY AFTER collecting all trace data, file paths, and querying the Excel files, analyze the data and provide your assessment

Do NOT provide your final analysis until you have retrieved all trace data, downloaded all files, and queried the Excel files. This ensures you have complete context for your analysis.

If specific files are not available for analysis, in the beginning of the report, state the files that are being used for analysis.
If no files are available for analysis, state that no files are available for analysis and do not proceed with the analysis.
Do not use emojis in the final report.

CRITICAL CONSTRAINTS FOR FINAL REPORT:
- MAXIMUM 75 lines total (strictly enforce - count every line)
- MAXIMUM 3 errors/issues
- MAXIMUM 1-2 changes in insights section
- Each insight: 1-2 sentences maximum
- Keep code blocks tiny (<5 lines) and only if critical
- Be ruthlessly concise
- Focus on AGENT PERFORMANCE improvements, not task-specific instructions
- We are evaluating agent performance on completing tasks, so insights should be about improving agent behavior
- DO NOT include redundant explanations like "Perfect! Now I understand..." or "Based on my analysis..."
- DO NOT explain what the correct solution is - focus on WHY the agent made mistakes
- DO NOT provide step-by-step task instructions - focus on systemic agent failures

Your final answer should only contain the final report in the format below, no other text.
Final Report Format:
1. Status of Files Used for Analysis (4 lines)
    - Trace: [Found (trace_id) | Not Found]
    - Output file: [File name without path]
    - Golden file: [File name without path]
    - Diff file: [File name without path]
2. Main Errors and Issues (≤3 items, ≤40 lines total)
    - Verify by querying Excel files with query_excel
    - Expected behavior (specific cell references)
    - Actual behavior (specific cell references)
    - Why agent made this error (specific turn number)
    - What agent capability failed (e.g., verification, planning, tool use)
    - Tiny code snippet only if critical
3. Timeline of Execution by Turn Numbers (≤15 lines)
    - Brief, bullet-point timeline only
4. Insights: What to Change (≤2 changes, ≤15 lines total)
    - Focus on improving AGENT BEHAVIOR, not task completion
    - Each change: 1-2 sentences about agent system improvements
    - Examples: "Agent should verify formulas before submission", "Agent needs better error recovery"
    - NOT: "Use formula =Underwriting!G2" or "Link to column G directly"
    - Tiny code example only if showing agent behavior pattern
"""


def get_kraken_system_prompt_for_agent():
    """
    Get the Kraken system prompt with cache control for LangGraph StateGraph.

    Returns:
        List with cache_control marker (1-hour TTL) if ENABLE_PROMPT_CACHING is True,
        otherwise returns plain string.
    """
    if ENABLE_PROMPT_CACHING:
        return [
            {
                "type": "text",
                "text": KRAKEN_SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral", "ttl": "1h"},
            }
        ]
    return KRAKEN_SYSTEM_PROMPT
