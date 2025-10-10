from pathlib import Path

import modal

import multicut.servers

# reuse the fairies/main secret
# TODO: need to create a correct aws secret
aws_secret = modal.Secret.from_name("aws-credentials", environment_name="main")


def build_cli_image() -> modal.Image:
    return (
        modal.Image.debian_slim(python_version="3.12")
        .workdir("/cli")
        .pip_install_from_pyproject(Path(__file__).parent.parent / "pyproject.toml")
        .add_local_python_source(multicut.servers.__name__)
    )


cli_image = build_cli_image()
