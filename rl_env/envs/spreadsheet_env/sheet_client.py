import asyncio
import time
import uuid
from typing import PathLike

import httpx

from rl_env.envs.spreadsheet_env.models import ClientToolResult

DEFAULT_BASE_URL = (
    "https://fairies-training2--longcut-proxy-longcut-proxy-api.modal.run"
)

# this is where the ultimate enviroment version is
ENV_API_URL = "https://shortcut-longdev--shortcut-runner-benchmark-api.modal.run"
# this is where the ultimate agent loop is
AGNET_URL = "https://fairies-training2--longcut-proxy-longcut-proxy-api.modal.run"


class SheetClient:
    """A client that connects to the remote spreadsheet environment."""

    def __init__(
        self,
        init_file: str | PathLike | None = None,
        *,
        timeout_seconds: int = 30,
        base_url: str | None = None,
        session_id: str | None = None,
        env_api_url: str = ENV_API_URL,
        agent_url: str = AGNET_URL,
    ):
        self.init_file = init_file

        self.base_url = (DEFAULT_BASE_URL).rstrip("/")
        self.session_id = session_id or str(uuid.uuid4())
        self.timeout_seconds = timeout_seconds
        self.connected = False

    async def setup(self, timeout_seconds: int = 120) -> bool:
        print(f"initial file path: {self.init_file}")

        await self.start_session()
        ready = await self.wait_for_session(timeout_seconds, poll_seconds=5)
        if not ready:
            return False
        print("setup successfully, connected to an external excel plug-in")
        self.connected = True
        return True

    async def teardown(self):
        result = await self.stop_session()
        print("teardown successfully, disconnected from an external excel plug-in")
        self.connected = False
        return result

    async def read_file(self) -> bytes:
        # this is to downlaod the current file bytes
        raise NotImplementedError("Not implemented")

    async def invoke_agent(self, user_query: str, file_uploads: list[str]) -> bytes:
        raise NotImplementedError("Not implemented")

    async def execute_command(self, command: str) -> ClientToolResult:
        if not self.connected:
            return ClientToolResult(
                content={
                    "status": "ERROR",
                    "detail": "Not connected to the spreadsheet environment",
                    "logs": [],
                }
            )

        message = {"type": "execute-code", "code": command}

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(
                    f"{self.base_url}/send_message",
                    json={
                        "session_id": self.session_id,
                        "message": message,
                        "timeout_seconds": self.timeout_seconds,
                    },
                )

            # Handle expected responses from the proxy
            if response.status_code == 200:
                data = response.json()
                print(f"execute_command data: {data}")
                if data.get("result"):
                    return ClientToolResult(
                        **data.get("result"),
                    )
                return ClientToolResult(
                    content={
                        "status": "ERROR",
                        "detail": "No result returned from execute_command",
                        "logs": [],
                    }
                )

            if response.status_code == 408:
                return ClientToolResult(
                    content={
                        "status": "TIMEOUT",
                        "detail": "Timeout waiting for VM to respond",
                        "logs": [],
                    }
                )

            # Any other HTTP error
            return ClientToolResult(
                content={
                    "status": "ERROR",
                    "detail": f"HTTP {response.status_code}: {response.text}",
                    "logs": [],
                }
            )

        except Exception as exc:
            return ClientToolResult(
                content={
                    "status": "ERROR",
                    "detail": f"Exception during send_message: {exc}",
                    "logs": [],
                }
            )

    async def get_workbook_summary(self) -> str:
        # convenience function to get the workbook summary
        code = """async function execute() {
            const summary = await workbook.getSummary();
            console.log(summary);
            return summary;
        }
        """
        result = await self.execute_command(code)
        print(f"get_workbook_summary result: {result}")
        if result.content.get("status") != "SUCCESS":
            return "Error Fetching Workbook Summary"
        if details := result.content.get("details"):
            return details
        return result.content.get("logs", ["No logs returned"])[0]

    async def start_session(self):
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(
                    f"{self.base_url}/session",
                    json={
                        "session_id": self.session_id,
                        "init_file": self.init_file,
                        "api_url": self.env_api_url,
                        "agent_url": self.agent_url,
                    },
                )
            # Non-200 indicates a problem; we still proceed to allow retries on execute
            if resp.status_code != 200:
                # Surface as log via artifact on first execute
                print(f"Failed to start session: {resp.text}")
        except Exception as exc:
            # Swallow here; execute_command will surface detailed errors
            print(f"Failed to start session: {exc}")

    async def stop_session(self) -> ClientToolResult:
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.delete(
                    f"{self.base_url}/session/{self.session_id}"
                )
                if response.status_code > 200:
                    return ClientToolResult(
                        content={
                            "status": "ERROR",
                            "detail": f"Failed to stop session: {response.text}",
                            "logs": [],
                        }
                    )
                output_file = response.json().get("output_file", "")

                return ClientToolResult(
                    content={
                        "status": "SUCCESS",
                        "detail": output_file,
                        "logs": [response.json()],
                    }
                )

        except Exception as exc:
            return ClientToolResult(
                content={
                    "status": "ERROR",
                    "detail": f"Exception during stop_session: {exc}",
                    "logs": [],
                }
            )

    async def wait_for_session(self, timeout_seconds: int = 30, poll_seconds: int = 5):
        deadline = time.time() + timeout_seconds
        session = None
        while time.time() < deadline:
            session = await self.get_session()
            if session and session.get("status") == "connected":
                print(f"session found: {session}")
                return True
            print(f"session not ready, waiting for {poll_seconds} seconds")
            await asyncio.sleep(poll_seconds)
        if not session:
            print("session not found")
        else:
            print(f"session found: {session}")
        return False

    async def get_session(self) -> dict | None:
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.get(
                    f"{self.base_url}/get_session",
                    params={"session_id": self.session_id},
                )
            if resp.status_code == 200:
                return resp.json().get("session")
            return None
        except Exception:
            return None
