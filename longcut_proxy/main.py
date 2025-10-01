"""
Deploy this service to Modal:

modal deploy longcut_proxy/main.py
"""

import logging

import modal

from longcut_proxy.modal_data import (
    gcp_test_bucket,
    gcs_secret,
    longcut_proxy_image,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

app = modal.App(name="longcut-proxy-test")
proxy = modal.Proxy.from_name("longcut-proxy", environment_name="training2")


@app.function(
    image=longcut_proxy_image,
    volumes={"/data": gcp_test_bucket},
    secrets=[gcs_secret],
    min_containers=1,
    proxy=proxy,
    timeout=9000,  # god has forsaken us
)
@modal.concurrent(max_inputs=16)
@modal.asgi_app()
def longcut_proxy_api():
    """
    FastAPI app for handshaking with Longcut VMs
    """

    logging.info("Starting Longcut Proxy API...")

    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware

    from longcut_proxy.proxy_routes import proxy_router
    from longcut_proxy.vm_routes import vm_router

    logging.info("Imports successful, creating FastAPI app...")

    web_app = FastAPI(title="Longcut Handshake Proxy")

    web_app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "https://tryshortcut.ai",
            "https://staging.tryshortcut.ai",
            "https://www.tryshortcut.ai",
            "https://dev.tryshortcut.ai",
        ],
        allow_origin_regex=(
            r"^("
            r"https://shortcut-full.*\.vercel\.app|"  # Vercel previews
            r"https://.*\.shortcut\.ai|"  # Shortcut.ai subdomains (pr-251, etc)
            r"https?://ec2-[\d-]+\.([\w-]+\.)?compute(-[\d]+)?\.amazonaws\.com(:\d+)?"  # EC2 public DNS
            r")$"
        ),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    web_app.include_router(proxy_router)
    web_app.include_router(vm_router)

    logging.info("Longcut Proxy API setup complete!")

    return web_app
