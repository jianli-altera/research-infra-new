"""
SQL query builder for the CLI.
"""

from typing import Optional


class QueryBuilder:
    """Helper class for building SQL queries."""

    @staticmethod
    def build_executions_query(
        output_format: str,
        where_clause: str = "",
        having_clause: str = "",
        limit: Optional[int] = None,
    ) -> str:
        """Build the executions query based on output format."""
        if output_format == "json":
            base_query = """
            SELECT 
                t.id as trace_id,
                t.trace_type,
                t.task_id,
                t.benchmark_run_id,
                t.agent_trace_id,
                t.code_execution_environment,
                t.started_at,
                t.ended_at,
                t.duration_ms,
                t.source,
                t.verification_ids,
                -- Full agent trace content
                jsonb_build_object(
                    'id', at.id,
                    'agent_name', at.agent_name,
                    'trace_id', at.trace_id,
                    'message_history', at.message_history,
                    'tools', at.tools,
                    'model', at.model,
                    'langgraph_trace', at.langgraph_trace,
                    'created_at', at.created_at
                ) as agent_trace,
                -- Aggregate verification scores
                ROUND(AVG(vr.score)::numeric, 2) as avg_verification_score,
                COUNT(vr.verification_id) as verification_count,
                ROUND(MIN(vr.score)::numeric, 2) as min_verification_score,
                ROUND(MAX(vr.score)::numeric, 2) as max_verification_score
            FROM traces t
            LEFT JOIN agent_traces at ON t.agent_trace_id = at.id
            LEFT JOIN verification_results vr ON t.id = vr.trace_id
            """

            group_by = """
            GROUP BY t.id, t.trace_type, t.task_id, t.benchmark_run_id, t.agent_trace_id,
                     t.code_execution_environment, t.started_at, t.ended_at, t.duration_ms,
                     t.source, t.verification_ids, at.id, at.agent_name, at.trace_id, 
                     at.message_history, at.tools, at.model, at.langgraph_trace, at.created_at
            """
        else:
            base_query = """
            SELECT 
                t.id as trace_id,
                t.trace_type,
                t.task_id,
                t.benchmark_run_id,
                t.agent_trace_id,
                t.code_execution_environment,
                t.started_at,
                t.ended_at,
                t.duration_ms,
                t.source,
                t.verification_ids,
                at.agent_name,
                at.model,
                -- Full agent trace content
                jsonb_build_object(
                    'id', at.id,
                    'agent_name', at.agent_name,
                    'trace_id', at.trace_id,
                    'message_history', at.message_history,
                    'tools', at.tools,
                    'model', at.model,
                    'langgraph_trace', at.langgraph_trace,
                    'created_at', at.created_at
                ) as agent_trace,
                -- Aggregate verification scores
                ROUND(AVG(vr.score)::numeric, 2) as avg_verification_score,
                COUNT(vr.verification_id) as verification_count,
                ROUND(MIN(vr.score)::numeric, 2) as min_verification_score,
                ROUND(MAX(vr.score)::numeric, 2) as max_verification_score
            FROM traces t
            LEFT JOIN agent_traces at ON t.agent_trace_id = at.id
            LEFT JOIN verification_results vr ON t.id = vr.trace_id
            """

            group_by = """
            GROUP BY t.id, t.trace_type, t.task_id, t.benchmark_run_id, t.agent_trace_id,
                     t.code_execution_environment, t.started_at, t.ended_at, t.duration_ms,
                     t.source, t.verification_ids, at.agent_name, at.model, at.id, at.trace_id, 
                     at.message_history, at.tools, at.langgraph_trace, at.created_at
            """

        if where_clause:
            base_query += f" WHERE {where_clause}"

        base_query += group_by

        if having_clause:
            base_query += f" HAVING {having_clause}"

        base_query += (
            " ORDER BY avg_verification_score DESC NULLS LAST, t.started_at DESC"
        )

        if limit:
            base_query += f" LIMIT {limit}"

        return base_query

    @staticmethod
    def build_verification_details_query(
        where_clause: str = "", limit: Optional[int] = None
    ) -> str:
        """Build the verification details query."""
        base_query = """
        SELECT 
            vr.verification_id,
            vr.trace_id,
            vr.task_id,
            vr.benchmark_run_id,
            vr.type as verification_type,
            vr.score,
            vr.reason,
            vr.started_at as verification_started_at,
            vr.ended_at as verification_ended_at,
            vr.duration_ms as verification_duration_ms,
            t.code_execution_environment,
            at.agent_name,
            at.model
        FROM verification_results vr
        JOIN traces t ON vr.trace_id = t.id
        LEFT JOIN agent_traces at ON t.agent_trace_id = at.id
        """

        if where_clause:
            base_query += f" WHERE {where_clause}"

        base_query += " ORDER BY vr.score DESC, vr.started_at DESC"

        if limit:
            base_query += f" LIMIT {limit}"

        return base_query

    @staticmethod
    def build_tasks_query(where_clause: str = "", limit: Optional[int] = None) -> str:
        """Build the tasks query - now queries benchmark_test_cases table."""
        base_query = """
        SELECT 
            *
        FROM benchmark_test_cases
        """

        if where_clause:
            base_query += f" WHERE {where_clause}"

        base_query += """
        ORDER BY created_at DESC
        """

        if limit:
            base_query += f" LIMIT {limit}"

        return base_query

    @staticmethod
    def build_verification_details_for_trace_query() -> str:
        """Build query to get full verification details for a trace."""
        return """
        SELECT 
            vr.verification_id,
            vr.trace_id,
            vr.task_id,
            vr.benchmark_run_id,
            vr.type as verification_type,
            vr.score,
            vr.reason,
            vr.output_files,
            vr.started_at,
            vr.ended_at,
            vr.duration_ms,
            vr.metadata,
            -- Full verifier agent trace content
            jsonb_build_object(
                'id', vat.id,
                'agent_name', vat.agent_name,
                'trace_id', vat.trace_id,
                'message_history', vat.message_history,
                'tools', vat.tools,
                'model', vat.model,
                'langgraph_trace', vat.langgraph_trace,
                'created_at', vat.created_at
            ) as verifier_agent_trace
        FROM verification_results vr
        LEFT JOIN agent_traces vat ON vr.verifier_trace_id = vat.id
        WHERE vr.trace_id = %s
        ORDER BY vr.verification_id
        """

    @staticmethod
    def build_table_schema_query() -> str:
        """Build query to get table schema information."""
        return """
        SELECT 
            column_name,
            data_type,
            is_nullable,
            column_default
        FROM information_schema.columns 
        WHERE table_name = %s 
        ORDER BY ordinal_position
        """
