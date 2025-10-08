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
    install_playwright: bool = False,
) -> modal.Image:
    """Build base Modal image with common configuration."""
    base_image = (
        modal.Image.debian_slim(python_version=python_version)
        .workdir(workdir)
        .pip_install_from_pyproject("pyproject.toml")
        .pip_install("python-multipart")  # Required for FastAPI multipart/form-data
    )
    if install_playwright:
        base_image = base_image.run_commands(
            "playwright install",
            "playwright install-deps",
        )
    base_image = base_image.add_local_dir(
        root_dir,
        workdir,
        ignore=ignore_files,
    )
    return base_image


def build_proxy_image() -> modal.Image:
    return (
        modal.Image.debian_slim(python_version="3.12")
        .workdir("/bg_agent")
        .pip_install_from_pyproject("pyproject.toml")
        .pip_install(
            "websockets>=11.0.0",
            "python-multipart",  # Required for FastAPI multipart/form-data
        )
        .add_local_dir(
            root_dir,
            "/bg_agent",
            ignore=IGNORE_FILES,
        )
    )


image = build_base_image(install_playwright=False)
image_with_playwright = build_base_image(install_playwright=True)
longcut_proxy_image = build_proxy_image()
