"""Database query aliases for Ocean CLI.

This module provides a configuration-based alias system for commonly used database queries.
"""

from pathlib import Path
from typing import Dict, Optional, Any, List
import toml
import re


class QueryAlias:
    """Represents a single query alias."""

    def __init__(
        self,
        name: str,
        query: str,
        description: str = "",
        parameters: Optional[List[Dict[str, Any]]] = None,
    ):
        self.name = name
        self.query = query
        self.description = description
        self.parameters = parameters or []

    def format_query(self, **kwargs) -> str:
        """Format the query with provided parameters."""
        # First, handle any conditional logic in the query
        query = self.query

        # Handle optional WHERE clauses like {WHERE environment}
        for match in re.finditer(r"\{WHERE\s+(\w+)\}", query):
            param_name = match.group(1)
            if param_name in kwargs and kwargs[param_name]:
                # Replace with the WHERE clause
                where_clause = f"WHERE {kwargs[param_name]}"
                query = query.replace(match.group(0), where_clause)
            else:
                # Remove the placeholder
                query = query.replace(match.group(0), "")

        # Handle optional AND clauses like {AND environment}
        for match in re.finditer(r"\{AND\s+(\w+)\}", query):
            param_name = match.group(1)
            if param_name in kwargs and kwargs[param_name]:
                # Replace with the AND clause
                and_clause = f"AND {kwargs[param_name]}"
                query = query.replace(match.group(0), and_clause)
            else:
                # Remove the placeholder
                query = query.replace(match.group(0), "")

        # Now format regular parameters
        return query.format(**kwargs)

    def get_required_params(self) -> List[str]:
        """Get list of required parameters."""
        return [p["name"] for p in self.parameters if p.get("required", True)]

    def get_optional_params(self) -> List[str]:
        """Get list of optional parameters."""
        return [p["name"] for p in self.parameters if not p.get("required", True)]


class AliasManager:
    """Manages database query aliases."""

    def __init__(self, config_path: Optional[Path] = None):
        """Initialize alias manager.

        Args:
            config_path: Path to aliases config file. If None, uses ~/.ocean/aliases.toml
        """
        if config_path is None:
            config_path = Path.home() / ".ocean" / "aliases.toml"

        self.config_path = config_path
        self.aliases: Dict[str, QueryAlias] = {}
        self._load_aliases()

    def _load_aliases(self):
        """Load aliases from config file."""
        # First load built-in aliases
        self._load_builtin_aliases()

        # Then load user aliases (which can override built-ins)
        if self.config_path.exists():
            try:
                config = toml.load(self.config_path)
                for name, alias_data in config.get("aliases", {}).items():
                    self.aliases[name] = QueryAlias(
                        name=name,
                        query=alias_data["query"],
                        description=alias_data.get("description", ""),
                        parameters=alias_data.get("parameters", []),
                    )
            except Exception as e:
                print(f"Warning: Failed to load aliases from {self.config_path}: {e}")

    def _load_builtin_aliases(self):
        """Load built-in aliases."""
        # Client ID search
        self.aliases["client-id"] = QueryAlias(
            name="client-id",
            query="""
                SELECT 
                    t.id as trace_id,
                    t.task_id,
                    t.code_execution_environment,
                    t.started_at,
                    at.agent_name,
                    at.langgraph_trace->'runs'->0->'metadata'->>'client_id' as client_id
                FROM traces t 
                JOIN agent_traces at ON t.agent_trace_id = at.id 
                WHERE at.langgraph_trace->'runs'->0->'metadata'->>'client_id' {operator} '{client_id}'
                {AND environment}
                ORDER BY t.started_at DESC
            """,
            description="Search for traces by client_id",
            parameters=[
                {
                    "name": "client_id",
                    "required": True,
                    "description": "The client_id to search for (supports wildcards with LIKE)",
                },
                {
                    "name": "operator",
                    "required": False,
                    "default": "=",
                    "description": "SQL operator: = (exact), LIKE (pattern), ILIKE (case-insensitive pattern)",
                },
                {
                    "name": "environment",
                    "required": False,
                    "description": "Filter by environment (e.g., \"t.code_execution_environment = 'excel'\")",
                },
            ],
        )

        # Client ID pattern search
        self.aliases["client-pattern"] = QueryAlias(
            name="client-pattern",
            query="""
                SELECT 
                    t.id as trace_id,
                    t.task_id,
                    t.code_execution_environment,
                    t.started_at,
                    at.agent_name,
                    at.langgraph_trace->'runs'->0->'metadata'->>'client_id' as client_id
                FROM traces t 
                JOIN agent_traces at ON t.agent_trace_id = at.id 
                WHERE at.langgraph_trace->'runs'->0->'metadata'->>'client_id' LIKE '%{pattern}%'
                {AND environment}
                ORDER BY t.started_at DESC
                LIMIT {limit}
            """,
            description="Search for traces by client_id pattern",
            parameters=[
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
        )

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
        """Add or update an alias."""
        self.aliases[name] = QueryAlias(name, query, description, parameters)
        self._save_user_aliases()

    def remove_alias(self, name: str) -> bool:
        """Remove a user-defined alias."""
        # Don't allow removing built-in aliases
        builtin_aliases = [
            "client-id",
            "client-pattern",
        ]
        if name in builtin_aliases:
            return False

        if name in self.aliases:
            del self.aliases[name]
            self._save_user_aliases()
            return True
        return False

    def _save_user_aliases(self):
        """Save user-defined aliases to config file."""
        # Ensure directory exists
        self.config_path.parent.mkdir(parents=True, exist_ok=True)

        # Load existing config or create new
        if self.config_path.exists():
            config = toml.load(self.config_path)
        else:
            config = {}

        # Update aliases section
        config["aliases"] = {}

        # Save only non-builtin aliases
        builtin_aliases = [
            "client-id",
            "client-pattern",
        ]
        for name, alias in self.aliases.items():
            if name not in builtin_aliases:
                config["aliases"][name] = {
                    "query": alias.query,
                    "description": alias.description,
                    "parameters": alias.parameters,
                }

        # Write to file
        with open(self.config_path, "w") as f:
            toml.dump(config, f)
