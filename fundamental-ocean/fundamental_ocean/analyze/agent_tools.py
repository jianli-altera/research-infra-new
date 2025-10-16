#!/usr/bin/env python3
"""
Agent Tools - Core tools for the Kraken Agent system.

This module provides essential tools for research and analysis tasks,
implemented using LangChain StructuredTool for proper integration with LangGraph.
"""

import json
import logging
import os
import subprocess
import re
from dataclasses import asdict
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.tools import StructuredTool
import json, re
from pathlib import Path
import importlib, inspect

_models = importlib.import_module("fundamental_ocean.models")

if hasattr(_models, "__all__"):
    ALLOWED_NAMES = tuple(_models.__all__)
else:
    ALLOWED_NAMES = tuple(
        n for n, v in vars(_models).items()
        if inspect.isclass(v) and v.__module__ == _models.__name__
    )

# Build a minimal, safe eval namespace
EVAL_NS = {name: getattr(_models, name) for name in ALLOWED_NAMES}
EVAL_NS["__builtins__"] = {}

# Precompiled regex for e.g. Task(...), RepoData(...), etc., across multiple lines
OBJ_RE = re.compile(r'(' + '|'.join(re.escape(n) for n in ALLOWED_NAMES) + r')\s*\(.*\)', re.DOTALL)


logger = logging.getLogger(__name__)


class FileType(Enum):
    """Enum for file types to ensure type safety."""
    DATA = "data"
    REPORT = "report"


def get_file_path(base_path: str, file_type: FileType, task_id: Optional[str] = None) -> Path:
    """
    Helper function to construct file paths based on file type and task ID.
    
    Args:
        base_path: Base directory path
        file_type: Type of file (data or report)
        task_id: Optional task ID for task-specific files
        
    Returns:
        Path object for the target file
    """
    # Get the search path and add the appropriate filename
    search_path = get_search_path(base_path, file_type, task_id)
    
    # Data files are always .json, report files are always .md
    filename = "data.json" if file_type == FileType.DATA else "report.md"
    
    # For summary files, add the summary subdirectory
    if not task_id:
        return search_path / "summary" / filename
    else:
        return search_path / filename


def get_search_path(base_path: str, file_type: FileType, task_id: Optional[str] = None) -> Path:
    """
    Helper function to construct search paths for listing files.
    
    Args:
        base_path: Base directory path
        file_type: Type of file (data or report)
        task_id: Optional task ID for task-specific directories
        
    Returns:
        Path object for the search directory
    """
    if file_type == FileType.DATA and task_id:
        return Path(base_path) / "data" / "tasks" / task_id
    elif file_type == FileType.DATA:
        return Path(base_path) / "data"
    elif file_type == FileType.REPORT and task_id:
        return Path(base_path) / "report" / "tasks" / task_id
    else:  # report summary
        return Path(base_path) / "report"


def get_modal_volume_path(benchmark_run_id: str) -> str:
    """Get the Modal volume path for a benchmark run, organized by benchmark/run."""
    return f"/data/benchmarks/{benchmark_run_id}"


def ensure_modal_volume_directory(benchmark_run_id: str) -> str:
    """Ensure the Modal volume directory exists for a benchmark run."""
    volume_path = get_modal_volume_path(benchmark_run_id)
    os.makedirs(volume_path, exist_ok=True)
    return volume_path


# ===== TOOL IMPLEMENTATIONS =====

def write_file(content: str, directory: str, file_type: FileType = FileType.REPORT, task_id: str = None) -> str:
    """Write content to a file with simplified directory organization."""
    base_path = ensure_modal_volume_directory(directory)
    file_path = get_file_path(base_path, file_type, task_id)
    file_path.parent.mkdir(parents=True, exist_ok=True)

    if file_type == FileType.DATA:
        m = OBJ_RE.search(content)
        if not m:
            try:
                parsed = json.loads(content)
            except json.JSONDecodeError:
                raise ValueError("No allowed Pydantic model constructor found in content and content is not valid JSON.")
            json_content = json.dumps(parsed, indent=2)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(json_content)
            return f"Wrote {len(json_content)} chars (JSON) to {file_path}"

        obj_repr = m.group(0)
        model_obj = eval(obj_repr, EVAL_NS)  # evaluated instance of the allowed model

        payload = model_obj.model_dump()
        json_content = json.dumps(payload, indent=2)

        with open(file_path, "w", encoding="utf-8") as f:
            f.write(json_content)

        return f"Wrote {len(json_content)} chars (JSON from {model_obj.__class__.__name__}) to {file_path}"

    # Non-DATA files: write as-is
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)
    return f"Wrote {len(content)} chars (Markdown) to {file_path}"

def list_files(directory: str, file_type: FileType = None, task_id: str = None) -> str:
    """List files in simplified directory organization."""
    base_path = get_modal_volume_path(directory)
    
    if file_type:
        search_path = get_search_path(base_path, file_type, task_id)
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

def read_file(directory: str, file_type: FileType = FileType.REPORT, task_id: str = None) -> str:
    """Read content from a file with simplified directory organization."""
    base_path = get_modal_volume_path(directory)
    
    file_path = get_file_path(base_path, file_type, task_id)
    
    # Workaround to adjust runs for multiple trials
    if not file_path.exists():
        task_id = task_id + "_run_1"
        file_path = get_file_path(base_path, file_type, task_id)
        if not file_path.exists():
            return f"ERROR: File not found: {file_path}"
    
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

# Global cache to store seen content across all grep calls
_grep_cache = set()

def normalize_content_for_dedup(text):
    """Normalize text for better deduplication by removing extra whitespace."""
    if not isinstance(text, str):
        return str(text)
    
    # Strip leading/trailing whitespace and normalize internal whitespace
    normalized = text.strip()
    import re
    # Replace multiple whitespace with single space
    normalized = re.sub(r'\s+', ' ', normalized)
    return normalized

def grep(pattern: str, benchmark_run_id: str, file_type: FileType = FileType.DATA, task_id: str = None) -> str:
    """Search for a pattern in a file using grep-like functionality."""
    import json
    
    base_path = get_modal_volume_path(benchmark_run_id)
    
    file_path = get_file_path(base_path, file_type, task_id)
    
    # Workaround to adjust runs for multiple trials
    if not file_path.exists():
        task_id = task_id + "_run_1"
        file_path = get_file_path(base_path, file_type, task_id)
        if not file_path.exists():
            return f"ERROR: File not found: {file_path}"

    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            data = json.loads(content)
            matches = search_json_object(data, pattern)
            
            # Filter out already seen content based on normalized content value
            new_matches = []
            for match in matches:
                # Extract just the content part after the colon for deduplication
                if ":" in match:
                    content_part = match.split(":", 1)[1].strip()
                    # Normalize content for better deduplication
                    normalized_content = normalize_content_for_dedup(content_part)
                    if normalized_content not in _grep_cache:
                        _grep_cache.add(normalized_content)
                        new_matches.append(match)
                else:
                    # If no colon, use the full match
                    normalized_match = normalize_content_for_dedup(match)
                    if normalized_match not in _grep_cache:
                        _grep_cache.add(normalized_match)
                        new_matches.append(match)
            
            if new_matches:
                return f"Found {len(new_matches)} new matches in JSON data:\n" + "\n".join(new_matches)
            elif matches:
                return f"Found {len(matches)} matches in JSON data (all previously seen)"
            else:
                return f"No matches found for pattern '{pattern}' in JSON data"
            
    except Exception as e:
        logger.error(f"Error in grep tool: {str(e)}")
        return f"Error in grep tool: {str(e)}"


def search_json_object(obj, pattern, path=""):
    """Recursively search for a pattern in a JSON object."""
    results = []
    
    if isinstance(obj, dict):
        for key, value in obj.items():
            current_path = f"{path}.{key}" if path else key
            
            # Check key
            if pattern.lower() in key.lower():
                results.append(f"{current_path}: {value}")
            
            # Check value
            if isinstance(value, str) and pattern.lower() in value.lower():
                results.append(f"{current_path}: {value}")
            
            # Recursively search nested objects
            if isinstance(value, (dict, list)):
                results.extend(search_json_object(value, pattern, current_path))
                
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            current_path = f"{path}[{i}]"
            if isinstance(item, (dict, list)):
                results.extend(search_json_object(item, pattern, current_path))
            elif isinstance(item, str) and pattern.lower() in item.lower():
                results.append(f"{current_path}: {item}")
    
    return results

# ===== TOOL REGISTRY =====

TOOLS = {
    "write_file": StructuredTool.from_function(func=write_file),
    "list_files": StructuredTool.from_function(func=list_files),
    "read_file": StructuredTool.from_function(func=read_file),
    "run_code": StructuredTool.from_function(func=run_code),
    "grep": StructuredTool.from_function(func=grep)
}