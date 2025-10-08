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

def write_file(content: str, filename: str, benchmark_run_id: str = None, directory: str = None) -> str:
    """Write content to a file. Saves to Modal volume"""
    try:
        # Check if we're running on Modal
        if not os.path.exists("/data"):
            error_msg = "ERROR: Not running on Modal. File operations are only supported on Modal platform."
            logger.error(error_msg)
            return error_msg
        
        if benchmark_run_id:
            # Use Modal volume path: /data/benchmarks/<benchmark_run_id>/
            volume_path = ensure_modal_volume_directory(benchmark_run_id)
            file_path = Path(volume_path) / filename
            logger.info(f"Writing to Modal volume: {file_path} ({len(content)} characters)")
        elif directory:
            # Handle directory parameter - Modal only
            if not directory.startswith("/data"):
                # Extract benchmark_run_id from directory path or use as-is
                if "/" in directory:
                    # Extract benchmark_run_id from path like "fundamental_ocean/analyze/files/benchmark_id"
                    benchmark_run_id = directory.split("/")[-1]
                else:
                    benchmark_run_id = directory
                
                volume_path = get_modal_volume_path(benchmark_run_id)
                directory = volume_path
                logger.info(f"Writing to Modal volume path: {directory}")
            else:
                logger.info(f"Writing to provided Modal path: {directory}")
            
            file_path = Path(directory) / filename
        else:
            error_msg = "ERROR: No benchmark_run_id or directory provided"
            logger.error(error_msg)
            return error_msg
        
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(content)
            
        return f"Successfully wrote {len(content)} characters to {file_path}"
            
    except Exception as e:
        error_msg = f"ERROR: Failed to write file {filename}: {str(e)}"
        if benchmark_run_id:
            try:
                volume_path = get_modal_volume_path(benchmark_run_id)
                error_msg += f"\nVolume path: {volume_path}\nVolume exists: {os.path.exists(volume_path)}"
            except:
                pass
        logger.error(error_msg)
        return error_msg

def list_files(directory: str = ".") -> str:
    """List all files in the specified directory. Only works on Modal volume - no local filesystem fallback."""
    try:
        # Check if we're running on Modal
        if not os.path.exists("/data"):
            error_msg = "ERROR: Not running on Modal. File operations are only supported on Modal platform."
            logger.error(error_msg)
            return error_msg
        
        # Running on Modal - use Modal volume path
        if not directory.startswith("/data"):
            # Extract benchmark_run_id from directory path or use as-is
            if "/" in directory:
                # Extract benchmark_run_id from path like "fundamental_ocean/analyze/files/benchmark_id"
                benchmark_run_id = directory.split("/")[-1]
            else:
                benchmark_run_id = directory
            
            volume_path = get_modal_volume_path(benchmark_run_id)
            directory = volume_path
            logger.info(f"Using Modal volume path: {directory}")
        else:
            logger.info(f"Using provided Modal path: {directory}")
        
        files = []
        for root, dirs, filenames in os.walk(directory):
            level = root.replace(directory, '').count(os.sep)
            indent = ' ' * 4 * level
            files.append(f"{indent}{os.path.basename(root)}/")
            subindent = ' ' * 4 * (level + 1)
            for filename in filenames:
                files.append(f"{subindent}{filename}")
        
        if not files:
            return f"No files found in {directory}"
            
        return "\n".join(files)
        
    except Exception as e:
        return f"Error listing files in {directory}: {str(e)}"

def read_file(filename: str, directory: str = ".") -> str:
    """Read content from a file. Only reads from Modal volume - no local filesystem fallback."""
    try:
        # Check if we're running on Modal
        if not os.path.exists("/data"):
            error_msg = "ERROR: Not running on Modal. File operations are only supported on Modal platform."
            logger.error(error_msg)
            return error_msg
        
        # Running on Modal - use Modal volume path
        if not directory.startswith("/data"):
            # Extract benchmark_run_id from directory path or use as-is
            if "/" in directory:
                # Extract benchmark_run_id from path like "fundamental_ocean/analyze/files/benchmark_id"
                benchmark_run_id = directory.split("/")[-1]
            else:
                benchmark_run_id = directory
            
            volume_path = get_modal_volume_path(benchmark_run_id)
            directory = volume_path
            logger.info(f"Reading from Modal volume path: {directory}")
        else:
            logger.info(f"Reading from provided Modal path: {directory}")
        
        file_path = Path(directory) / filename
        
        if not file_path.exists():
            # Try to list available files for debugging
            try:
                available_files = []
                for root, dirs, files in os.walk(directory):
                    for file in files:
                        available_files.append(os.path.join(root, file))
                if available_files:
                    return f"File not found: {file_path}\nAvailable files in {directory}:\n" + "\n".join(available_files)
                else:
                    return f"File not found: {file_path}\nNo files found in {directory}"
            except:
                return f"File not found: {file_path}"
            
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            
        logger.info(f"Successfully read file: {file_path} ({len(content)} characters)")
        return f"File Contents:\n```\n{content}\n```"
        
    except Exception as e:
        logger.error(f"Error reading file {filename} from {directory}: {str(e)}")
        return f"Error reading file {filename}: {str(e)}"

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

def grep(pattern: str, filename: str, directory: str = ".") -> str:
    """Search for a pattern in a file using grep-like functionality."""
    try:
        # Check if we're running on Modal
        if not os.path.exists("/data"):
            error_msg = "ERROR: Not running on Modal. File operations are only supported on Modal platform."
            logger.error(error_msg)
            return error_msg
        
        # Running on Modal - use Modal volume path
        if not directory.startswith("/data"):
            # Extract benchmark_run_id from directory path or use as-is
            if "/" in directory:
                # Extract benchmark_run_id from path like "fundamental_ocean/analyze/files/benchmark_id"
                benchmark_run_id = directory.split("/")[-1]
            else:
                benchmark_run_id = directory
            
            volume_path = get_modal_volume_path(benchmark_run_id)
            directory = volume_path
            logger.info(f"Searching in Modal volume path: {directory}")
        else:
            logger.info(f"Searching in provided Modal path: {directory}")
        
        file_path = Path(directory) / filename
        
        if not file_path.exists():
            return f"ERROR: File not found: {file_path}"
        
        # Read file and search for pattern with special handling for programmatic_details
        matches = []
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Special handling for task analysis files - extract entire bracket/object containing the pattern
            if filename.startswith("task_analysis"):
                import re
                
                # Special handling for programmatic_details - extract just the value string
                if pattern == "programmatic_details":
                    # Look for programmatic_details field and extract its value
                    patterns_to_try = [
                        r"'programmatic_details':\s*'([^']*)'",  # 'programmatic_details': 'value'
                        r'"programmatic_details":\s*"([^"]*)"',   # "programmatic_details": "value"
                        r"'programmatic_details':\s*\"([^\"]*)\"",  # 'programmatic_details': "value"
                        r'"programmatic_details":\s*\'([^\']*)\'',   # "programmatic_details": 'value'
                    ]
                    
                    for regex_pattern in patterns_to_try:
                        match = re.search(regex_pattern, content)
                        if match:
                            value = match.group(1)
                            return f"Found programmatic_details field with value: {value}"
                    
                    # If no structured field found, fall back to regular search
                    lines = content.split('\n')
                    for line_num, line in enumerate(lines, 1):
                        if "programmatic_details" in line:
                            matches.append(f"{line_num}: {line.rstrip()}")
                else:
                    # For other patterns, find the closest enclosing structure containing the pattern
                    # Support various enclosing structures: {}, [], (), '', ""
                    
                    # Find all enclosing structures and search for the pattern within them
                    enclosing_blocks = []
                    
                    # Define opening and closing pairs
                    pairs = [
                        ('{', '}'),  # Curly braces
                        ('[', ']'),  # Square brackets
                        ('(', ')'),  # Parentheses
                        ("'", "'"),  # Single quotes
                        ('"', '"')   # Double quotes
                    ]
                    
                    # Find the innermost/smallest enclosing structure containing the pattern
                    # We'll search for the pattern first, then find the smallest enclosing structure
                    pattern_positions = []
                    content_lower = content.lower()
                    pattern_lower = pattern.lower()
                    
                    # Find all positions where the pattern occurs
                    start = 0
                    while True:
                        pos = content_lower.find(pattern_lower, start)
                        if pos == -1:
                            break
                        pattern_positions.append(pos)
                        start = pos + 1
                    
                    if not pattern_positions:
                        # Pattern not found, do regular search
                        lines = content.split('\n')
                        for line_num, line in enumerate(lines, 1):
                            if pattern.lower() in line.lower():
                                matches.append(f"{line_num}: {line.rstrip()}")
                    else:
                        # For each pattern position, find the smallest enclosing structure
                        best_block = None
                        best_size = float('inf')
                        
                        for pattern_pos in pattern_positions:
                            for open_char, close_char in pairs:
                                # Find the smallest enclosing structure for this pattern position
                                depth = 0
                                start_pos = -1
                                
                                # Look backwards to find the opening character
                                for i in range(pattern_pos, -1, -1):
                                    if content[i] == close_char:
                                        depth += 1
                                    elif content[i] == open_char:
                                        if depth == 0:
                                            start_pos = i
                                            break
                                        else:
                                            depth -= 1
                                
                                if start_pos != -1:
                                    # Look forwards to find the matching closing character
                                    depth = 0
                                    for i in range(start_pos, len(content)):
                                        if content[i] == open_char:
                                            depth += 1
                                        elif content[i] == close_char:
                                            depth -= 1
                                            if depth == 0:
                                                # Found complete block
                                                block = content[start_pos:i+1]
                                                if len(block) < best_size:
                                                    best_block = (block, open_char, close_char)
                                                    best_size = len(block)
                                                break
                        
                        if best_block:
                            block, open_char, close_char = best_block
                            return f"Found '{pattern}' in smallest {open_char}{close_char} block:\n{block}"
                    
                    # If no enclosing structures found or pattern not in them, do regular search
                    lines = content.split('\n')
                    for line_num, line in enumerate(lines, 1):
                        if pattern.lower() in line.lower():
                            matches.append(f"{line_num}: {line.rstrip()}")
            else:
                # Regular pattern search for non-task-analysis files
                lines = content.split('\n')
                for line_num, line in enumerate(lines, 1):
                    if pattern.lower() in line.lower():
                        matches.append(f"{line_num}: {line.rstrip()}")
            
            if matches:
                result = f"Found {len(matches)} matches for pattern '{pattern}' in {filename}:\n\n"
                result += "\n".join(matches)
                return result
            else:
                return f"No matches found for pattern '{pattern}' in {filename}"
                
        except Exception as e:
            return f"ERROR: Failed to search file {filename}: {str(e)}"
            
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