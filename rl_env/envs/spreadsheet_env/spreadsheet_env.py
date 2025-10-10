import asyncio
import time
import uuid

import httpx

from rl_env.envs.spreadsheet_env.models import ClientToolResult

DEFAULT_BASE_URL = (
    "https://fairies-dev--longcut-proxy-longcut-proxy-api.modal.run"
)

DATA_URL = "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run"


async def get_task_definition(task_id: str) -> tuple[str, list[str], str]:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(
            f"{DATA_URL}/tests/{task_id}",
        )
    if resp.status_code != 200:
        resp.raise_for_status()
    data = resp.json()
    return (
        data.get("user_query", ""),
        data.get("file_uploads", []),
        data.get("initial_file", ""),
    )


class SpreadsheetEnv:
    def __init__(
        self,
        user_query: str | None = None,
        file_uploads: list[str] | None = None,
        initial_file_path: str | None = None,
        *,
        task_id: str | None = None,
        timeout_seconds: int = 30,
        base_url: str | None = None,
        session_id: str | None = None,
    ):
        self.task_id = task_id
        self.user_query = user_query
        self.file_uploads = file_uploads
        self.initial_file_path = initial_file_path

        self.base_url = (DEFAULT_BASE_URL).rstrip("/")
        self.session_id = session_id or str(uuid.uuid4())
        self.timeout_seconds = timeout_seconds

    async def setup(self, timeout_seconds: int = 120) -> bool:
        if self.task_id is not None:
            print(f"Backcompatbility: getting task definition from: {self.task_id}")
            try:
                user_query, file_uploads, initial_file_path = await get_task_definition(
                    self.task_id
                )
            except Exception as e:
                print(f"Failed to get task definition: {e}")
                return False
            self.user_query = user_query
            self.file_uploads = file_uploads
            self.initial_file_path = initial_file_path
            print(
                f"task definition: {self.user_query}, {self.file_uploads}, {self.initial_file_path}"
            )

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

    async def get_task_definition(self) -> dict:
        """Get the current task definition."""
        return {
            "user_query": self.user_query,
            "file_uploads": self.file_uploads or [],
            "initial_file_path": self.initial_file_path,
        }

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
                    json={
                        "session_id": self.session_id,
                        "task_id": self.task_id,
                        "user_query": self.user_query,
                        "file_uploads": self.file_uploads,
                        "initial_file_path": self.initial_file_path,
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
