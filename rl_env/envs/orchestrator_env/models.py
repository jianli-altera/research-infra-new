#!/usr/bin/env python3
"""
Pydantic request/response models for orchestrator Modal endpoints.
"""

from typing import List, Optional

from pydantic import BaseModel


class CellExecutionRequest(BaseModel):
    instance_id: str
    run_id: str
    notebook_id: str = "main"
    cell_content: str


class CellExecutionResponse(BaseModel):
    success: bool
    cell_index: int
    stdout: str = ""
    stderr: str = ""
    terminated: bool = False
    error: Optional[str] = None
    git_changes: Optional[List[str]] = None


class SandboxInitRequest(BaseModel):
    instance_id: str
    run_id: str
    notebook_id: str = "main"
    model_endpoint: str = "dummy"
    truncation_strategy: str = "compact_conversation"
    max_tokens: int = 16700
    num_cpus: Optional[float] = None
    task_prompt: Optional[str] = None
    full_prompt: Optional[str] = None
    first_cell_code: Optional[str] = None
    task_id: Optional[str] = ""


class SandboxStatusResponse(BaseModel):
    exists: bool
    is_setup: bool
    cells_executed: int
    instance_id: str
    run_id: str
    notebook_id: str


class SandboxTerminateRequest(BaseModel):
    instance_id: str
    run_id: str
    notebook_id: str = "main"
