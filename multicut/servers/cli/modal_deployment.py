"""
Deploy this CLI service to Modal:

modal deploy servers/cli/modal_deployment.py
"""

import logging

import modal

from multicut.servers.cli.modal_data import cli_image
from multicut.servers.vm_provider.aws_provider.secret import aws_secret

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

app = modal.App(name="multicut-server")


@app.function(
    image=cli_image,
    secrets=[aws_secret],
    timeout=3600,  # 1 hour timeout for long-running CLI sessions
)
@modal.asgi_app()
def multicut_server():
    """
    FastAPI app for Multicut CLI - runs the API server locally
    """

    from multicut.servers.api_server.app import app

    logging.info("Multicut CLI API setup complete!")

    return app
