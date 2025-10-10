#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

import modal

import rl_env
from rl_env.envs.orchestrator_env.config import SANDBOX_ENV_VARS

base_image_files = {
    # local repo path -> remote path in the main app image/sandbox
    "kernel_manager.py": "/scripts/kernel_manager.py",
    "pyproject.toml": "/scripts/pyproject.toml",
}


def build_app_image() -> modal.Image:
    """
    Build the base Modal image for the orchestrator app.

    - Adds specified local files into /staging paths inside the image
    - Installs minimal runtime dependencies for FastAPI endpoints
    - Injects required environment variables into the image
    """

    image = modal.Image.debian_slim(python_version="3.12")

    # Minimal deps and environment needed by the FastAPI endpoints running on Modal
    image = image.uv_pip_install(
        "fastapi[standard]",
        "httpx",
        "pydantic",
        "modal",
        "toml",
    ).env(SANDBOX_ENV_VARS)

    for file, remote_path in base_image_files.items():
        file = Path(__file__).parent / file
        print(f"[INIT] Adding local file: {file} -> {remote_path}")
        if not file.exists():
            print(f"[INIT ERROR] File not found: {file}")
        image = image.add_local_file(str(file), remote_path=remote_path, copy=True)

    image = image.add_local_python_source(rl_env.__name__)
    return image


# NOTE: this is run inside the image above, so the "local" is related to the image above
def build_sandbox_image(additional_env_vars: dict | None = None) -> modal.Image:
    image = (
        modal.Image.debian_slim(python_version="3.12")
        .apt_install("ripgrep", "git", "curl", "wget", "vim", "nano")
        .pip_install_from_pyproject("/scripts/pyproject.toml")
        .env(SANDBOX_ENV_VARS)
    )
    if additional_env_vars:
        image = image.env(additional_env_vars)
    file = Path(__file__).parent / "kernel_manager.py"
    if not file.exists():
        print(f"[INIT ERROR]Kernel manager file not found: {file}")
    image = image.add_local_file(
        str(file),
        remote_path="/scripts/kernel_manager.py",
        copy=True,
    )
    image = image.add_local_python_source(rl_env.__name__)
    return image
