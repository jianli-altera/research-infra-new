#!/usr/bin/env python3
"""
Helper utilities for orchestrator Modal service.
"""

import asyncio
import json
import os
from typing import Any, Dict, Optional

import httpx
import modal

from .config import (
    DEFAULT_WORK_DIR,
    HEALTH_CHECK_INTERVAL,
    HEALTH_CHECK_MAX_ATTEMPTS,
    KERNEL_MANAGER_PORT,
)


def get_sandbox_key(instance_id: str, run_id: str) -> str:
    return f"{instance_id}_{run_id}"


SANDBOX_WORKSPACE = os.environ.get("SANDBOX_WORKSPACE", "/workspace")


def extract_code_from_response(response: str) -> Optional[str]:
    extracted_blocks = []
    i = 0
    while i < len(response):
        if response[i : i + 6] == "<code>":
            opening_positions = [i + 6]
            i += 6
            inner_blocks = []
            while i < len(response) and opening_positions:
                if response[i : i + 6] == "<code>":
                    opening_positions.append(i + 6)
                    i += 6
                elif response[i : i + 7] == "</code>":
                    if opening_positions:
                        start = opening_positions.pop()
                        content = response[start:i]
                        if not opening_positions:
                            extracted_blocks.append(content)
                        else:
                            inner_blocks.append(content)
                    i += 7
                else:
                    i += 1
            if opening_positions and inner_blocks:
                extracted_blocks.extend(inner_blocks)
        else:
            i += 1
    if extracted_blocks:
        code = "\n\n".join(block.strip() for block in extracted_blocks if block.strip())
        return code
    return None


def create_error_response(error_msg: str) -> Dict[str, Any]:
    return {"success": False, "error": error_msg}


def create_success_response(message: str, **kwargs) -> Dict[str, Any]:
    response = {"success": True, "message": message}
    response.update(kwargs)
    return response


async def wait_for_kernel_manager_health(sandbox: modal.Sandbox) -> bool:
    for _ in range(HEALTH_CHECK_MAX_ATTEMPTS):
        try:
            rpc_url = (await sandbox.tunnels.aio())[KERNEL_MANAGER_PORT].url
            async with httpx.AsyncClient(timeout=2) as client:
                response = await client.get(f"{rpc_url}/health")
                if response.status_code == 200:
                    return True
        except Exception:
            pass
        await asyncio.sleep(HEALTH_CHECK_INTERVAL)
    return False


def build_full_prompt_for_first_cell(task_prompt: str) -> tuple[str, str]:
    escaped_problem_statement = json.dumps(json.dumps(task_prompt))
    first_cell_source = f'''# Problem Statement and Configuration
user_query = {escaped_problem_statement}
file_uploads = []

work_dir = "{DEFAULT_WORK_DIR}"
'''
    wrapped_code = f"<code>{first_cell_source}</code>"
    full_prompt = f"<thinking>Please solve a PR request</thinking>{wrapped_code}"
    return full_prompt, first_cell_source
