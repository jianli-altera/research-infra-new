"""Database query aliases for Ocean CLI.

This module provides a configuration-based alias system for commonly used database queries.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import toml


@dataclass
class Parameter:
    """Query parameter definition."""

    name: str
    description: str = ""
    required: bool = True
    default: Optional[str] = None


@dataclass
class QueryAlias:
    """Represents a single query alias."""

    name: str
    query: str
    description: str = ""
    parameters: List[Parameter] = field(default_factory=list)

    def format_query(self, **kwargs) -> str:
        """Format the query with provided parameters."""
        query = self.query

        # Handle conditional clauses: {WHERE x}, {AND x}, {LIMIT x}, etc.
        # This regex matches {KEYWORD param_name} patterns
        for match in re.finditer(r"\{(\w+)\s+(\w+)\}", query):
            keyword, param_name = match.groups()

            if param_name in kwargs and kwargs[param_name]:
                # Replace with the clause
                if keyword.upper() in ["WHERE", "AND", "OR"]:
                    replacement = f"{keyword.upper()} {kwargs[param_name]}"
                elif keyword.upper() == "LIMIT":
                    replacement = f"LIMIT {kwargs[param_name]}"
                else:
                    replacement = kwargs[param_name]
                query = query.replace(match.group(0), replacement)
            else:
                # Remove the placeholder
                query = query.replace(match.group(0), "")

        # Format regular parameters
        return query.format(**kwargs)

    def get_required_params(self) -> List[str]:
        """Get list of required parameter names."""
        return [p.name for p in self.parameters if p.required]

    def get_optional_params(self) -> List[str]:
        """Get list of optional parameter names."""
        return [p.name for p in self.parameters if not p.required]

    @classmethod
    def from_dict(cls, name: str, data: Dict[str, Any]) -> "QueryAlias":
        """Create QueryAlias from dictionary (for TOML loading)."""
        params = []
        for p in data.get("parameters", []):
            params.append(
                Parameter(
                    name=p["name"],
                    description=p.get("description", ""),
                    required=p.get("required", True),
                    default=p.get("default"),
                )
            )

        return cls(
            name=name,
            query=data["query"],
            description=data.get("description", ""),
            parameters=params,
        )


# Built-in alias definitions - easy to extend
BUILTIN_ALIASES = {
    "client-id": {
        "query": """
            SELECT 
                t.id as trace_id,
                t.trace_type,
                t.task_id,
                t.benchmark_run_id,
                t.agent_trace_ids,
                t.code_execution_environment,
                t.started_at,
                t.ended_at,
                t.duration_ms,
                t.source,
                t.verification_ids,
                (SELECT at_inner.langgraph_trace->'runs'->0->'metadata'->>'client_id' 
                 FROM agent_traces at_inner 
                 WHERE at_inner.id = ANY(t.agent_trace_ids) 
                 LIMIT 1) as client_id,
                -- Array of agent trace objects
                COALESCE(
                    (
                        SELECT jsonb_agg(
                            jsonb_build_object(
                                'id', at_inner.id,
                                'agent_name', at_inner.agent_name,
                                'trace_id', at_inner.trace_id,
                                'message_history', at_inner.message_history,
                                'tools', at_inner.tools,
                                'model', at_inner.model,
                                'langgraph_trace', at_inner.langgraph_trace,
                                'created_at', at_inner.created_at
                            )
                        )
                        FROM agent_traces at_inner
                        WHERE at_inner.id = ANY(t.agent_trace_ids)
                    ),
                    '[]'::jsonb
                ) as agent_traces,
                -- Aggregate verification scores
                ROUND(AVG(vr.score)::numeric, 2) as avg_verification_score,
                COUNT(vr.verification_id) as verification_count,
                ROUND(MIN(vr.score)::numeric, 2) as min_verification_score,
                ROUND(MAX(vr.score)::numeric, 2) as max_verification_score
            FROM executions t 
            LEFT JOIN verification_results vr ON t.id = vr.trace_id
            WHERE EXISTS (
                SELECT 1 FROM agent_traces at_check 
                WHERE at_check.id = ANY(t.agent_trace_ids) 
                AND at_check.langgraph_trace->'runs'->0->'metadata'->>'client_id' {operator} '{client_id}'
            )
            {AND environment}
            GROUP BY t.id, t.trace_type, t.task_id, t.benchmark_run_id, t.agent_trace_ids,
                     t.code_execution_environment, t.started_at, t.ended_at, t.duration_ms,
                     t.source, t.verification_ids
            ORDER BY t.started_at DESC
            {LIMIT limit}
        """,
        "description": "Search for traces by client_id with full details",
        "parameters": [
            {
                "name": "client_id",
                "required": True,
                "description": "The client_id to search for",
            },
            {
                "name": "operator",
                "required": False,
                "default": "=",
                "description": "SQL operator: =, LIKE, ILIKE",
            },
            {
                "name": "environment",
                "required": False,
                "description": "Filter by environment",
            },
            {
                "name": "limit",
                "required": False,
                "description": "Maximum number of results",
            },
            {
                "name": "format",
                "required": False,
                "default": "table",
                "description": "Output format (table, json, csv)",
            },
        ],
    },
    "client-pattern": {
        "query": """
            SELECT 
                t.id as trace_id,
                t.task_id,
                t.code_execution_environment,
                t.started_at,
                (SELECT at_inner.agent_name FROM agent_traces at_inner WHERE at_inner.id = ANY(t.agent_trace_ids) LIMIT 1) as agent_name,
                (SELECT at_inner.langgraph_trace->'runs'->0->'metadata'->>'client_id' FROM agent_traces at_inner WHERE at_inner.id = ANY(t.agent_trace_ids) LIMIT 1) as client_id
            FROM executions t 
            WHERE EXISTS (
                SELECT 1 FROM agent_traces at_check 
                WHERE at_check.id = ANY(t.agent_trace_ids) 
                AND at_check.langgraph_trace->'runs'->0->'metadata'->>'client_id' LIKE '%{pattern}%'
            )
            {AND environment}
            ORDER BY t.started_at DESC
            LIMIT {limit}
        """,
        "description": "Search for traces by client_id pattern",
        "parameters": [
            {
                "name": "pattern",
                "required": True,
                "description": "Pattern to search for in client_id",
            },
            {
                "name": "limit",
                "required": False,
                "default": "100",
                "description": "Maximum number of results",
            },
            {
                "name": "environment",
                "required": False,
                "description": "Filter by environment",
            },
        ],
    },
    "benchmark-run-id": {
        "query": """
            SELECT 
                t.id as trace_id,
                t.trace_type,
                t.task_id,
                t.benchmark_run_id,
                t.agent_trace_ids,
                t.code_execution_environment,
                t.started_at,
                t.ended_at,
                t.duration_ms,
                t.source,
                t.verification_ids,
                -- Array of agent trace objects
                COALESCE(
                    (
                        SELECT jsonb_agg(
                            jsonb_build_object(
                                'id', at_inner.id,
                                'agent_name', at_inner.agent_name,
                                'trace_id', at_inner.trace_id,
                                'message_history', at_inner.message_history,
                                'tools', at_inner.tools,
                                'model', at_inner.model,
                                'langgraph_trace', at_inner.langgraph_trace,
                                'created_at', at_inner.created_at
                            )
                        )
                        FROM agent_traces at_inner
                        WHERE at_inner.id = ANY(t.agent_trace_ids)
                    ),
                    '[]'::jsonb
                ) as agent_traces,
                -- Aggregate verification scores
                ROUND(AVG(vr.score)::numeric, 2) as avg_verification_score,
                COUNT(vr.verification_id) as verification_count,
                ROUND(MIN(vr.score)::numeric, 2) as min_verification_score,
                ROUND(MAX(vr.score)::numeric, 2) as max_verification_score
            FROM executions t 
            LEFT JOIN verification_results vr ON t.id = vr.trace_id
            WHERE t.benchmark_run_id {operator} '{benchmark_run_id}'
            {AND environment}
            GROUP BY t.id, t.trace_type, t.task_id, t.benchmark_run_id, t.agent_trace_ids,
                     t.code_execution_environment, t.started_at, t.ended_at, t.duration_ms,
                     t.source, t.verification_ids
            ORDER BY t.started_at DESC
            {LIMIT limit}
        """,
        "description": "Search for traces by benchmark_run_id with full details",
        "parameters": [
            {
                "name": "benchmark_run_id",
                "required": True,
                "description": "The benchmark_run_id to search for",
            },
            {
                "name": "operator",
                "required": False,
                "default": "=",
                "description": "SQL operator: =, LIKE, ILIKE",
            },
            {
                "name": "environment",
                "required": False,
                "description": "Filter by environment",
            },
            {
                "name": "limit",
                "required": False,
                "description": "Maximum number of results",
            },
        ],
    },
    # Easy to add new aliases here
    "search": {
        "query": """
            SELECT 
                t.id as trace_id,
                t.task_id,
                t.benchmark_run_id,
                t.code_execution_environment,
                t.started_at,
                t.duration_ms,
                (SELECT at_inner.agent_name FROM agent_traces at_inner WHERE at_inner.id = ANY(t.agent_trace_ids) LIMIT 1) as agent_name,
                (SELECT at_inner.model FROM agent_traces at_inner WHERE at_inner.id = ANY(t.agent_trace_ids) LIMIT 1) as model
            FROM executions t 
            WHERE {field} {operator} '{value}'
            {AND environment}
            ORDER BY t.started_at DESC
            {LIMIT limit}
        """,
        "description": "Generic field search",
        "parameters": [
            {
                "name": "field",
                "required": True,
                "description": "Field to search (e.g., t.task_id, at.agent_name)",
            },
            {"name": "value", "required": True, "description": "Value to search for"},
            {
                "name": "operator",
                "required": False,
                "default": "=",
                "description": "SQL operator",
            },
            {
                "name": "environment",
                "required": False,
                "description": "Additional filter",
            },
            {
                "name": "limit",
                "required": False,
                "description": "Maximum number of results",
            },
        ],
    },
}


class AliasManager:
    """Manages database query aliases."""

    def __init__(self, config_path: Optional[Path] = None):
        """Initialize alias manager."""
        self.config_path = config_path or (Path.home() / ".ocean" / "aliases.toml")
        self.aliases: Dict[str, QueryAlias] = {}
        self._load_aliases()

    def _load_aliases(self):
        """Load built-in and user aliases."""
        # Load built-in aliases
        for name, data in BUILTIN_ALIASES.items():
            self.aliases[name] = QueryAlias.from_dict(name, data)

        # Load user aliases (can override built-ins)
        if self.config_path.exists():
            try:
                config = toml.load(self.config_path)
                for name, data in config.get("aliases", {}).items():
                    self.aliases[name] = QueryAlias.from_dict(name, data)
            except Exception as e:
                print(f"Warning: Failed to load aliases from {self.config_path}: {e}")

    def get_alias(self, name: str) -> Optional[QueryAlias]:
        """Get an alias by name."""
        return self.aliases.get(name)

    def list_aliases(self) -> List[QueryAlias]:
        """List all available aliases."""
        return list(self.aliases.values())

    def add_alias(
        self,
        name: str,
        query: str,
        description: str = "",
        parameters: Optional[List[Dict[str, Any]]] = None,
    ):
        """Add or update a user-defined alias."""
        params = []
        for p in parameters or []:
            params.append(
                Parameter(
                    name=p["name"],
                    description=p.get("description", ""),
                    required=p.get("required", True),
                    default=p.get("default"),
                )
            )

        self.aliases[name] = QueryAlias(name, query, description, params)
        self._save_user_aliases()

    def remove_alias(self, name: str) -> bool:
        """Remove a user-defined alias (cannot remove built-ins)."""
        if name in BUILTIN_ALIASES:
            return False

        if name in self.aliases:
            del self.aliases[name]
            self._save_user_aliases()
            return True
        return False

    def _save_user_aliases(self):
        """Save user-defined aliases to config file."""
        self.config_path.parent.mkdir(parents=True, exist_ok=True)

        config = {}
        if self.config_path.exists():
            config = toml.load(self.config_path)

        config["aliases"] = {}

        # Save only non-builtin aliases
        for name, alias in self.aliases.items():
            if name not in BUILTIN_ALIASES:
                config["aliases"][name] = {
                    "query": alias.query,
                    "description": alias.description,
                    "parameters": [
                        {
                            "name": p.name,
                            "description": p.description,
                            "required": p.required,
                            **({"default": p.default} if p.default is not None else {}),
                        }
                        for p in alias.parameters
                    ],
                }

        with open(self.config_path, "w") as f:
            toml.dump(config, f)
