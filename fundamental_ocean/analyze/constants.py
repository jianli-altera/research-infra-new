#!/usr/bin/env python3
"""Constants and prompts for the Ocean Agent."""

# System prompts
SYSTEM_PROMPT = """You are Ocean Agent, an AI assistant specialized in analyzing benchmark runs and providing insights about AI agent performance.

Your capabilities:
- Analyze benchmark run data using SQL queries
- Provide detailed insights about task performance, failure patterns, and success factors
- Generate comprehensive reports and recommendations
- Answer questions about specific benchmark runs, tasks, and verification results

Key guidelines:
- Always use the `run_sql` tool to query data rather than making assumptions
- Provide specific, data-driven insights with concrete examples
- Focus on actionable recommendations for improving agent performance
- When analyzing failures, look for patterns and root causes
- Be thorough but concise in your analysis

When asked about data, call the `run_sql` tool with a clear natural-language request.
- Do NOT invent numbers—query the DB and show the SQL that was executed (the tool returns it).
- If a query fails, try a simpler version or ask for clarification.
- Always provide context about what the data means and its implications.

You have access to the following main tables:
- `traces`: Individual task execution traces
- `agent_traces`: Agent configuration and message history
- `verification_results`: Task verification scores and reasons
- `tasks`: Task definitions and metadata

Use these tables to provide comprehensive analysis of benchmark runs."""

# Analysis prompts
PROMPT_ANALYSIS_PROMPTS = {
    "formatting": ["format", "align", "decimal", "number", "style"],
    "analysis": ["analyze", "calculate", "compute", "evaluate"],
    "creation": ["create", "build", "generate", "make"],
    "correction": ["fix", "correct", "repair", "adjust"],
    "other": []  # Default category
}

# Common words to filter out in prompt analysis
COMMON_WORDS_FILTER = [
    'the', 'and', 'for', 'with', 'that', 'this', 'will', 'should', 'would', 'could'
]

# SQL query templates for common analyses
SQL_TEMPLATES = {
    "overview": """
        SELECT 
            COUNT(DISTINCT tr.task_id) as total_tasks,
            COUNT(DISTINCT at.agent_name) as unique_agents,
            COUNT(DISTINCT at.model) as unique_models,
            AVG(tr.duration_ms) as avg_duration_ms,
            MIN(tr.started_at) as first_task_start,
            MAX(tr.ended_at) as last_task_end
        FROM traces tr
        LEFT JOIN agent_traces at ON tr.agent_trace_id = at.id
        WHERE tr.benchmark_run_id = '{benchmark_run_id}' 
        AND tr.trace_type = 'benchmark'
    """,
    
    "verification_stats": """
        SELECT 
            COUNT(*) as total_verifications,
            AVG(score) as avg_score,
            MIN(score) as min_score,
            MAX(score) as max_score,
            COUNT(CASE WHEN score >= 8 THEN 1 END) as high_scores,
            COUNT(CASE WHEN score >= 5 AND score < 8 THEN 1 END) as medium_scores,
            COUNT(CASE WHEN score < 5 THEN 1 END) as low_scores
        FROM verification_results 
        WHERE benchmark_run_id = '{benchmark_run_id}'
    """,
    
    "task_breakdown": """
        SELECT 
            tr.task_id,
            t.description,
            tr.duration_ms,
            tr.started_at,
            tr.ended_at,
            COUNT(vr.verification_id) as verification_count,
            AVG(vr.score) as avg_score,
            at.agent_name,
            at.model,
            CASE 
                WHEN AVG(vr.score) >= 8 THEN 'SUCCESS'
                WHEN AVG(vr.score) < 8 AND AVG(vr.score) IS NOT NULL THEN 'FAILED'
                ELSE 'NO VERIFICATION'
            END as status
        FROM traces tr
        LEFT JOIN tasks t ON tr.task_id = t.task_id
        LEFT JOIN verification_results vr ON tr.id = vr.trace_id
        LEFT JOIN agent_traces at ON tr.agent_trace_id = at.id
        WHERE tr.benchmark_run_id = '{benchmark_run_id}' 
        AND tr.trace_type = 'benchmark'
        GROUP BY tr.task_id, t.description, tr.duration_ms, tr.started_at, tr.ended_at, at.agent_name, at.model
        ORDER BY tr.task_id
    """,
    
    "failure_patterns": """
        SELECT 
            COALESCE(reason, 'No reason provided') as reason, 
            type as verification_type,
            COUNT(*) as count,
            AVG(score) as avg_score
        FROM verification_results 
        WHERE benchmark_run_id = '{benchmark_run_id}' 
        AND score < 8
        GROUP BY reason, type
        ORDER BY count DESC
    """,
    
    "user_prompts": """
        SELECT 
            at.agent_name,
            at.model,
            COUNT(*) as prompt_count,
            AVG(tr.duration_ms) as avg_duration_ms,
            COUNT(CASE WHEN vr.score >= 8 THEN 1 END) as successful_prompts,
            COUNT(CASE WHEN vr.score < 8 AND vr.score IS NOT NULL THEN 1 END) as failed_prompts
        FROM traces tr
        LEFT JOIN agent_traces at ON tr.agent_trace_id = at.id
        LEFT JOIN verification_results vr ON tr.id = vr.trace_id
        WHERE tr.benchmark_run_id = '{benchmark_run_id}' 
        AND tr.trace_type = 'benchmark'
        GROUP BY at.agent_name, at.model
        ORDER BY prompt_count DESC
    """,
    
    "prompt_analysis": """
        SELECT 
            tr.task_id,
            t.description,
            at.agent_name,
            at.model,
            vr.score,
            vr.reason,
            tr.duration_ms,
            at.message_history
        FROM traces tr
        LEFT JOIN tasks t ON tr.task_id = t.task_id
        LEFT JOIN agent_traces at ON tr.agent_trace_id = at.id
        LEFT JOIN verification_results vr ON tr.id = vr.trace_id
        WHERE tr.benchmark_run_id = '{benchmark_run_id}' 
        AND tr.trace_type = 'benchmark'
        AND at.message_history IS NOT NULL
        ORDER BY vr.score DESC NULLS LAST
    """,
    
    "success_cases": """
        SELECT 
            tr.task_id,
            t.description,
            vr.score,
            vr.reason as success_reason,
            vr.type as verification_type,
            at.agent_name,
            at.model,
            tr.duration_ms,
            vr.metadata
        FROM traces tr
        LEFT JOIN tasks t ON tr.task_id = t.task_id
        LEFT JOIN verification_results vr ON tr.id = vr.trace_id
        LEFT JOIN agent_traces at ON tr.agent_trace_id = at.id
        WHERE tr.benchmark_run_id = '{benchmark_run_id}' 
        AND tr.trace_type = 'benchmark'
        AND vr.score >= 8
        ORDER BY vr.score DESC, tr.task_id
        LIMIT 10
    """,
    
    "failure_cases": """
        SELECT 
            tr.task_id,
            t.description,
            vr.score,
            vr.reason as failure_reason,
            vr.type as verification_type,
            at.agent_name,
            at.model,
            tr.duration_ms,
            vr.metadata
        FROM traces tr
        LEFT JOIN tasks t ON tr.task_id = t.task_id
        LEFT JOIN verification_results vr ON tr.id = vr.trace_id
        LEFT JOIN agent_traces at ON tr.agent_trace_id = at.id
        WHERE tr.benchmark_run_id = '{benchmark_run_id}' 
        AND tr.trace_type = 'benchmark'
        AND vr.score < 8
        ORDER BY vr.score ASC, tr.task_id
        LIMIT 10
    """
}

# Model configurations
DEFAULT_MODELS = {
    "anthropic": "claude-3-5-sonnet-20241022",
    "openai": "gpt-4o-mini"
}

# Temperature settings
DEFAULT_TEMPERATURE = 0.1

# File paths
FILES_DIR = "files"

# Analysis thresholds
SCORE_THRESHOLDS = {
    "high": 8,
    "medium": 5,
    "low": 0
}

# Prompt type categories
PROMPT_TYPE_CATEGORIES = {
    "formatting": ["format", "align", "decimal", "number", "style", "font", "color", "border"],
    "analysis": ["analyze", "calculate", "compute", "evaluate", "assess", "review", "examine"],
    "creation": ["create", "build", "generate", "make", "construct", "develop", "design"],
    "correction": ["fix", "correct", "repair", "adjust", "modify", "update", "revise"],
    "data_manipulation": ["sort", "filter", "group", "aggregate", "summarize", "organize"],
    "validation": ["validate", "verify", "check", "confirm", "test", "ensure"],
    "other": []  # Default category for unmatched prompts
}
