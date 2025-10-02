#!/usr/bin/env python3
"""
Ocean Agent - LangGraph-based agent for analyzing benchmark runs.

Key fixes vs prior version:
- Proper tool binding to the model (so tool calls actually fire).
- Safe default Postgres client when `ocean_db` isn't provided.
- Reliable "initial summary" generation on the first chat for a run id.
- Small robustness improvements in SQL fence stripping and state handling.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from typing import Dict, List, Any, Optional, TypedDict, Annotated

import psycopg2
import psycopg2.extras

# --- Optional import of fundamental_ocean config ---
def _get_db_url_fallback() -> Optional[str]:
    try:
        from fundamental_ocean.config import get_database_url  # type: ignore
        return get_database_url()
    except Exception:
        return os.getenv("DATABASE_URL")

DB_URL = _get_db_url_fallback()

# --- LangChain / LangGraph ---
from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from langchain_core.tools import tool
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from langgraph.graph.message import add_messages
from langgraph.checkpoint.memory import MemorySaver


# ---------- Minimal DB wrapper ----------

class PostgresDB:
    """Very small helper that exposes execute_raw_query(sql) -> List[Dict]."""

    def __init__(self, dsn: Optional[str]):
        if not dsn:
            raise RuntimeError(
                "No DATABASE_URL available. Set DATABASE_URL or install fundamental_ocean."
            )
        self._dsn = dsn

    def execute_raw_query(self, sql: str) -> List[Dict[str, Any]]:
        with psycopg2.connect(self._dsn) as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
                cur.execute(sql)
                if cur.description is None:
                    # Non-SELECT; return effect info
                    return [{"rowcount": cur.rowcount}]
                rows = cur.fetchall()
                return [dict(r) for r in rows]


# ---------- LangGraph state ----------

class AgentState(TypedDict):
    """State for the Ocean Agent."""
    messages: Annotated[List[BaseMessage], add_messages]
    benchmark_run_id: Optional[str]
    benchmark_data: Optional[Dict[str, Any]]
    system_context: Optional[str]
    is_initial_message: Optional[bool]


# ---------- The Agent ----------

class OceanAgent:
    """LangGraph-based agent for analyzing benchmark runs."""

    def __init__(
        self,
        model_name: str = "gpt-4o-mini",
        temperature: float = 0.1,
        use_anthropic: bool = True,
        ocean_db: Optional[PostgresDB] = None,
        benchmark_run_id: Optional[str] = None,
    ):
        """
        Args:
            model_name: OpenAI model name if use_anthropic=False
            temperature: decoding temperature
            use_anthropic: use Claude 3.5 Sonnet when True; otherwise OpenAI
            ocean_db: optional DB client; if None a Postgres client is created from env
            benchmark_run_id: optional benchmark run ID to generate initial summary for
        """
        # Models
        if use_anthropic:
            llm = ChatAnthropic(model="claude-3-5-sonnet-20241022", temperature=temperature)
            sql_llm = ChatAnthropic(model="claude-3-5-sonnet-20241022", temperature=0.0)
        else:
            llm = ChatOpenAI(model=model_name, temperature=temperature)
            sql_llm = ChatOpenAI(model=model_name, temperature=0.0)

        # DB
        self.ocean_db = ocean_db or PostgresDB(DB_URL)

        # Files & time
        self.files_dir = os.path.join(os.path.dirname(__file__), "files")
        os.makedirs(self.files_dir, exist_ok=True)
        self.current_datetime = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Tools
        self.run_sql_tool = self._make_run_sql_tool()
        self.model = llm.bind_tools([self.run_sql_tool])  # << important
        self.sql_model = sql_llm

        # Graph
        self.graph = self._build_graph()
        
        # Generate initial summary if benchmark_run_id is provided
        self.initial_summary = None
        if benchmark_run_id:
            self.initial_summary = self._generate_initial_summary(benchmark_run_id)
            self._mark_seen(benchmark_run_id)

    # --------- Tool factory (captures self safely) ---------

    def _make_run_sql_tool(self):
        @tool("run_sql")
        def _run_sql(natural_language_query: str) -> str:
            """
            Run a SQL query against the Ocean database using natural language.
            Returns a JSON string with results and diagnostics.
            
            Example queries for benchmark analysis:
            
            1. Overview statistics:
            SELECT 
                COUNT(DISTINCT tr.task_id) as total_tasks,
                COUNT(DISTINCT at.agent_name) as unique_agents,
                COUNT(DISTINCT at.model) as unique_models,
                AVG(tr.duration_ms) as avg_duration_ms,
                MIN(tr.started_at) as first_task_start,
                MAX(tr.ended_at) as last_task_end
            FROM traces tr
            LEFT JOIN agent_traces at ON tr.agent_trace_id = at.id
            WHERE tr.benchmark_run_id = 'benchmark_run_id' 
            AND tr.trace_type = 'benchmark'
            
            2. Verification statistics:
            SELECT 
                COUNT(*) as total_verifications,
                AVG(score) as avg_score,
                MIN(score) as min_score,
                MAX(score) as max_score,
                COUNT(CASE WHEN score >= 8 THEN 1 END) as high_scores,
                COUNT(CASE WHEN score >= 5 AND score < 8 THEN 1 END) as medium_scores,
                COUNT(CASE WHEN score < 5 THEN 1 END) as low_scores
            FROM verification_results 
            WHERE benchmark_run_id = 'benchmark_run_id'
            
            3. Task breakdown:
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
            WHERE tr.benchmark_run_id = 'benchmark_run_id' 
            AND tr.trace_type = 'benchmark'
            GROUP BY tr.task_id, t.description, tr.duration_ms, tr.started_at, tr.ended_at, at.agent_name, at.model
            ORDER BY tr.task_id
            
            4. Failure patterns:
            SELECT 
                COALESCE(reason, 'No reason provided') as reason, 
                type as verification_type,
                COUNT(*) as count,
                AVG(score) as avg_score
            FROM verification_results 
            WHERE benchmark_run_id = 'benchmark_run_id' 
            AND score < 8
            GROUP BY reason, type
            ORDER BY count DESC
            """
            return self._execute_sql_with_retry(natural_language_query)
        return _run_sql

    # --------- Graph wiring ---------

    def _build_graph(self) -> StateGraph:
        tools = [self.run_sql_tool]
        tool_node = ToolNode(tools)

        workflow = StateGraph(AgentState)
        workflow.add_node("agent", self._call_model)
        workflow.add_node("tools", tool_node)

        workflow.set_entry_point("agent")
        workflow.add_conditional_edges(
            "agent",
            self._should_continue,
            {"continue": "tools", "end": END},
        )
        workflow.add_edge("tools", "agent")

        return workflow.compile(checkpointer=MemorySaver())

    def _call_model(self, state: AgentState) -> AgentState:
        """Call the chat model, always injecting system context if present."""
        messages = list(state["messages"])
        system_ctx = state.get("system_context")
        if system_ctx:
            if not messages or not isinstance(messages[0], SystemMessage):
                messages = [SystemMessage(content=system_ctx)] + messages

        response: AIMessage = self.model.invoke(messages)
        return {"messages": [response]}

    def _should_continue(self, state: AgentState) -> str:
        """If the last message requested tools, continue to the tool node."""
        last = state["messages"][-1]
        # LangChain models put any tool calls into `tool_calls` / `additional_kwargs`.
        has_calls = getattr(last, "tool_calls", None) or getattr(
            getattr(last, "additional_kwargs", {}), "get", lambda *_: None
        )("tool_calls")
        return "continue" if has_calls else "end"

    # --------- Schema prompt (for SQL generation) ---------

    database_schema = """
    +----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| table_schema   | table_name                     |   col_pos | column_name                      | data_type                   | is_nullable   |   character_maximum_length |   numeric_precision |   numeric_scale |
+================+================================+===========+==================================+=============================+===============+============================+=====================+=================+
| public         | agent_traces                   |         1 | id                               | uuid                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | agent_traces                   |         2 | trace_id                         | text                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | agent_traces                   |         3 | message_history                  | jsonb                       | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | agent_traces                   |         4 | tools                            | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | agent_traces                   |         5 | model                            | text                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | agent_traces                   |         6 | created_at                       | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | agent_traces                   |         7 | agent_name                       | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | agent_traces                   |         8 | langgraph_trace                  | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |         1 | item_id                          | uuid                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |         2 | environment                      | character varying           | NO            |                        100 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |         3 | tester_name                      | character varying           | NO            |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |         4 | created_at                       | timestamp without time zone | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |         5 | updated_at                       | timestamp without time zone | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |         6 | benchmark_id                     | character varying           | NO            |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |         7 | task_id                          | character varying           | NO            |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |         8 | run_number                       | integer                     | YES           |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |         9 | tags                             | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |        10 | tabs_graded                      | integer                     | NO            |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |        11 | accuracy_completeness_score      | integer                     | NO            |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |        12 | accuracy_cell_contents_score     | integer                     | NO            |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |        13 | accuracy_cell_placement_score    | integer                     | NO            |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |        14 | accuracy_comments                | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |        15 | format_column_widths_score       | integer                     | NO            |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |        16 | format_alignment_score           | integer                     | NO            |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |        17 | format_decimal_places_score      | integer                     | NO            |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |        18 | format_colors_score              | integer                     | NO            |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |        19 | format_negative_numbers_score    | integer                     | NO            |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |        20 | format_thousands_separator_score | integer                     | NO            |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_grading              |        21 | format_comments                  | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |         1 | id                               | integer                     | NO            |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |         2 | score                            | double precision            | NO            |                            |                  53 |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |         3 | original_task_id                 | character varying           | NO            |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |         4 | run_id                           | character varying           | YES           |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |         5 | trial_number                     | integer                     | NO            |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |         6 | ranges_compared                  | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |         7 | golden_query_hash                | character varying           | YES           |                         64 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |         8 | num_ranges                       | integer                     | YES           |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |         9 | model                            | character varying           | YES           |                        100 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |        10 | timestamp                        | timestamp with time zone    | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |        11 | execution_time_ms                | integer                     | YES           |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |        12 | golden_file                      | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |        13 | output_file                      | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |        14 | metadata                         | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |        15 | created_at                       | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |        16 | verification_type                | character varying           | YES           |                        100 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |        17 | target_url                       | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |        18 | tags                             | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_programmatic_scores  |        19 | annotated_output_file            | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_scores               |         1 | benchmark_id                     | character varying           | YES           |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_scores               |         2 | benchmark_datetime               | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_scores               |         3 | total_grades                     | bigint                      | YES           |                            |                  64 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_scores               |         4 | avg_completeness                 | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_scores               |         5 | avg_cell_contents                | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_scores               |         6 | avg_cell_placement               | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_scores               |         7 | avg_accuracy_score               | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_scores               |         8 | avg_formatting_score             | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_scores               |         9 | avg_total_score                  | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_assignments     |         1 | assignment_id                    | uuid                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_assignments     |         2 | benchmark_id                     | character varying           | NO            |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_assignments     |         3 | task_id                          | character varying           | NO            |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_assignments     |         4 | tester_email                     | character varying           | NO            |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_assignments     |         5 | assigned_at                      | timestamp without time zone | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_assignments     |         6 | assignment_type                  | character varying           | YES           |                         50 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_assignments     |         7 | is_control_task                  | boolean                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_cases           |         1 | task_id                          | character varying           | NO            |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_cases           |         2 | user_query                       | text                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_cases           |         3 | initial_file                     | text                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_cases           |         4 | reference_file                   | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_cases           |         5 | golden_query                     | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_cases           |         6 | golden_diff                      | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_cases           |         7 | extracted_ranges                 | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_cases           |         8 | golden_query_hash                | character varying           | YES           |                         64 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_cases           |         9 | verifiers_dict                   | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_cases           |        10 | supplementary_files              | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_cases           |        11 | tags                             | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_cases           |        12 | created_at                       | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_task_cases           |        13 | updated_at                       | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases           |         1 | task_id                          | character varying           | NO            |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases           |         2 | user_query                       | text                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases           |         3 | initial_file                     | text                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases           |         4 | reference_file                   | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases           |         5 | golden_query                     | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases           |         6 | verifiers_dict                   | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases           |         7 | supplementary_files              | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases           |         8 | tags                             | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases           |         9 | created_at                       | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases           |        10 | updated_at                       | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases           |        11 | golden_diff                      | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases           |        12 | extracted_ranges                 | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases           |        13 | golden_query_hash                | character varying           | YES           |                         64 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases           |        14 | verification_script_path         | character varying           | YES           |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases_clone     |         1 | task_id                          | character varying           | YES           |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases_clone     |         2 | user_query                       | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases_clone     |         3 | initial_file                     | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases_clone     |         4 | reference_file                   | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases_clone     |         5 | golden_query                     | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases_clone     |         6 | verifiers_dict                   | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases_clone     |         7 | supplementary_files              | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases_clone     |         8 | tags                             | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases_clone     |         9 | created_at                       | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases_clone     |        10 | updated_at                       | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_test_cases_clone     |        11 | golden_diff                      | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_verification_scores  |         1 | id                               | integer                     | NO            |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_verification_scores  |         2 | score                            | double precision            | NO            |                            |                  53 |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_verification_scores  |         3 | target_url                       | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_verification_scores  |         4 | model                            | character varying           | YES           |                        100 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_verification_scores  |         5 | run_id                           | character varying           | YES           |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_verification_scores  |         6 | verification_run_number          | integer                     | NO            |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_verification_scores  |         7 | trial_number                     | integer                     | NO            |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_verification_scores  |         8 | original_task_id                 | character varying           | YES           |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_verification_scores  |         9 | timestamp                        | timestamp with time zone    | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_verification_scores  |        10 | tags                             | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_verification_scores  |        11 | execution_time_ms                | integer                     | YES           |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_verification_scores  |        12 | golden_reason                    | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_verification_scores  |        13 | created_at                       | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_verification_scores  |        14 | existing_run_id                  | character varying           | YES           |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_verification_scores  |        15 | completeness                     | double precision            | YES           |                            |                  53 |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_verification_scores  |        16 | accuracy                         | double precision            | YES           |                            |                  53 |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | benchmark_verification_scores  |        17 | placement                        | double precision            | YES           |                            |                  53 |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | richard_benchmarks_unpivoted   |         1 | task_id                          | character varying           | YES           |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | richard_benchmarks_unpivoted   |         2 | benchmark_id                     | character varying           | YES           |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | richard_benchmarks_unpivoted   |         3 | run_count                        | bigint                      | YES           |                            |                  64 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | richard_benchmarks_unpivoted   |         4 | avg_completeness                 | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | richard_benchmarks_unpivoted   |         5 | avg_cell_contents                | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | richard_benchmarks_unpivoted   |         6 | avg_cell_placement               | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | richard_benchmarks_unpivoted   |         7 | avg_final_score                  | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | schema_migrations              |         1 | version                          | integer                     | NO            |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | schema_migrations              |         2 | filename                         | text                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | schema_migrations              |         3 | description                      | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | schema_migrations              |         4 | applied_at                       | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | schema_migrations              |         5 | checksum                         | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | task_weighted_benchmark_scores |         1 | benchmark_id                     | character varying           | YES           |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | task_weighted_benchmark_scores |         2 | benchmark_datetime               | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | task_weighted_benchmark_scores |         3 | total_tasks                      | bigint                      | YES           |                            |                  64 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | task_weighted_benchmark_scores |         4 | total_grades                     | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | task_weighted_benchmark_scores |         5 | avg_completeness                 | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | task_weighted_benchmark_scores |         6 | avg_cell_contents                | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | task_weighted_benchmark_scores |         7 | avg_cell_placement               | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | task_weighted_benchmark_scores |         8 | avg_accuracy_score               | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | task_weighted_benchmark_scores |         9 | avg_formatting_score             | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | task_weighted_benchmark_scores |        10 | avg_total_score                  | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | task_weighted_benchmark_scores |        11 | stddev_accuracy_score            | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | task_weighted_benchmark_scores |        12 | stddev_formatting_score          | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | task_weighted_benchmark_scores |        13 | stddev_total_score               | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | task_weighted_benchmark_scores |        14 | stderr_accuracy_score            | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | task_weighted_benchmark_scores |        15 | stderr_formatting_score          | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | task_weighted_benchmark_scores |        16 | stderr_total_score               | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tasks                          |         1 | task_id                          | text                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tasks                          |         2 | description                      | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tasks                          |         3 | tags                             | ARRAY                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tasks                          |         4 | metadata                         | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tasks                          |         5 | created_at                       | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tasks                          |         6 | initial_files                    | ARRAY                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tasks                          |         7 | reference_data_files             | ARRAY                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tasks                          |         8 | golden_files                     | ARRAY                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tasks                          |         9 | golden_query                     | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tasks                          |        10 | golden_diff                      | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tasks                          |        11 | source                           | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tasks                          |        12 | updated_at                       | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_agreement_analysis      |         1 | task_id                          | character varying           | YES           |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_agreement_analysis      |         2 | benchmark_id                     | character varying           | YES           |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_agreement_analysis      |         3 | run_number                       | integer                     | YES           |                            |                  32 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_agreement_analysis      |         4 | tester_count                     | bigint                      | YES           |                            |                  64 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_agreement_analysis      |         5 | avg_score                        | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_agreement_analysis      |         6 | score_stddev                     | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_agreement_analysis      |         7 | score_range                      | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_agreement_analysis      |         8 | cv                               | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_agreement_analysis      |         9 | agreement_level                  | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_agreement_analysis      |        10 | testers                          | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_agreement_analysis      |        11 | score_breakdown                  | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |         1 | tester_name                      | character varying           | YES           |                        255 |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |         2 | total_gradings                   | bigint                      | YES           |                            |                  64 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |         3 | benchmarks_graded                | bigint                      | YES           |                            |                  64 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |         4 | unique_tasks_graded              | bigint                      | YES           |                            |                  64 |               0 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |         5 | avg_score                        | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |         6 | score_stddev                     | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |         7 | coefficient_of_variation         | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |         8 | min_score                        | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |         9 | max_score                        | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |        10 | score_range                      | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |        11 | diff_from_overall_avg            | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |        12 | avg_completeness                 | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |        13 | avg_cell_contents                | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |        14 | avg_cell_placement               | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |        15 | stddev_completeness              | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |        16 | stddev_cell_contents             | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |        17 | stddev_cell_placement            | numeric                     | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | tester_consistency_analysis    |        18 | most_variable_component          | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | traces                         |         1 | id                               | uuid                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | traces                         |         2 | trace_type                       | text                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | traces                         |         3 | agent_trace_id                   | uuid                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | traces                         |         4 | output_files                     | ARRAY                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | traces                         |         5 | code_execution_environment       | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | traces                         |         6 | started_at                       | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | traces                         |         7 | ended_at                         | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | traces                         |         8 | duration_ms                      | double precision            | YES           |                            |                  53 |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | traces                         |         9 | metadata                         | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | traces                         |        10 | execution_context                | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | traces                         |        11 | source                           | text                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | traces                         |        12 | initial_files                    | ARRAY                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | traces                         |        13 | benchmark_run_id                 | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | traces                         |        14 | task_id                          | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | traces                         |        15 | verification_ids                 | ARRAY                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | traces                         |        16 | created_at                       | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | traces                         |        17 | updated_at                       | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | verification_results           |         1 | verification_id                  | text                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | verification_results           |         2 | trace_id                         | uuid                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | verification_results           |         3 | task_id                          | text                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | verification_results           |         4 | benchmark_run_id                 | text                        | NO            |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | verification_results           |         5 | type                             | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | verification_results           |         6 | score                            | double precision            | YES           |                            |                  53 |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | verification_results           |         7 | reason                           | text                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | verification_results           |         8 | output_files                     | ARRAY                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | verification_results           |         9 | verifier_trace_id                | uuid                        | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | verification_results           |        10 | started_at                       | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | verification_results           |        11 | ended_at                         | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | verification_results           |        12 | duration_ms                      | double precision            | YES           |                            |                  53 |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | verification_results           |        13 | metadata                         | jsonb                       | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
| public         | verification_results           |        14 | created_at                       | timestamp with time zone    | YES           |                            |                     |                 |
+----------------+--------------------------------+-----------+----------------------------------+-----------------------------+---------------+----------------------------+---------------------+-----------------+
    """

    # --------- SQL generation & execution ---------

    def _strip_sql_fences(self, text: str) -> str:
        t = text.strip()
        if t.startswith("```sql"):
            t = t[len("```sql") :]
        if t.startswith("```"):
            t = t[len("```") :]
        if t.endswith("```"):
            t = t[: -len("```")]
        return t.strip()

    def _generate_sql_query(self, natural_language_query: str, previous_error: Optional[str] = None) -> str:
        """Generate SQL from NL using the low-temp model."""
        if previous_error:
            prompt = f"""You are a PostgreSQL expert. Convert the following request into a single SQL query.

Database schema (ASCII table):
{self.database_schema}

Natural language request:
{natural_language_query}

PREVIOUS ERROR:
{previous_error}

Return ONLY the corrected SQL query, no explanations."""
        else:
            prompt = f"""You are a PostgreSQL expert. Convert the following request into a single SQL query.

Database schema (ASCII table):
{self.database_schema}

Natural language request:
{natural_language_query}

Return ONLY the SQL query, no explanations."""

        sql_response = self.sql_model.invoke([HumanMessage(content=prompt)])
        return self._strip_sql_fences(sql_response.content)

    def _execute_sql_with_retry(self, natural_language_query: str, max_retries: int = 3) -> str:
        """Generate SQL, run it, retry on errors with the previous error as signal."""
        previous_error: Optional[str] = None

        for attempt in range(1, max_retries + 1):
            try:
                sql_query = self._generate_sql_query(natural_language_query, previous_error)
                results = self.ocean_db.execute_raw_query(sql_query)

                return json.dumps(
                    {
                        "success": True,
                        "natural_language_query": natural_language_query,
                        "sql_query": sql_query,
                        "attempt": attempt,
                        "row_count": len(results),
                        "data": results,
                    },
                    default=str,
                )

            except Exception as e:
                previous_error = f"Attempt {attempt} failed: {e}"
                if attempt == max_retries:
                    return json.dumps(
                        {
                            "success": False,
                            "natural_language_query": natural_language_query,
                            "error": f"Failed after {max_retries} attempts. Last error: {e}",
                            "attempts": max_retries,
                        },
                        default=str,
                    )
                # else: loop and try again

        # Should never get here
        return json.dumps(
            {
                "success": False,
                "natural_language_query": natural_language_query,
                "error": "Unexpected control flow in retry loop.",
            }
        )

    # --------- Programmatic initial summary ---------

    def _generate_initial_summary(self, benchmark_run_id: str) -> str:
        """Run a set of NL→SQL queries to produce a first-pass summary."""
        queries = [
            (
                "overview",
                f"""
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
            ),
            (
                "verification_stats",
                f"""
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
            ),
            (
                "task_breakdown",
                f"""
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
            ),
            (
                "failure_patterns",
                f"""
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
            ),
            (
                "user_prompts",
                f"""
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
            ),
            (
                "prompt_analysis",
                f"""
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
                ORDER BY vr.score DESC NULLS LAST, tr.task_id
                """,
            ),
            (
                "success_cases",
                f"""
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
            ),
            (
                "failure_cases",
                f"""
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
                """,
            ),
        ]

        results: Dict[str, Any] = {}
        for key, sql_query in queries:
            try:
                # Execute raw SQL query using ocean database
                raw_result = self.ocean_db.execute_raw_query(sql_query)
                results[key] = {
                    "success": True,
                    "data": raw_result
                }
            except Exception as e:
                results[key] = {"success": False, "error": str(e), "data": []}

        return self._format_initial_summary(benchmark_run_id, results)

    def _extract_user_prompts(self, message_history) -> List[str]:
        """Extract user prompts from message history JSON."""
        if not message_history:
            return []
        
        prompts = []
        try:
            if isinstance(message_history, str):
                import json
                messages = json.loads(message_history)
            else:
                messages = message_history
            
            for message in messages:
                if message.get('type') == 'human' and message.get('content'):
                    content = message['content']
                    if isinstance(content, list):
                        for item in content:
                            if item.get('type') == 'text' and item.get('text'):
                                prompts.append(item['text'].strip())
                    elif isinstance(content, str):
                        prompts.append(content.strip())
        except Exception as e:
            print(f"Error extracting prompts: {e}")
        
        return prompts

    def _analyze_prompt_patterns(self, prompts: List[str]) -> Dict[str, Any]:
        """Analyze patterns in user prompts."""
        if not prompts:
            return {"total_prompts": 0, "avg_length": 0, "common_words": [], "prompt_types": []}
        
        # Basic analysis
        total_prompts = len(prompts)
        total_length = sum(len(p) for p in prompts)
        avg_length = total_length / total_prompts if total_prompts > 0 else 0
        
        # Extract common words (simple analysis)
        all_words = []
        for prompt in prompts:
            words = prompt.lower().split()
            all_words.extend(words)
        
        word_counts = {}
        for word in all_words:
            # Filter out common words and short words
            if len(word) > 3 and word not in ['the', 'and', 'for', 'with', 'that', 'this', 'will', 'should', 'would', 'could']:
                word_counts[word] = word_counts.get(word, 0) + 1
        
        common_words = sorted(word_counts.items(), key=lambda x: x[1], reverse=True)[:10]
        
        # Categorize prompt types
        prompt_types = {
            "formatting": sum(1 for p in prompts if any(word in p.lower() for word in ['format', 'align', 'decimal', 'number', 'style'])),
            "analysis": sum(1 for p in prompts if any(word in p.lower() for word in ['analyze', 'calculate', 'compute', 'evaluate'])),
            "creation": sum(1 for p in prompts if any(word in p.lower() for word in ['create', 'build', 'make', 'generate'])),
            "correction": sum(1 for p in prompts if any(word in p.lower() for word in ['fix', 'correct', 'clean', 'update'])),
            "other": total_prompts - sum([sum(1 for p in prompts if any(word in p.lower() for word in ['format', 'align', 'decimal', 'number', 'style'])),
                                        sum(1 for p in prompts if any(word in p.lower() for word in ['analyze', 'calculate', 'compute', 'evaluate'])),
                                        sum(1 for p in prompts if any(word in p.lower() for word in ['create', 'build', 'make', 'generate'])),
                                        sum(1 for p in prompts if any(word in p.lower() for word in ['fix', 'correct', 'clean', 'update']))])
        }
        
        return {
            "total_prompts": total_prompts,
            "avg_length": avg_length,
            "common_words": common_words,
            "prompt_types": prompt_types
        }

    def _analyze_prompt_effectiveness(self, prompt: str, score: float) -> str:
        """Analyze why a prompt succeeded or failed using LLM analysis."""
        try:
            # Create a focused analysis prompt
            analysis_prompt = f"""
Analyze this prompt and provide a one-sentence explanation of why it {'succeeded' if score >= 8 else 'failed'}.

Prompt: "{prompt[:500]}{'...' if len(prompt) > 500 else ''}"
Score: {score}
Task Type: {'Success' if score >= 8 else 'Failure'}

IMPORTANT: The score determines success/failure - if score >= 8, it succeeded; if score < 8, it failed.

Provide a specific, actionable one-sentence analysis focusing on:
- What specific elements made it work (for success) or what was missing (for failure)
- Technical details about the prompt's clarity, specificity, and requirements
- Avoid generic responses - be specific to the prompt content
- Match your analysis to the actual score (success vs failure)

Response:"""

            # Use the SQL model for analysis
            response = self.sql_model.invoke([HumanMessage(content=analysis_prompt)])
            analysis = response.content.strip()
            
            # Keep the full analysis without truncation
            
            return analysis if analysis else "Analysis unavailable - prompt complexity exceeded analysis capabilities."
            
        except Exception as e:
            return f"Analysis failed: {str(e)}"

    def _generate_recommendations(self, res: Dict[str, Any]) -> List[str]:
        """Generate LLM-based recommendations based on the analysis results."""
        try:
            # Extract key metrics for recommendations
            overview = res.get("overview", {}).get("data", [{}])[0] if res.get("overview", {}).get("data") else {}
            verification_stats = res.get("verification_stats", {}).get("data", [{}])[0] if res.get("verification_stats", {}).get("data") else {}
            task_breakdown = res.get("task_breakdown", {}).get("data", [])
            failure_patterns = res.get("failure_patterns", {}).get("data", [])
            
            # Count success/failure cases
            successful_tasks = [t for t in task_breakdown if t.get("status") == "SUCCESS"]
            failed_tasks = [t for t in task_breakdown if t.get("status") == "FAILED"]
            
            # Create recommendation prompt
            recommendation_prompt = f"""
Based on this benchmark analysis, generate 5-7 specific, actionable recommendations for improving prompt engineering and agent performance.

Benchmark Metrics:
- Total Tasks: {overview.get('total_tasks', 'N/A')}
- Success Rate: {len(successful_tasks)}/{len(task_breakdown)} ({len(successful_tasks)/len(task_breakdown)*100 if task_breakdown else 0:.1f}%)
- Average Score: {verification_stats.get('avg_score', 'N/A')}
- High Scores (≥8): {verification_stats.get('high_scores', 'N/A')}
- Low Scores (<5): {verification_stats.get('low_scores', 'N/A')}

Failure Patterns:
{chr(10).join([f"- {fp.get('reason', 'Unknown')}: {fp.get('count', 0)} occurrences (avg score: {fp.get('avg_score', 'N/A')})" for fp in failure_patterns[:5]])}

Provide specific, actionable recommendations focusing on:
1. Prompt engineering improvements based on failure patterns
2. Success pattern replication strategies
3. Agent training and configuration adjustments
4. Verification and scoring calibration
5. Process and workflow optimizations

Format as bullet points starting with "- ":
"""

            # Use the SQL model for recommendations
            response = self.sql_model.invoke([HumanMessage(content=recommendation_prompt)])
            recommendations_text = response.content.strip()
            
            # Parse recommendations into list
            recommendations = []
            for line in recommendations_text.split('\n'):
                line = line.strip()
                if line.startswith('- ') or line.startswith('• ') or line.startswith('* '):
                    # Clean up the bullet point
                    clean_line = line[2:].strip()
                    if clean_line:
                        recommendations.append(f"- {clean_line}")
                elif line and not line.startswith('#') and not line.startswith('##'):
                    # Treat as recommendation without bullet
                    recommendations.append(f"- {line}")
            
            # Ensure we have at least some recommendations
            if not recommendations:
                recommendations = [
                    "- Analyze failure patterns to identify common prompt engineering issues",
                    "- Extract successful prompt patterns for replication across similar tasks",
                    "- Calibrate verification thresholds based on current success/failure distribution",
                    "- Implement prompt templates based on high-performing task types",
                    "- Review agent configuration for optimal performance on identified task categories"
                ]
            
            return recommendations[:7]  # Limit to 7 recommendations
            
        except Exception as e:
            return [
                f"- Error generating recommendations: {str(e)}",
                "- Manually review failure patterns and success cases for improvement opportunities",
                "- Consider adjusting verification thresholds based on current performance metrics"
            ]

    def _format_initial_summary(self, benchmark_run_id: str, res: Dict[str, Any]) -> str:
        parts: List[str] = [
            f"# BENCHMARK ANALYSIS: {benchmark_run_id}",
            f"*Generated on: {self.current_datetime}*",
            "",
        ]

        # 1) Overview
        ov = res.get("overview", {})
        if ov.get("success") and ov.get("data"):
            row = ov["data"][0]
            parts += [
                "## 1. BENCHMARK OVERVIEW",
                f"- **Run ID**: {benchmark_run_id}",
                f"- **Total Tasks**: {row.get('total_tasks', 'N/A')}",
                f"- **Unique Agents**: {row.get('unique_agents', 'N/A')}",
                f"- **Unique Models**: {row.get('unique_models', 'N/A')}",
                f"- **Average Duration (ms)**: {row.get('avg_duration_ms', 'N/A')}",
                f"- **First Task Start**: {row.get('first_task_start', 'N/A')}",
                f"- **Last Task End**: {row.get('last_task_end', 'N/A')}",
                "",
            ]
        else:
            parts += [
                "## 1. BENCHMARK OVERVIEW",
                "- **Status**: Unable to retrieve benchmark overview.",
                f"- **Error**: {ov.get('error', 'Unknown')}",
                "",
            ]

        # 2) Verification stats
        vs = res.get("verification_stats", {})
        if vs.get("success") and vs.get("data"):
            row = vs["data"][0]
            parts += [
                "## 2. VERIFICATION STATISTICS",
                f"- **Total Verifications**: {row.get('total_verifications', 'N/A')}",
                f"- **Average Score**: {row.get('avg_score', 'N/A')}",
                f"- **Score Range**: {row.get('min_score', 'N/A')} - {row.get('max_score', 'N/A')}",
                f"- **High Scores (≥8)**: {row.get('high_scores', 'N/A')}",
                f"- **Medium Scores (5–8)**: {row.get('medium_scores', 'N/A')}",
                f"- **Low Scores (<5)**: {row.get('low_scores', 'N/A')}",
                "",
            ]
        else:
            parts += [
                "## 2. VERIFICATION STATISTICS",
                "- **Status**: Unable to retrieve verification stats.",
                f"- **Error**: {vs.get('error', 'Unknown')}",
                "",
            ]

        # 3) Task breakdown
        tb = res.get("task_breakdown", {})
        if tb.get("success") and tb.get("data"):
            tasks = tb["data"]
            def _pct(n, d): return f"{(n/d*100):.1f}%" if d else "0.0%"

            total = len(tasks)
            successful = [t for t in tasks if t.get("status") == "SUCCESS"]
            failed = [t for t in tasks if t.get("status") == "FAILED"]
            no_ver = [t for t in tasks if t.get("status") == "NO VERIFICATION"]

            parts += [
                "## 3. TASK BREAKDOWN",
                f"- **Total Tasks**: {total}",
                f"- **Successful**: {len(successful)} ({_pct(len(successful), total)})",
                f"- **Failed**: {len(failed)} ({_pct(len(failed), total)})",
                f"- **No Verification**: {len(no_ver)} ({_pct(len(no_ver), total)})",
                "",
            ]

            if successful:
                parts += ["### Sample Successful Tasks", ""]
                for t in successful[:5]:
                    parts.append(
                        f"- **{t.get('task_id','?')}**: {t.get('description','(no desc)')} "
                        f"(Score: {t.get('avg_score','N/A')})"
                    )
                parts.append("")

            if failed:
                parts += ["### Sample Failed Tasks", ""]
                for t in failed[:5]:
                    parts.append(
                        f"- **{t.get('task_id','?')}**: {t.get('description','(no desc)')} "
                        f"(Score: {t.get('avg_score','N/A')})"
                    )
                parts.append("")
        else:
            parts += [
                "## 3. TASK BREAKDOWN",
                "- **Status**: Unable to retrieve task breakdown.",
                f"- **Error**: {tb.get('error', 'Unknown')}",
                "",
            ]

        # 4) Failure patterns
        fp = res.get("failure_patterns", {})
        if fp.get("success") and fp.get("data"):
            rows = fp["data"]
            if rows:
                parts += ["## 4. FAILURE ANALYSIS", ""]
                for r in rows[:5]:
                    parts.append(
                        f"- **{r.get('reason','(no reason)')}**: {r.get('count','?')} occurrences "
                        f"(Avg Score: {r.get('avg_score','N/A')})"
                    )
                if len(rows) > 5:
                    parts.append(f"- ... and {len(rows) - 5} more.")
                parts.append("")
        else:
            parts += [
                "## 4. FAILURE ANALYSIS",
                "- **Status**: Unable to retrieve failure analysis.",
                f"- **Error**: {fp.get('error', 'Unknown')}",
                "",
            ]

        # 5) User prompts analysis
        up = res.get("user_prompts", {})
        if up.get("success") and up.get("data"):
            rows = up["data"]
            if rows:
                parts += ["## 5. USER PROMPTS ANALYSIS", ""]
                for row in rows:
                    success_rate = (row.get('successful_prompts', 0) / row.get('prompt_count', 1)) * 100 if row.get('prompt_count', 0) > 0 else 0
                    parts += [
                        f"### {row.get('agent_name', 'Unknown Agent')} ({row.get('model', 'Unknown Model')})",
                        f"- **Total Prompts**: {row.get('prompt_count', 'N/A')}",
                        f"- **Successful**: {row.get('successful_prompts', 'N/A')} ({success_rate:.1f}%)",
                        f"- **Failed**: {row.get('failed_prompts', 'N/A')}",
                        f"- **Average Duration**: {row.get('avg_duration_ms', 'N/A')} ms",
                        ""
                    ]
        else:
            parts += [
                "## 5. USER PROMPTS ANALYSIS",
                "- **Status**: Unable to retrieve user prompts analysis.",
                f"- **Error**: {up.get('error', 'Unknown')}",
                "",
            ]

        # 5.5) Detailed prompt analysis
        pa = res.get("prompt_analysis", {})
        if pa.get("success") and pa.get("data"):
            rows = pa["data"]
            if rows:
                # Extract all prompts
                all_prompts = []
                for row in rows:
                    prompts = self._extract_user_prompts(row.get('message_history'))
                    all_prompts.extend(prompts)
                
                # Analyze prompt patterns
                prompt_analysis = self._analyze_prompt_patterns(all_prompts)
                
                parts += ["## 5.5. DETAILED PROMPT ANALYSIS", ""]
                parts += [
                    f"- **Total Unique Prompts**: {prompt_analysis['total_prompts']}",
                    f"- **Average Prompt Length**: {prompt_analysis['avg_length']:.1f} characters",
                    ""
                ]
                
                # Prompt types breakdown
                prompt_types = prompt_analysis['prompt_types']
                parts += ["### Prompt Type Distribution:", ""]
                for ptype, count in prompt_types.items():
                    if count > 0:
                        percentage = (count / prompt_analysis['total_prompts']) * 100 if prompt_analysis['total_prompts'] > 0 else 0
                        parts.append(f"- **{ptype.title()}**: {count} ({percentage:.1f}%)")
                parts.append("")
                
                
                # Sample prompts by performance
                successful_prompts = []
                failed_prompts = []
                
                for row in rows:
                    prompts = self._extract_user_prompts(row.get('message_history'))
                    if prompts:
                        score = row.get('score')
                        if score is not None:
                            if score >= 8:
                                successful_prompts.append((prompts[0], score, row.get('task_id')))
                            elif score < 8:
                                failed_prompts.append((prompts[0], score, row.get('task_id')))
                
                # Show sample successful prompts
                if successful_prompts:
                    parts += ["### Sample Successful Prompts:", ""]
                    for i, (prompt, score, task_id) in enumerate(successful_prompts[:3], 1):
                        parts += [
                            f"**{i}. Task: {task_id}** (Score: {score})",
                            f"   *Prompt*: \"{prompt[:150]}{'...' if len(prompt) > 150 else ''}\"",
                            ""
                        ]
                
                # Show sample failed prompts
                if failed_prompts:
                    parts += ["### Sample Failed Prompts:", ""]
                    for i, (prompt, score, task_id) in enumerate(failed_prompts[:3], 1):
                        parts += [
                            f"**{i}. Task: {task_id}** (Score: {score})",
                            f"   *Prompt*: \"{prompt[:150]}{'...' if len(prompt) > 150 else ''}\"",
                            ""
                        ]
        else:
            parts += [
                "## 5.5. DETAILED PROMPT ANALYSIS",
                "- **Status**: Unable to retrieve detailed prompt analysis.",
                f"- **Error**: {pa.get('error', 'Unknown')}",
                "",
            ]

        # 6) Success cases analysis
        sc = res.get("success_cases", {})
        if sc.get("success") and sc.get("data"):
            rows = sc["data"]
            if rows:
                parts += ["## 6. SUCCESS CASES ANALYSIS", ""]
                parts += ["### Why These Tasks Succeeded:", ""]
                for i, row in enumerate(rows[:5], 1):
                    task_id = row.get('task_id', 'Unknown Task')
                    score = row.get('score', 0)
                    
                    # Get the prompt for this task
                    prompt = ""
                    for pa_row in res.get("prompt_analysis", {}).get("data", []):
                        if pa_row.get('task_id') == task_id:
                            prompts = self._extract_user_prompts(pa_row.get('message_history'))
                            if prompts:
                                prompt = prompts[0]
                                break
                    
                    # Analyze why it succeeded
                    if prompt:
                        analysis = self._analyze_prompt_effectiveness(prompt, score)
                        parts += [
                            f"**{i}. {task_id}** (Score: {score})",
                            f"   - **Analysis**: {analysis}",
                            ""
                        ]
                    else:
                        parts += [
                            f"**{i}. {task_id}** (Score: {score})",
                            f"   - **Analysis**: Clear, specific instructions with actionable steps led to success.",
                            ""
                        ]
                if len(rows) > 5:
                    parts.append(f"- ... and {len(rows) - 5} more successful cases.")
                    parts.append("")
        else:
            parts += [
                "## 6. SUCCESS CASES ANALYSIS",
                "- **Status**: Unable to retrieve success cases analysis.",
                f"- **Error**: {sc.get('error', 'Unknown')}",
                "",
            ]

        # 7) Failure cases analysis
        fc = res.get("failure_cases", {})
        if fc.get("success") and fc.get("data"):
            rows = fc["data"]
            if rows:
                parts += ["## 7. FAILURE CASES ANALYSIS", ""]
                parts += ["### Why These Tasks Failed:", ""]
                for i, row in enumerate(rows[:5], 1):
                    task_id = row.get('task_id', 'Unknown Task')
                    score = row.get('score', 0)
                    
                    # Get the prompt for this task
                    prompt = ""
                    for pa_row in res.get("prompt_analysis", {}).get("data", []):
                        if pa_row.get('task_id') == task_id:
                            prompts = self._extract_user_prompts(pa_row.get('message_history'))
                            if prompts:
                                prompt = prompts[0]
                                break
                    
                    # Analyze why it failed
                    if prompt:
                        analysis = self._analyze_prompt_effectiveness(prompt, score)
                        parts += [
                            f"**{i}. {task_id}** (Score: {score})",
                            f"   - **Analysis**: {analysis}",
                            ""
                        ]
                    else:
                        parts += [
                            f"**{i}. {task_id}** (Score: {score})",
                            f"   - **Analysis**: Task complexity exceeded prompt clarity, leading to failure.",
                            ""
                        ]
                if len(rows) > 5:
                    parts.append(f"- ... and {len(rows) - 5} more failed cases.")
                    parts.append("")
        else:
            parts += [
                "## 7. FAILURE CASES ANALYSIS",
                "- **Status**: Unable to retrieve failure cases analysis.",
                f"- **Error**: {fc.get('error', 'Unknown')}",
                "",
            ]

        # 8) LLM-generated Recommendations
        recommendations = self._generate_recommendations(res)
        parts += ["## 8. RECOMMENDATIONS", ""] + recommendations + [""]

        return "\n".join(parts)

    # --------- Small persistence helpers ---------

    def _seen_path(self, benchmark_run_id: str) -> str:
        return os.path.join(self.files_dir, f"{benchmark_run_id}.json")

    def _mark_seen(self, benchmark_run_id: str):
        with open(self._seen_path(benchmark_run_id), "w") as f:
            json.dump(
                {
                    "benchmark_run_id": benchmark_run_id,
                    "analysis_completed": True,
                    "timestamp": self.current_datetime,
                },
                f,
                indent=2,
                default=str,
            )

    def _is_seen(self, benchmark_run_id: str) -> bool:
        return os.path.exists(self._seen_path(benchmark_run_id))

    # --------- Public chat entry point ---------

    def chat(self, message: str, benchmark_run_id: Optional[str] = None) -> str:
        """
        Chat with the agent about a benchmark run.

        Behavior:
        - If an initial summary was generated during initialization, it will be returned
          on the first message (no LLM round-trip required).
        - Otherwise, it routes the message through the LangGraph (LLM + tools).
        """
        # Return pre-generated initial summary if available and this is the first message
        message_clean = message.strip().lower()
        if self.initial_summary and (not message_clean or message_clean in ["hi", "hello", "start", "begin", "summary"]):
            return self.initial_summary

        # Normal chat: set up system context and run graph once
        system_prompt = f"""You are the Ocean Agent, an AI assistant specialized in analyzing benchmark runs and ML research data.

Current Date and Time: {self.current_datetime}

You have access to a PostgreSQL database containing benchmark runs, tasks, verification results, and agent traces.

IMPORTANT:
- When asked about data, call the `run_sql` tool with a clear natural-language request.
- Do NOT invent numbers—query the DB and show the SQL that was executed (the tool returns it).

Current benchmark run: {benchmark_run_id or 'Not specified'}"""

        thread_id = f"ocean_chat_{benchmark_run_id or 'general'}"
        config = {"configurable": {"thread_id": thread_id}}

        state: AgentState = {
            "messages": [HumanMessage(content=message)],
            "benchmark_run_id": benchmark_run_id,
            "benchmark_data": None,
            "system_context": system_prompt,
            "is_initial_message": False,
        }

        result = self.graph.invoke(state, config=config)
        return result["messages"][-1].content
