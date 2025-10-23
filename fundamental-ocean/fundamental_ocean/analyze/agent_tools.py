#!/usr/bin/env python3
"""
Agent Tools - Core tools for the Kraken Agent system.

This module provides essential tools for research and analysis tasks,
implemented using LangChain StructuredTool for proper integration with LangGraph.
"""

import os
import logging
import json
import re
from typing import Any, Dict, List

from langchain_core.tools import StructuredTool
from google.cloud import storage
import openpyxl

logger = logging.getLogger(__name__)

def download_file_from_gcs(file_path: str, trace_id: str) -> str:
    """
    Download a file from Google Cloud Storage to the Modal volume.
    
    Args:
        file_path: Path in GCS
        trace_id: The trace ID to create a folder for
        
    Returns:
        Path to the downloaded file in the Modal volume
    """

    raw = os.environ.get("GCS_SERVICE_ACCOUNT_JSON")
    if not raw:
        return "Error: GCS_SERVICE_ACCOUNT_JSON environment variable not set"
        
    try:
        # Initialize GCS client with proper authentication
        client = storage.Client.from_service_account_info(json.loads(raw))
        bucket_name = "shortcut_bg_task"

        # Clean up the file path - remove /data/ prefix and leading slash
        clean_file_path = file_path.lstrip('/')
        if clean_file_path.startswith('data/'):
            clean_file_path = clean_file_path[5:]  # Remove 'data/' prefix
        
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(clean_file_path)
        
        data = blob.download_as_bytes()
        
        if len(data) == 0:
            return f"Error: Downloaded file is empty from GCS path: {clean_file_path}"

        # Create directory for this trace in the Modal volume
        os.makedirs(f"/data/kraken-data/traces/{trace_id}", exist_ok=True)

        modal_path = f"/data/kraken-data/traces/{trace_id}/{file_path.split('/')[-1]}"
        with open(modal_path, "wb") as f:
            f.write(data)
        
        # Verify the file was written correctly
        if not os.path.exists(modal_path):
            return f"Error: File was not created at {modal_path}"
        
        actual_size = os.path.getsize(modal_path)
        if actual_size != len(data):
            return f"Error: File size mismatch. Expected {len(data)} bytes, got {actual_size} bytes"
        
        return modal_path
    except Exception as e:
        logger.error(f"Error downloading file from GCS: {e}")
        return f"Error downloading file from GCS: {str(e)}"

def _query_excel_impl(query: str, file_path: str) -> str:
    """
    Internal implementation of query_excel.

    Args:
        query: Natural language description of what to analyze in the Excel file
        file_path: Path to the Excel file to query

    Returns:
        Result of executing the query against the Excel file as a string
    """
    try:
        # Validate file exists
        if not os.path.exists(file_path):
            return f"Error: File does not exist at {file_path}"
        
        # Check file size
        file_size = os.path.getsize(file_path)
        if file_size == 0:
            return f"Error: File is empty at {file_path}"
        
        # Load the workbook
        wb = openpyxl.load_workbook(file_path)
        if wb is None:
            return "Error: Failed to load Excel workbook - file may be corrupted"
        
        # Convert natural language query to Python code using LLM
        python_code = _convert_query_to_python(query, wb)
        
        # Create a safe execution environment with openpyxl available
        safe_globals = {
            'openpyxl': openpyxl,
            'wb': wb,
            'os': os,
            'len': len,
            'str': str,
            'int': int,
            'float': float,
            'list': list,
            'dict': dict,
            'tuple': tuple,
            'set': set,
            'bool': bool,
            'type': type,
            'isinstance': isinstance,
            'hasattr': hasattr,
            'getattr': getattr,
            'enumerate': enumerate,
            'zip': zip,
            'range': range,
            'min': min,
            'max': max,
            'sum': sum,
            'sorted': sorted,
            'reversed': reversed,
            'any': any,
            'all': all,
            'print': print,
        }
        
        # Execute the generated Python code and capture output
        try:
            import io
            import sys
            
            # Capture stdout
            old_stdout = sys.stdout
            sys.stdout = captured_output = io.StringIO()
            
            try:
                exec(python_code, safe_globals)
                output = captured_output.getvalue()
                
                if output.strip():
                    return f"Query Results:\n{output.strip()}"
                else:
                    return "Query executed successfully but produced no output."
                    
            finally:
                sys.stdout = old_stdout
                
        except Exception as exec_error:
            return f"Error executing generated code: {str(exec_error)}"
        
    except Exception as e:
        return f"Error querying Excel file: {str(e)}"

def query_excel(input_string: str) -> str:
    """
    Parse input string to extract query and file path, then execute query against Excel file.

    Args:
        input_string: String containing query and file path. File path starts with /data/kraken-data/traces/

    Returns:
        Result of executing the query against the Excel file as a string
    """
    logger.debug(f"INPUT: {input_string}")
    try:
        # Find the file path starting with /data/kraken-data/traces/
        import re
        file_path_match = re.search(r'/data/kraken-data/traces/[^\s]+', input_string)

        if not file_path_match:
            return "Error: Could not find file path starting with /data/kraken-data/traces/"

        file_path = file_path_match.group(0)

        # Extract query as everything before the file path
        query = input_string[:file_path_match.start()].strip()

        if not query:
            return "Error: No query found before file path"

        logger.debug(f"QUERY: {query}")
        logger.debug(f"FILE PATH: {file_path}")
        return _query_excel_impl(query, file_path)
        
    except Exception as e:
        return f"Error in query_excel: {str(e)}"

def _convert_query_to_python(natural_query: str, wb: Any) -> str:
    """
    Convert a natural language query to Python code using LLM.

    Args:
        natural_query: Natural language description of what to analyze
        wb: The openpyxl workbook object

    Returns:
        Python code string to execute
    """
    try:
        from langchain_anthropic import ChatAnthropic
        
        # Get basic info about the workbook
        sheet_names = wb.sheetnames
        active_sheet = wb.active
        dimensions = active_sheet.dimensions if active_sheet else "Unknown"
        
        # Create prompt for LLM
        prompt = f"""Convert this natural language query to Python code using openpyxl.

            Query: {natural_query}

            Workbook info:
            - Sheet names: {sheet_names}
            - Active sheet dimensions: {dimensions}

            Generate Python code that:
            1. Uses the workbook object 'wb' that's already loaded
            2. Analyzes the Excel file according to the query
            3. Prints the results clearly
            4. Is safe and doesn't modify the file

            Return ONLY the Python code, no explanations or markdown formatting."""

        # Use LLM to generate Python code
        llm = ChatAnthropic(model="claude-sonnet-4-5-20250929", temperature=0.1)
        response = llm.invoke(prompt)
        
        # Extract code from response
        code = response.content.strip()
        
        # Remove markdown code blocks if present
        if code.startswith("```python"):
            code = code[9:]
        if code.startswith("```"):
            code = code[3:]
        if code.endswith("```"):
            code = code[:-3]
        
        return code.strip()
        
    except Exception as e:
        # Fallback to basic query if LLM fails
        return f'print("Query: {natural_query}")\nprint("Sheet names:", wb.sheetnames)\nprint("Active sheet dimensions:", wb.active.dimensions)'
    
def parse_ocean_objects(data: Any) -> Any:
    """
    Parse Ocean objects and return the parsed data.

    Args:
        data: The data to parse (could be Ocean objects, dict, or other)

    Returns:
        Parsed data (dict, list, or string representation)
    """
    try:
        if hasattr(data, '__dict__'):
            if hasattr(data, 'to_dict'):
                return data.to_dict()
            elif hasattr(data, 'dict'):
                return data.dict()
            else:
                # Try to convert to dict manually
                parsed_data = {}
                for key, value in data.__dict__.items():
                    if not key.startswith('_'):
                        if hasattr(value, '__dict__'):
                            parsed_data[key] = parse_ocean_objects(value)
                        else:
                            parsed_data[key] = str(value)
                return parsed_data
        
        elif isinstance(data, (dict, list)):
            # It's already a dict or list
            return data
        
        else:
            # Fallback to string representation
            return str(data)
    except Exception as e:
        logger.error(f"Error parsing Ocean objects: {e}")
        return str(data)


def get_trace(trace_id: str) -> str:
    """
    Simple trace analysis - analyze the whole trace directly.
    """
    try:
        from fundamental_ocean.core.ocean import Ocean
        ocean = Ocean()
        
        clean_id = trace_id.strip()
        executions = ocean.executions.get(clean_id)
        ocean.close()
        if not executions:
            return f"No trace found with ID: {clean_id}"

        # Parse the trace to get message history
        parsed_trace = parse_ocean_objects(executions)
        
        mh = []
        agent_trace = parsed_trace["agent_trace"]
        mh = agent_trace.get("message_history", [])
        
        if not mh:
            return f"# Shortcut/Longcut Agent Failure Report\n\nTrace ID: {clean_id}\n\nNo message history found in trace."

        # Convert to simple text format for analysis
        trace_text = ""
        for i, item in enumerate(mh):
            # Handle different item types
            if isinstance(item, str):
                # Item is a string - treat as raw content
                trace_text += f"\n--- Turn {i+1} (raw) ---\n"
                trace_text += f"Content: {item}\n"
            elif isinstance(item, dict):
                # Item is a dictionary - extract role and content
                role = item.get("role", "unknown")
                content = item.get("content", "")
                
                trace_text += f"\n--- Turn {i+1} ({role}) ---\n"
                
                if isinstance(content, list):
                    for j, c in enumerate(content):
                        if isinstance(c, dict):
                            if c.get("type") == "text":
                                text_content = c.get('text', '')
                                trace_text += f"Text: {text_content}\n"
                            elif c.get("type") == "tool-call":
                                input_obj = c.get("input", {})
                                if "functionToExecute" in input_obj:
                                    code = input_obj['functionToExecute']
                                    trace_text += f"Code: {code}\n"
                            elif c.get("type") == "tool-result":
                                output = c.get("output", {})
                                if isinstance(output, dict):
                                    value = output.get("value", "")
                                else:
                                    value = str(output)
                                trace_text += f"Result: {value}\n"
                else:
                    trace_text += f"Content: {str(content)}\n"
            else:
                # Fallback for other types
                trace_text += f"\n--- Turn {i+1} ({type(item).__name__}) ---\n"
                trace_text += f"Content: {str(item)}\n"
        logger.info(f"TRACE TEXT: {trace_text}")
        if not trace_text.strip():
            return f"Trace ID: {clean_id}\n\nNo readable content found in trace."

        # Return raw trace text for agent to analyze
        header = f"Trace ID: {clean_id}\n\nTotal turns: {len(mh)}\n\n"
        return header + trace_text
        
    except Exception as e:
        logger.error(f"Error analyzing trace {trace_id}: {e}")
        import traceback
        logger.error(f"Full traceback: {traceback.format_exc()}")
        return f"Error analyzing trace: {str(e)}"


def get_file(trace_id: str, file_type: str) -> str:
    """
    Retrieve a file from a trace. This unified function handles golden, output, and diff files.

    Args:
        trace_id: The trace ID to retrieve the file from
        file_type: Type of file to retrieve - must be one of: "golden", "output", or "diff"

    Returns:
        Message string indicating where the file was downloaded or an error message
    """
    try:
        from fundamental_ocean.core.ocean import Ocean
        ocean = Ocean()

        # Strip whitespace to avoid issues with file names
        clean_trace_id = trace_id.strip()
        file_type = file_type.strip().lower()

        # Validate file_type
        if file_type not in ["golden", "output", "diff"]:
            return f"Invalid file_type '{file_type}'. Must be one of: golden, output, diff"

        executions = ocean.executions.get(clean_trace_id)
        ocean.close()
        if not executions:
            return f"No trace found with ID: {clean_trace_id}"

        # Extract file path based on file_type
        file_path = None
        file_name = None

        if file_type == "golden":
            if hasattr(executions, 'verifications') and executions.verifications:
                file_path = executions.verifications[0].metadata.get('golden_file')
                file_name = "golden file"
            else:
                return "No verifications found in trace"

        elif file_type == "output":
            if hasattr(executions, 'output_files') and executions.output_files:
                file_path = executions.output_files[0]
                file_name = "output file"
            else:
                return "No output files found in trace"

        elif file_type == "diff":
            if hasattr(executions, 'verifications') and executions.verifications:
                file_path = executions.verifications[0].metadata.get('annotated_output_file')
                file_name = "diff file"
            else:
                return "No verifications found in trace"

        if not file_path:
            return f"No {file_name} found in trace metadata"

        # Download file from GCS
        modal_path = download_file_from_gcs(file_path, clean_trace_id)

        # Check if download was successful
        if modal_path.startswith("Error"):
            return f"Failed to download {file_name}: {modal_path}"

        if not os.path.exists(modal_path):
            return f"Downloaded file does not exist: {modal_path}"

        # Check file size and permissions
        file_size = os.path.getsize(modal_path)
        if file_size == 0:
            return f"Downloaded file is empty: {modal_path}"

        try:
            wb = openpyxl.load_workbook(modal_path)
            if wb is None:
                return "Failed to load Excel workbook - file may be corrupted"

            sheet = wb.active
            if sheet is None:
                return "Failed to access active sheet in Excel workbook"

            return f"{file_name.capitalize()} downloaded successfully to: {modal_path}"

        except Exception as e:
            return f"Error reading Excel file {modal_path}: {str(e)}"

    except Exception as e:
        logger.error(f"Error retrieving {file_type} file for trace {trace_id}: {e}")
        return f"Error retrieving {file_type} file: {str(e)}"


# ===== TOOL REGISTRY =====

# Create the tools
get_trace_tool = StructuredTool.from_function(
    func=get_trace,
    name="get_trace",
    description=(
        "Retrieve raw trace data from Ocean. Returns the trace execution history in readable text format "
        "showing all turns with user messages, agent actions, tool calls, and results. "
        "Use this to get the complete trace data that you will then analyze."
    )
)

get_file_tool = StructuredTool.from_function(
    func=get_file,
    name="get_file",
    description=(
        "Download a file from a trace. Takes two parameters: trace_id and file_type. "
        "file_type must be one of: 'golden' (reference file), 'output' (agent-generated file), or 'diff' (annotated differences). "
        "Returns the path where the file was downloaded. Call this tool 3 times with different file_type values to get all files."
    )
)

query_excel_tool = StructuredTool.from_function(
    func=query_excel,
    name="query_excel",
    description="Execute a natural language query against an Excel file. Takes a single string with format 'query /data/kraken-data/path/to/file.xlsx'. Converts the query to Python code automatically."
)
