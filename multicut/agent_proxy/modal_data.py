from pathlib import Path

import modal

import multicut.agent_proxy


def build_agent_proxy_image() -> modal.Image:
    return (
        modal.Image.debian_slim(python_version="3.12")
        .workdir("/agent_proxy")
        .pip_install_from_pyproject(Path(__file__).parent / "pyproject.toml")
        .add_local_python_source(multicut.agent_proxy.__name__)
    )


agent_proxy_image = build_agent_proxy_image()
