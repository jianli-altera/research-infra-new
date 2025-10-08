#!/usr/bin/env python3
"""
Agent Tools - Core tools for the Kraken Agent system.

This module provides essential tools for research and analysis tasks,
implemented using LangChain StructuredTool for proper integration with LangGraph.
"""

import logging
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.tools import StructuredTool

logger = logging.getLogger(__name__)

def get_modal_volume_path(benchmark_run_id: str) -> str:
    """Get the Modal volume path for a benchmark run, organized by benchmark/run."""
    return f"/data/benchmarks/{benchmark_run_id}"


def ensure_modal_volume_directory(benchmark_run_id: str) -> str:
    """Ensure the Modal volume directory exists for a benchmark run."""
    volume_path = get_modal_volume_path(benchmark_run_id)
    os.makedirs(volume_path, exist_ok=True)
    return volume_path


# ===== TOOL IMPLEMENTATIONS =====

def write_file(content: str, directory: str, file_type: str = "report", task_id: str = None) -> str:
    """Write content to a file with simplified directory organization."""
    base_path = ensure_modal_volume_directory(directory)
    
    if file_type == "data" and task_id:
        file_path = Path(base_path) / "data" / "tasks" / task_id / "data.md"
    elif file_type == "data":
        file_path = Path(base_path) / "data" / "summary" / "data.md"
    elif file_type == "report" and task_id:
        file_path = Path(base_path) / "report" / "tasks" / task_id / "report.md"
    else:  # report summary
        file_path = Path(base_path) / "report" / "summary" / "report.md"
    
    file_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(content)
        
    return f"Successfully wrote {len(content)} characters to {file_path}"

def list_files(directory: str, file_type: str = None, task_id: str = None) -> str:
    """List files in simplified directory organization."""
    base_path = get_modal_volume_path(directory)
    
    if file_type == "data" and task_id:
        search_path = Path(base_path) / "data" / "tasks" / task_id
    elif file_type == "data":
        search_path = Path(base_path) / "data"
    elif file_type == "report" and task_id:
        search_path = Path(base_path) / "report" / "tasks" / task_id
    elif file_type == "report":
        search_path = Path(base_path) / "report"
    else:
        search_path = Path(base_path)
    
    if not search_path.exists():
        return f"No files found in {search_path}"
    
    files = []
    for root, dirs, filenames in os.walk(search_path):
        level = root.replace(str(search_path), '').count(os.sep)
        indent = ' ' * 4 * level
        if level > 0:
            files.append(f"{indent}{os.path.basename(root)}/")
        subindent = ' ' * 4 * (level + 1)
        for filename in filenames:
            files.append(f"{subindent}{filename}")
    
    return f"Files in {search_path}:\n" + "\n".join(files) if files else f"No files found in {search_path}"

def read_file(directory: str, file_type: str = "report", task_id: str = None) -> str:
    """Read content from a file with simplified directory organization."""
    base_path = get_modal_volume_path(directory)
    
    if file_type == "data" and task_id:
        file_path = Path(base_path) / "data" / "tasks" / task_id / "data.md"
    elif file_type == "data":
        file_path = Path(base_path) / "data" / "summary" / "data.md"
    elif file_type == "report" and task_id:
        file_path = Path(base_path) / "report" / "tasks" / task_id / "report.md"
    else:  # report summary
        file_path = Path(base_path) / "report" / "summary" / "report.md"
    
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
        
    return f"File Contents:\n```\n{content}\n```"

# Global persistent Python process
_persistent_python_process = None

def run_code(code: str) -> str:
    """Execute Python code and return the output with persistent session support."""
    global _persistent_python_process
    
    try:
        # Start persistent Python process if not already running
        if _persistent_python_process is None or _persistent_python_process.poll() is not None:
            _persistent_python_process = subprocess.Popen(
                ["python3", "-i"],  # Interactive mode
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=0
            )
            logger.info("Started persistent Python process")
        
        # Send code to the persistent process
        _persistent_python_process.stdin.write(code + "\n")
        _persistent_python_process.stdin.write("print('---END_OF_OUTPUT---')\n")
        _persistent_python_process.stdin.flush()
        
        # Read output until we see our end marker
        output_lines = []
        error_lines = []
        
        # Read from stdout
        while True:
            line = _persistent_python_process.stdout.readline()
            if not line:
                break
            if line.strip() == "---END_OF_OUTPUT---":
                break
            output_lines.append(line.rstrip())
        
        # Read any remaining stderr
        try:
            _persistent_python_process.stderr.setblocking(False)
            while True:
                error_line = _persistent_python_process.stderr.readline()
                if not error_line:
                    break
                error_lines.append(error_line.rstrip())
        except:
            pass  # No more stderr data
        
        # Format output
        stdout_text = "\n".join(output_lines) if output_lines else ""
        stderr_text = "\n".join(error_lines) if error_lines else ""
        
        output = f"Stdout:\n{stdout_text}"
        if stderr_text:
            output += f"\nStderr:\n{stderr_text}"
        
        return output
        
    except Exception as e:
        logger.error(f"Error in persistent Python process: {e}")
        return f"Error executing code: {str(e)}"

def grep(pattern: str, directory: str, file_type: str = "data", task_id: str = None) -> str:
    """Search for a pattern in a file using grep-like functionality."""
    # Import Ocean models for proper object handling
    from fundamental_ocean.models import BenchmarkExecutionResponse, AgentTrace, VerificationResultResponse
    
    base_path = get_modal_volume_path(directory)
    
    if file_type == "data" and task_id:
        file_path = Path(base_path) / "data" / "tasks" / task_id / "data.md"
    elif file_type == "data":
        file_path = Path(base_path) / "data" / "summary" / "data.md"
    elif file_type == "report" and task_id:
        file_path = Path(base_path) / "report" / "tasks" / task_id / "report.md"
    else:  # report summary
        file_path = Path(base_path) / "report" / "summary" / "report.md"
    
    if not file_path.exists():
        return f"ERROR: File not found: {file_path}"
    
    # Read file and search for pattern with JSON parsing support
    matches = []
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            
            # Check if content contains BenchmarkExecutionResponse
            if "BenchmarkExecutionResponse" in content:
                try:
                    # Find the BenchmarkExecutionResponse object in the content
                    response_start = content.find("BenchmarkExecutionResponse(")
                    if response_start != -1:
                        # Find the end of the response object
                        paren_count = 0
                        start_pos = response_start + len("BenchmarkExecutionResponse(")
                        end_pos = start_pos
                        
                        for i, char in enumerate(content[start_pos:], start_pos):
                            if char == '(':
                                paren_count += 1
                            elif char == ')':
                                paren_count -= 1
                                if paren_count == -1:
                                    end_pos = i
                                    break
                        
                        # Extract the response object string
                        response_str = content[response_start:end_pos+1]
                        
                        # Create a safe namespace with the required classes
                        namespace = {
                            'BenchmarkExecutionResponse': BenchmarkExecutionResponse,
                            'AgentTrace': AgentTrace,
                            'VerificationResultResponse': VerificationResultResponse,
                            '__builtins__': {}
                        }
                        
                        # Evaluate the object to get the actual Pydantic instance
                        benchmark_response = eval(response_str, namespace)
                        
                        # Search using the actual Pydantic object
                        def search_pydantic_object(obj, pattern, path=""):
                            results = []
                            
                            if hasattr(obj, 'model_dump'):
                                # It's a Pydantic model
                                data = obj.model_dump()
                                for field_name, field_value in data.items():
                                    current_path = f"{path}.{field_name}" if path else field_name
                                    
                                    # Check field name
                                    if pattern.lower() in field_name.lower():
                                        results.append(f"{current_path}: {field_value}")
                                    
                                    # Check field value
                                    if isinstance(field_value, str) and pattern.lower() in field_value.lower():
                                        results.append(f"{current_path}: {field_value}")
                                    
                                    # Recursively search nested objects
                                    if isinstance(field_value, dict):
                                        results.extend(search_pydantic_object(field_value, pattern, current_path))
                                    elif isinstance(field_value, list):
                                        for i, item in enumerate(field_value):
                                            if hasattr(item, 'model_dump') or isinstance(item, dict):
                                                results.extend(search_pydantic_object(item, pattern, f"{current_path}[{i}]"))
                            elif isinstance(obj, dict):
                                # Regular dict
                                for key, value in obj.items():
                                    current_path = f"{path}.{key}" if path else key
                                    if pattern.lower() in key.lower():
                                        results.append(f"{current_path}: {value}")
                                    if isinstance(value, str) and pattern.lower() in value.lower():
                                        results.append(f"{current_path}: {value}")
                                    if isinstance(value, (dict, list)):
                                        results.extend(search_pydantic_object(value, pattern, current_path))
                            elif isinstance(obj, list):
                                for i, item in enumerate(obj):
                                    current_path = f"{path}[{i}]"
                                    if hasattr(item, 'model_dump') or isinstance(item, (dict, list)):
                                        results.extend(search_pydantic_object(item, pattern, current_path))
                            
                            return results
                        
                        pydantic_matches = search_pydantic_object(benchmark_response, pattern)
                        if pydantic_matches:
                            return f"Found {len(pydantic_matches)} matches in BenchmarkExecutionResponse object:\n" + "\n".join(pydantic_matches)
                                
                except (NameError, SyntaxError, ValueError, IndexError, Exception) as e:
                    # If object evaluation fails, fall back to text search
                    if pattern.lower() in content.lower():
                        lines = content.split('\n')
                        matching_lines = []
                        for line_num, line in enumerate(lines, 1):
                            if pattern.lower() in line.lower():
                                matching_lines.append(f"{line_num}: {line.strip()}")
                        
                        if matching_lines:
                            return f"Found {len(matching_lines)} matches (text fallback):\n" + "\n".join(matching_lines)
            
            # Simple text search for patterns
            lines = content.split('\n')
            for line_num, line in enumerate(lines, 1):
                if pattern.lower() in line.lower():
                    matches.append(f"{line_num}: {line.rstrip()}")
            
            if matches:
                result = f"Found {len(matches)} matches for pattern '{pattern}':\n\n"
                result += "\n".join(matches)
                return result
            else:
                return f"No matches found for pattern '{pattern}'"
            
    except Exception as e:
        logger.error(f"Error in grep tool: {str(e)}")
        return f"Error in grep tool: {str(e)}"

# ===== TOOL REGISTRY =====

TOOLS = {
    "write_file": StructuredTool.from_function(func=write_file),
    "list_files": StructuredTool.from_function(func=list_files),
    "read_file": StructuredTool.from_function(func=read_file),
    "run_code": StructuredTool.from_function(func=run_code),
    "grep": StructuredTool.from_function(func=grep)
}