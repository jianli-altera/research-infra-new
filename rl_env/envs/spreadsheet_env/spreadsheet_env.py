import asyncio
import os
import time
import uuid

import httpx

from rl_env.envs.spreadsheet_env.models import ClientToolResult

DEFAULT_BASE_URL = "https://shortcut-longdev--longcut-proxy-longcut-proxy-api.modal.run"


class SpreadsheetEnv:
    def __init__(
        self,
        path: str | None = None,
        base_url: str | None = None,
        session_id: str | None = None,
        task_id: str | None = None,
        timeout_seconds: int = 30,
    ):
        self.path = path
        self.base_url = (
            base_url or os.environ.get("LONGCUT_PROXY_BASE_URL") or DEFAULT_BASE_URL
        ).rstrip("/")
        self.session_id = session_id or str(uuid.uuid4())
        self.task_id = (
            task_id or os.environ.get("LONGCUT_PROXY_TASK_ID") or "default-task"
        )
        self.timeout_seconds = timeout_seconds

    async def setup(self, timeout_seconds: int = 120) -> bool:
        await self.start_session()
        ready = await self.wait_for_session(timeout_seconds, poll_seconds=5)
        if not ready:
            return False
        print("setup successfully, connected to an external excel plug-in")
        return True

    async def teardown(self):
        result = await self.stop_session()
        print("teardown successfully, disconnected from an external excel plug-in")
        return result

    async def get_workbook_summary(self) -> str:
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

    async def execute_command(self, command: str) -> ClientToolResult:
        await self._ensure_session()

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
                data.get("result")
                print(f"execute_command data: {data}")
                return ClientToolResult(
                    **data.get(
                        "result",
                        {
                            "status": "TIMEOUT",
                            "detail": "Timeout waiting for VM to respond",
                            "logs": [],
                        },
                    )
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

    async def _ensure_session(self):
        if not self.session_id:
            self.session_id = f"env-session-{uuid.uuid4().hex[:8]}"
            await self.start_session()

    async def start_session(self):
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(
                    f"{self.base_url}/register_session",
                    json={"session_id": self.session_id, "task_id": self.task_id},
                )
            # Non-200 indicates a problem; we still proceed to allow retries on execute
            if resp.status_code != 200:
                # Surface as log via artifact on first execute
                print(f"Failed to start session: {resp.text}")
        except Exception as exc:
            # Swallow here; execute_command will surface detailed errors
            print(f"Failed to start session: {exc}")

    async def get_task_definition(self):
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.get(
                    f"{self.base_url}/task_definition",
                    params={"task_id": self.task_id},
                )
            if resp.status_code == 200:
                print(f"get_task_definition response: {resp.json()}")
                # return resp.json()
                return resp.json()
            return None
        except Exception:
            return None

    async def stop_session(self) -> ClientToolResult:
        if not self.session_id:
            return ClientToolResult(
                content={
                    "status": "ERROR",
                    "detail": "Session ID not found",
                    "logs": [],
                }
            )
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(
                    f"{self.base_url}/end_session", json={"session_id": self.session_id}
                )
                if response.status_code != 200:
                    return ClientToolResult(
                        content={
                            "status": "ERROR",
                            "detail": f"Failed to stop session: {response.text}",
                            "logs": [],
                        }
                    )
                else:
                    # NOTE: OK, this needs to be updated because it is quite ugly
                    data = response.json()
                    return ClientToolResult(
                        content={
                            "status": "SUCCESS",
                            "detail": data.get("output_file"),
                            "logs": [data],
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
            pass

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
        if not self.session_id:
            return None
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
