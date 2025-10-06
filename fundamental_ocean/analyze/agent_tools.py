#!/usr/bin/env python3
"""
Agent Tools - Core tools for the Ocean Agent system.

This module provides essential tools for research and analysis tasks,
implemented using LangChain StructuredTool for proper integration with LangGraph.
"""

import logging
import os
import subprocess
import tempfile
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.tools import StructuredTool

logger = logging.getLogger(__name__)


@dataclass
class ToolCallContext:
    """Context for tool calls that contains what's needed for research and analysis."""
    
    # Benchmark run information
    benchmark_run_id: str
    
    # Current research context
    instruction: str
    research_files: Optional[List[str]] = None
    
    # Optional: workspace for code execution
    workspace: Optional[Any] = None
    
    def __post_init__(self):
        if self.research_files is None:
            self.research_files = []


# ===== TOOL IMPLEMENTATIONS =====

def write_file_impl(content: str, filename: str, directory: str = ".") -> str:
    """Write content to a file in the specified directory."""
    try:
        # Ensure directory exists
        Path(directory).mkdir(parents=True, exist_ok=True)
        
        file_path = Path(directory) / filename
        
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(content)
            
        return f"Successfully wrote to {file_path}"
        
    except Exception as e:
        return f"Error writing file {filename}: {str(e)}"


def list_files_impl(directory: str = ".") -> str:
    """List all files in the specified directory."""
    try:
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


def read_file_impl(filename: str, directory: str = ".") -> str:
    """Read content from a file."""
    try:
        file_path = Path(directory) / filename
        
        if not file_path.exists():
            return f"File not found: {file_path}"
            
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            
        return f"File Contents:\n```\n{content}\n```"
        
    except Exception as e:
        return f"Error reading file {filename}: {str(e)}"


def save_to_file_impl(content: str, filename: str, benchmark_run_id: str) -> str:
    """Save content to a file in the research filesystem under fundamental_ocean/analyze/files/<benchmark_run_id>."""
    try:
        # Create the directory structure: fundamental_ocean/analyze/files/<benchmark_run_id>/
        directory = f"fundamental_ocean/analyze/files/{benchmark_run_id}"
        Path(directory).mkdir(parents=True, exist_ok=True)
        
        file_path = Path(directory) / filename
        
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(content)
            
        return f"Successfully saved to {file_path}"
        
    except Exception as e:
        return f"Error saving file {filename}: {str(e)}"


def reason_tool_impl(problem: str, system_prompt: Optional[str] = None) -> str:
    """Solve complex reasoning problems with step-by-step analysis and methodical thinking."""
    if not system_prompt:
        system_prompt = (
            "You are an expert problem solver that excels at step-by-step reasoning. "
            "Break down complex problems methodically, considering all constraints and conditions. "
            "Think through each step carefully, and double-check your work. "
            "Provide clear explanations and your final answer."
        )
    
    # Call LLM for reasoning
    try:
        from langchain_anthropic import ChatAnthropic
        
        llm = ChatAnthropic(
            model="claude-3-5-sonnet-20241022",
            temperature=0,
            max_tokens=4000
        )
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": problem}
        ]
        
        response = llm.invoke(messages)
        return response.content
        
    except Exception as e:
        return f"Error in reasoning tool: {str(e)}"


def run_code_impl(code: str, language: str = "python") -> str:
    """Execute code and return the output."""
    if language.lower() == "python":
        # Execute Python code
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix=".py") as temp_file:
            temp_file.write(code)
            temp_file_path = temp_file.name

        try:
            process = subprocess.run(
                ["python3", temp_file_path],
                capture_output=True,
                text=True,
                timeout=60,
                check=False
            )
            output = f"Stdout:\n{process.stdout}\nStderr:\n{process.stderr}"
            if process.returncode != 0:
                output += f"\nError: Code exited with non-zero status {process.returncode}"
            return output
        except subprocess.TimeoutExpired:
            return f"Error: Code execution timed out after 60 seconds."
        except Exception as e:
            return f"Error executing code: {e}"
        finally:
            os.remove(temp_file_path)
    
    elif language.lower() == "shell" or language.lower() == "bash":
        # Execute shell commands
        try:
            process = subprocess.run(
                code,
                shell=True,
                capture_output=True,
                text=True,
                timeout=60,
                check=False
            )
            output = f"Stdout:\n{process.stdout}\nStderr:\n{process.stderr}"
            if process.returncode != 0:
                output += f"\nError: Command exited with non-zero status {process.returncode}"
            return output
        except subprocess.TimeoutExpired:
            return f"Error: Command execution timed out after 60 seconds."
        except Exception as e:
            return f"Error executing command: {e}"
    
    else:
        return f"Error: Unsupported language '{language}'. Supported: python, shell, bash"


def query_files_impl(user_query: str, file_paths: List[str]) -> str:
    """Query files in the local file system to extract specific information."""
    if not file_paths:
        return "Error: No file paths provided for querying."
    
    try:
        from langchain_anthropic import ChatAnthropic
        
        # Read all file contents
        file_contents = []
        
        for file_path in file_paths:
            try:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                
                file_content = f"File: {file_path}\nContent:\n{content}\n"
                file_contents.append(file_content)
                
            except Exception as e:
                file_contents.append(f"File: {file_path}\nError reading file: {e}\n")
        
        # Combine all file contents
        combined_content = "\n".join(file_contents)
        
        # Create LLM prompt
        system_prompt = """Query files in the local file system.

    WHEN TO USE:
    - Use when you need to extract specific information from one or more files
    - Use when you need to answer questions about files
    Use known file paths in your file system. This can include images, excel files, pdfs, etc.

    INPUT RULES:
    - user_query: Should be a specific, focused question about the file content. You can also retrieve content to pass into other tools.
      Make queries as specific as possible to get the most relevant results.
    - file_paths: List of file paths to query. Must be valid, accessible file paths.
      Can include full or relative paths to files in the local filesystem.

    BEHAVIOR:
    - Performs semantic search across the specified files using specialized perceptors for each file type
    - Returns textual response directly addressing the query
    - Considers content from all provided files when responding
    - Processes files concurrently based on their types"""
        
        user_prompt = f"""User Query: {user_query}

File Contents:
{combined_content}

Please analyze the files and answer the user's query."""
        
        # Call LLM
        llm = ChatAnthropic(
            model="claude-3-5-sonnet-20241022",
            temperature=0,
            max_tokens=4000
        )
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        response = llm.invoke(messages)
        return response.content
        
    except Exception as e:
        return f"Error in query_files tool: {str(e)}"


# ===== STRUCTURED TOOLS =====

# Import prompts from constants
from fundamental_ocean.analyze.constants import (
    WRITE_FILE_DESC,
    LIST_FILES_DESC,
    READ_FILE_DESC,
    SAVE_TO_FILE_DESC,
    REASON_TOOL_DESC,
    RUN_CODE_DESC,
    QUERY_FILES_DESC
)

write_file_tool = StructuredTool.from_function(
    name="write_file",
    description=WRITE_FILE_DESC,
    func=write_file_impl
)

list_files_tool = StructuredTool.from_function(
    name="list_files",
    description=LIST_FILES_DESC,
    func=list_files_impl
)

read_file_tool = StructuredTool.from_function(
    name="read_file",
    description=READ_FILE_DESC,
    func=read_file_impl
)

save_to_file_tool = StructuredTool.from_function(
    name="save_to_file",
    description=SAVE_TO_FILE_DESC,
    func=save_to_file_impl
)

reason_tool = StructuredTool.from_function(
    name="reason_tool",
    description=REASON_TOOL_DESC,
    func=reason_tool_impl
)

run_code_tool = StructuredTool.from_function(
    name="run_code",
    description=RUN_CODE_DESC,
    func=run_code_impl
)

query_files_tool = StructuredTool.from_function(
    name="query_files",
    description=QUERY_FILES_DESC,
    func=query_files_impl
)

# ===== TOOL REGISTRY =====

TOOLS = {
    "write_file": write_file_tool,
    "list_files": list_files_tool,
    "read_file": read_file_tool,
    "save_to_file": save_to_file_tool,
    "reason_tool": reason_tool,
    "run_code": run_code_tool,
    "query_files": query_files_tool,
}

def get_tool(tool_name: str):
    """Retrieve a tool by its name."""
    return TOOLS.get(tool_name)

def list_available_tools() -> List[str]:
    """List the names of all available tools."""
    return list(TOOLS.keys())