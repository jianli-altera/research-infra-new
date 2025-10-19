from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from multicut.agent_proxy.agent_routes import agent_router, run_router

web_app = FastAPI(title="Agent Proxy Server")

web_app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "https://localhost:3000",  # SpreadJS frontend use https locally
        "http://localhost:8000",
        "https://localhost:8000",
        "https://tryshortcut.ai",
        "https://staging.tryshortcut.ai",
        "https://www.tryshortcut.ai",
        "https://dev.tryshortcut.ai",
    ],
    allow_origin_regex=(
        r"^("
        r"https://shortcut-full.*\.vercel\.app|"  # Vercel previews
        r"https://.*\.shortcut\.ai|"  # Shortcut.ai subdomains
        r"https?://ec2-[\d-]+\.([\w-]+\.)?compute(-[\d]+)?\.amazonaws\.com(:\d+)?"  # EC2 public DNS
        r")$"
    ),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

web_app.include_router(agent_router)
web_app.include_router(run_router)


@web_app.get("/")
async def root():
    return {"message": "Agent Proxy Server"}
