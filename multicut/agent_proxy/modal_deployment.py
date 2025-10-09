"""
Deploy this service to Modal:

modal deploy agent_proxy/main.py
"""

import logging

import modal

from multicut.agent_proxy.modal_data import agent_proxy_image

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

app = modal.App(name="agent-proxy")
# TODO: probably need to change this
proxy = modal.Proxy.from_name("longcut-proxy", environment_name="training2")


@app.function(
    image=agent_proxy_image,
    proxy=proxy,
    timeout=3600,  # 1 hour timeout for long-running agent sessions
)
@modal.asgi_app()
def agent_proxy_api():
    """
    FastAPI app for managing AI agent sessions
    """

    from multicut.agent_proxy.proxy_app import web_app

    logging.info("Agent Proxy API setup complete!")

    return web_app
