#!/usr/bin/env python3
"""Tools for the Ocean Agent."""

from typing import List, Dict, Any, Optional
from langchain_core.tools import tool


class DatabaseTools:
    """Database-related tools for the Ocean Agent."""
    
    def __init__(self, ocean_db):
        self.ocean_db = ocean_db
    
    def _get_database_schema(self) -> str:
        """Get the current database schema dynamically."""
        schema_query = """
        SELECT
          t.table_schema,
          t.table_name,
          t.table_type,
          c.ordinal_position AS col_pos,
          c.column_name,
          c.data_type,
          c.udt_name,
          c.is_nullable,
          c.column_default,
          c.character_maximum_length,
          c.numeric_precision,
          c.numeric_scale
        FROM information_schema.tables AS t
        LEFT JOIN information_schema.columns AS c
          ON c.table_schema = t.table_schema
         AND c.table_name   = t.table_name
        WHERE t.table_schema NOT IN ('pg_catalog', 'information_schema')
        ORDER BY t.table_schema, t.table_name, c.ordinal_position NULLS LAST;
        """
        
        try:
            schema_data = self.ocean_db.execute_raw_query(schema_query)
            return self._format_schema_for_context(schema_data)
        except Exception as e:
            return f"Error fetching schema: {str(e)}"

    def _format_schema_for_context(self, schema_data: List[Dict[str, Any]]) -> str:
        """Format schema data for LLM context."""
        if not schema_data:
            return "No schema data available"
        
        # Group by table
        tables = {}
        for row in schema_data:
            table_name = f"{row['table_schema']}.{row['table_name']}"
            if table_name not in tables:
                tables[table_name] = {
                    'table_type': row['table_type'],
                    'columns': []
                }
            
            if row['column_name']:  # Only add if column exists
                tables[table_name]['columns'].append({
                    'name': row['column_name'],
                    'type': row['data_type'],
                    'nullable': row['is_nullable'] == 'YES',
                    'max_length': row['character_maximum_length'],
                    'precision': row['numeric_precision'],
                    'scale': row['numeric_scale']
                })
        
        # Format as markdown table
        schema_text = "# Database Schema\n\n"
        for table_name, table_info in tables.items():
            schema_text += f"## {table_name} ({table_info['table_type']})\n\n"
            schema_text += "| Column | Type | Nullable | Max Length | Precision | Scale |\n"
            schema_text += "|--------|------|----------|------------|-----------|-------|\n"
            
            for col in table_info['columns']:
                max_len = col['max_length'] if col['max_length'] else ''
                precision = col['precision'] if col['precision'] else ''
                scale = col['scale'] if col['scale'] else ''
                schema_text += f"| {col['name']} | {col['type']} | {col['nullable']} | {max_len} | {precision} | {scale} |\n"
            schema_text += "\n"
        
        return schema_text

    def _strip_sql_fences(self, text: str) -> str:
        """Remove SQL code fences from text."""
        import re
        # Remove ```sql ... ``` or ``` ... ``` patterns
        text = re.sub(r'```sql\s*\n?(.*?)\n?```', r'\1', text, flags=re.DOTALL)
        text = re.sub(r'```\s*\n?(.*?)\n?```', r'\1', text, flags=re.DOTALL)
        return text.strip()

    def _generate_sql_query(self, natural_language_query: str, previous_error: Optional[str] = None) -> str:
        """Generate SQL query from natural language using LLM."""
        schema = self._get_database_schema()
        
        prompt = f"""You are a SQL expert. Generate a PostgreSQL query based on the natural language request.

Database Schema:
{schema}

Natural Language Query: {natural_language_query}

{f"Previous Error (if any): {previous_error}" if previous_error else ""}

Instructions:
1. Generate a valid PostgreSQL query
2. Use proper table and column names from the schema
3. Include appropriate JOINs when needed
4. Use proper WHERE clauses for filtering
5. Return ONLY the SQL query, no explanations or markdown formatting
6. For benchmark analysis, always filter by benchmark_run_id when relevant tables are used

SQL Query:"""

        # Use the LLM to generate SQL
        from langchain_anthropic import ChatAnthropic
        from langchain_openai import ChatOpenAI
        
        # Determine which LLM to use (this should be passed in, but for now we'll use a default)
        llm = ChatAnthropic(model="claude-3-5-sonnet-20241022", temperature=0.1)
        
        response = llm.invoke(prompt)
        return self._strip_sql_fences(response.content)

    def _execute_sql_with_retry(self, natural_language_query: str, max_retries: int = 3) -> str:
        """Execute SQL query with retry logic."""
        import json
        
        for attempt in range(max_retries):
            try:
                # Generate SQL query
                sql_query = self._generate_sql_query(natural_language_query)
                
                # Execute the query
                results = self.ocean_db.execute_raw_query(sql_query)
                
                # Format results
                return json.dumps({
                    "success": True,
                    "sql_query": sql_query,
                    "results": results,
                    "row_count": len(results),
                    "attempt": attempt + 1
                }, indent=2)
                
            except Exception as e:
                error_msg = str(e)
                if attempt < max_retries - 1:
                    # Try to generate a corrected query
                    sql_query = self._generate_sql_query(natural_language_query, error_msg)
                else:
                    # Final attempt failed
                    return json.dumps({
                        "success": False,
                        "error": error_msg,
                        "sql_query": sql_query if 'sql_query' in locals() else "Failed to generate",
                        "attempt": attempt + 1
                    }, indent=2)

    def make_run_sql_tool(self):
        """Create the run_sql tool."""
        @tool("run_sql")
        def _run_sql(natural_language_query: str) -> str:
            """Run a SQL query against the Ocean database using natural language.
            
            Returns a JSON string with results and diagnostics.
            
            Args:
                natural_language_query: Natural language description of the query to run
                
            Returns:
                JSON string containing query results and metadata
            """
            return self._execute_sql_with_retry(natural_language_query)
        return _run_sql
