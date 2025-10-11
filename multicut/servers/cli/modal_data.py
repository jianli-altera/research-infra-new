from pathlib import Path

import modal

import multicut.servers


def build_cli_image() -> modal.Image:
    return (
        modal.Image.debian_slim(python_version="3.12")
        .workdir("/cli")
        .pip_install_from_pyproject(Path(__file__).parent.parent / "pyproject.toml")
        .add_local_python_source(multicut.servers.__name__)
    )


cli_image = build_cli_image()
