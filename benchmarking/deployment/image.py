from pathlib import Path

import modal

root_dir = Path(__file__).parent.parent
print("root_dir", root_dir)

IGNORE_FILES = [
    "*.venv",
    "__pycache__",
    ".pytest_cache",
    "*.pyc",
    "*.pyo",
]


def build_base_image(
    python_version: str = "3.12",
    workdir: str = "/bg_agent",
    ignore_files: list[str] = IGNORE_FILES,
) -> modal.Image:
    """Build base Modal image with common configuration."""
    return (
        modal.Image.debian_slim(python_version=python_version)
        .workdir(workdir)
        .pip_install_from_pyproject("benchmarking/pyproject.toml")
        .pip_install_from_pyproject("fundamental-ocean/pyproject.toml")
        .pip_install_from_pyproject("shortcut_sdk/pyproject.toml")
        .add_local_python_source("fundamental_ocean")
        .add_local_python_source("benchmarking")
        .add_local_python_source("shortcut_sdk")
        .add_local_python_source("data")
    )


image = build_base_image()
