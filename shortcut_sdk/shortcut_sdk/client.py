"""Direct HTTP client for Excel API headless server (Phase 1)."""

import base64
import logging
import time
from pathlib import Path
from typing import Any, Literal

import requests
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

logger = logging.getLogger(__name__)


class WorkbookClientError(Exception):
    """Base exception for WorkbookClient errors."""

    pass


class QueryTimeoutError(WorkbookClientError):
    """Raised when a query times out."""

    pass


EnvironmentType = Literal["spreadjs", "excel", "headless-spreadjs"]


class WorkbookClient:
    """
    Direct HTTP client for executing JavaScript code on the headless server.

    This is Phase 1 of the SDK - a simple, direct interface that provides
    an escape hatch for any operation by allowing raw JavaScript execution.

    Attributes:
        session_id: The unique session identifier
        server_id: The server/VM identifier (available after session creation)
        ttl_seconds: Session time-to-live in seconds (available after session creation)
        expires_at: ISO 8601 timestamp when the session expires (available after session creation)

    Example:
        >>> # Basic usage
        >>> client = WorkbookClient("http://localhost:3000/api")
        >>> result = client.execute('return workbook.getActiveSheet().getName();')
        >>> print(f"Active sheet: {result}")
        >>> print(f"Server ID: {client.server_id}")
        >>> print(f"Session expires at: {client.expires_at}")
        >>> client.close()
        >>>
        >>> # With configuration
        >>> client = WorkbookClient(
        ...     "http://localhost:3000/api",
        ...     spreadsheet_type="spreadjs",
        ...     api_url="https://staging.tryshortcut.ai",
        ...     agent_url="https://staging-agent.fundamentalresearch.ai"
        ... )
    """

    def __init__(
        self,
        base_url: str,
        session_id: str | None = None,
        spreadsheet_type: EnvironmentType = "spreadjs",
        api_url: str | None = None,
        agent_url: str | None = None,
        client_id: str | None = None,
        init_file: str | Path | None = None,
    ) -> None:
        """
        Initialize the workbook client.

        Args:
            base_url: Base URL of the headless server (e.g., "http://localhost:3000/api")
            session_id: Optional session ID to reuse an existing session. If not provided,
                       a new session will be created and session_id will be auto-generated.
            spreadsheet_type: Type of spreadsheet engine to use.
                            Options: "spreadjs" (default), "headless-spreadjs", or "excel"
            api_url: Optional API URL for the session (e.g., "https://staging.tryshortcut.ai").
                    Required when using "spreadjs" type, not needed for "headless-spreadjs"
            agent_url: Optional agent URL for queries (e.g., "https://staging-agent.fundamentalresearch.ai")
            client_id: Optional client ID for tracking (e.g., "benchmark_run_id:task_id")
                      Will be combined with auto-generated session_id to form full client_id
            init_file: Optional path to an initial file to load when creating the session.
                      Required for "excel" spreadsheet type (uploaded to OneDrive).
                      For other types, the file will be uploaded after session creation.
        """
        self.base_url = base_url.rstrip("/")
        self.session_id = session_id
        self.spreadsheet_type = spreadsheet_type
        self.api_url = api_url
        self.agent_url = agent_url
        self.client_id = client_id
        self.init_file = Path(init_file) if init_file else None
        self._session = requests.Session()

        # Session metadata fields
        self.server_id: str | None = None
        self.ttl_seconds: int | None = None
        self.expires_at: str | None = None

        # Initialize session if not provided
        if not self.session_id:
            self._initialize_session()

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=8),
        retry=retry_if_exception_type(WorkbookClientError),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    def _initialize_session(self) -> None:
        """Create a new session on the server with retry logic."""
        url = f"{self.base_url}/sessions"
        try:
            # Build session creation payload
            payload: dict[str, Any] = {
                "spreadsheet_type": self.spreadsheet_type,
            }

            # Add optional URLs if provided
            if self.api_url:
                payload["api_url"] = self.api_url
            if self.agent_url:
                payload["agent_url"] = self.agent_url
            # Add optional client_id if provided (for tracking/analytics)
            if self.client_id:
                payload["client_id"] = self.client_id

            # Add initial file if provided (required for Excel, optional for others)
            if self.init_file:
                if not self.init_file.exists():
                    raise WorkbookClientError(f"Initial file not found: {self.init_file}")
                file_content = self.init_file.read_bytes()
                b64_content = base64.b64encode(file_content).decode("utf-8")
                payload["init_file_url"] = f"base64:{self.init_file.name}:{b64_content}"

            headers = self.insert_server_id_header({})
            response = self._session.post(url, json=payload, headers=headers, timeout=300)
            response.raise_for_status()
            data = response.json()
            self.session_id = data.get("sessionId")
            if not self.session_id:
                raise WorkbookClientError("Server did not return a session ID")

            # Extract optional metadata fields
            self.server_id = data.get("serverId")
            self.ttl_seconds = data.get("ttlSeconds")
            self.expires_at = data.get("expiresAt")
        except requests.RequestException as e:
            raise WorkbookClientError(f"Failed to initialize session: {e}") from e

    def upload_file(self, file_path: str) -> dict[str, Any]:
        """
        Upload a file to the current session.

        Args:
            file_path: Path to the file to upload

        Returns:
            Response data from the upload endpoint

        Raises:
            WorkbookClientError: If the upload fails
        """
        if not self.session_id:
            raise WorkbookClientError("No active session")

        path = Path(file_path)
        if not path.exists():
            raise WorkbookClientError(f"File not found: {file_path}")

        # Read and encode file content
        with open(path, "rb") as f:
            file_content = f.read()

        return self.upload_file_bytes(file_content, path.name)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=8),
        retry=retry_if_exception_type(WorkbookClientError),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    def upload_file_bytes(self, file_content: bytes, filename: str) -> dict[str, Any]:
        """
        Upload file content bytes to the current session.

        Args:
            file_content: The file content as bytes
            filename: The filename to use for the upload

        Returns:
            Response data from the upload endpoint

        Raises:
            WorkbookClientError: If the upload fails
        """
        if not self.session_id:
            raise WorkbookClientError("No active session")

        # Encode file content
        base64_content = base64.b64encode(file_content).decode("utf-8")

        url = f"{self.base_url}/sessions/{self.session_id}/upload"
        payload = {"filename": filename, "base64": base64_content}

        headers = {"Content-Type": "application/json"}
        headers = self.insert_server_id_header(headers)

        try:
            # Explicitly set Content-Type to application/json for base64 upload
            # TODO: Consider adding multipart/form-data support in the future
            # (see docs/TODO_MULTIPART_UPLOAD.md)

            response = self._session.post(url, json=payload, headers=headers, timeout=120)
            response.raise_for_status()
            data = response.json()

            if not data.get("success"):
                raise WorkbookClientError(f"Upload failed: {data}")

            return data
        except requests.RequestException as e:
            raise WorkbookClientError(f"Upload request failed: {e}") from e

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=8),
        retry=retry_if_exception_type(WorkbookClientError),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    def download_file(self, dest_path: str | Path) -> Path:
        """
        Download the current session's file.

        Args:
            dest_path: Path where the file should be saved. Can be a string or Path object.
                      Parent directories will be created if they don't exist.

        Returns:
            The path to the downloaded file

        Raises:
            WorkbookClientError: If the download fails
        """
        if not self.session_id:
            raise WorkbookClientError("No active session")

        # Convert to Path for consistent handling
        dest_path = Path(dest_path)

        # Ensure parent directories exist
        dest_path.parent.mkdir(parents=True, exist_ok=True)

        url = f"{self.base_url}/sessions/{self.session_id}/download"

        try:
            headers = self.insert_server_id_header({})
            response = self._session.get(url, headers=headers, timeout=120, stream=True)
            response.raise_for_status()

            with open(dest_path, "wb") as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)

            return dest_path
        except requests.RequestException as e:
            raise WorkbookClientError(f"Download request failed: {e}") from e

    def run_query(
        self,
        query: str,
        agent_url: str | None = None,
        file_uploads: list[str] | None = None,
        timeout_sec: int = 600,
        http_timeout: int = 30,
    ) -> dict[str, Any]:
        """
        Run a query on the current session.

        Args:
            query: The query text to execute
            agent_url: Optional custom agent URL
            file_uploads: Optional list of file URLs to attach as supplementary files.
                         These URLs should be accessible by the browser (HTTP/HTTPS URLs).
                         Files will be attached to the AI agent for context.
            timeout_sec: Max time for query execution on server in sec (default 600s = 10 minutes)
            http_timeout: HTTP request timeout in seconds for the POST request itself (default 30s)

        Returns:
            Response data containing queryId and success status

        Raises:
            WorkbookClientError: If the query fails to start
        """
        if not self.session_id:
            raise WorkbookClientError("No active session")

        url = f"{self.base_url}/sessions/{self.session_id}/run_agent_query"
        # Convert timeout_sec to milliseconds for the server API
        payload: dict[str, Any] = {"query": query, "timeout_ms": timeout_sec * 1000}
        if agent_url:
            payload["agent_url"] = agent_url
        if file_uploads:
            payload["file_uploads"] = file_uploads

        try:
            headers = self.insert_server_id_header({})
            response = self._session.post(url, json=payload, headers=headers, timeout=http_timeout)
            response.raise_for_status()
            data = response.json()

            if not data.get("success") or not data.get("queryId"):
                raise WorkbookClientError(f"Failed to start query: {data}")

            return data
        except requests.RequestException as e:
            raise WorkbookClientError(f"Query request failed: {e}") from e

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=8),
        retry=retry_if_exception_type(WorkbookClientError),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    def get_query_status(self, query_id: str, timeout: int = 30) -> dict[str, Any]:
        """
        Get the status of a running query.

        Args:
            query_id: The query ID to check
            timeout: Request timeout in seconds

        Returns:
            Query status data

        Raises:
            WorkbookClientError: If the status check fails
        """
        if not self.session_id:
            raise WorkbookClientError("No active session")

        url = f"{self.base_url}/sessions/{self.session_id}/agent_queries/{query_id}"

        try:
            headers = self.insert_server_id_header({})
            response = self._session.get(url, headers=headers, timeout=timeout)
            response.raise_for_status()
            data = response.json()

            if not data.get("query"):
                raise WorkbookClientError(f"Invalid query status response: {data}")

            return data["query"]
        except requests.RequestException as e:
            raise WorkbookClientError(f"Status check failed: {e}") from e

    def wait_for_query_completion(
        self,
        query_id: str,
        max_wait_seconds: int | None = None,
        poll_interval: float = 5.0,
        verbose: bool = False,
    ) -> dict[str, Any]:
        """
        Wait for a query to complete by polling its status.

        Args:
            query_id: The query ID to wait for
            max_wait_seconds: Maximum time to wait in seconds (default None = wait indefinitely)
            poll_interval: Time between status checks in seconds
            verbose: Whether to print status updates

        Returns:
            Final query data including duration

        Raises:
            WorkbookClientError: If the query fails
            QueryTimeoutError: If the query times out
        """
        start_time = time.time()

        while True:
            query_data = self.get_query_status(query_id)
            status = query_data.get("status")
            elapsed = time.time() - start_time

            if verbose:
                print(f"   Status: {status} ({elapsed:.0f}s)")

            if status == "completed":
                query_data["durationMs"] = int(elapsed * 1000)
                return query_data

            if status == "error" or status == "failed":
                error = query_data.get("error", "Unknown error")
                raise WorkbookClientError(f"Query failed: {error}")

            if max_wait_seconds is not None and elapsed > max_wait_seconds:
                raise QueryTimeoutError(f"Query timed out after {max_wait_seconds}s")

            time.sleep(poll_interval)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=8),
        retry=retry_if_exception_type(WorkbookClientError),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    def get_query_data(self, query_id: str, timeout: int = 30) -> dict[str, Any]:
        """
        Get share link and conversation data for a completed query.

        This retrieves both the share link and full conversation history
        for a completed query. The query must be in 'completed' status.

        Args:
            query_id: The query ID to get data for
            timeout: Request timeout in seconds

        Returns:
            Query data containing:
            - share_link: Public URL for sharing the workbook
            - share_id: Unique identifier for the share link
            - conversation: Full message history with metadata
            - console_errors: Errors captured during query execution

        Raises:
            WorkbookClientError: If the data retrieval fails or query not completed

        Example:
            >>> query_res = client.run_query("Calculate sum")
            >>> client.wait_for_query_completion(query_res["queryId"])
            >>> data = client.get_query_data(query_res["queryId"])
            >>> print(f"Share link: {data['share_link']}")
        """
        if not self.session_id:
            raise WorkbookClientError("No active session")

        url = f"{self.base_url}/sessions/{self.session_id}/agent_queries/{query_id}/data"

        try:
            headers = self.insert_server_id_header({})
            response = self._session.get(url, headers=headers, timeout=timeout)
            response.raise_for_status()
            data = response.json()

            if not data.get("success"):
                error = data.get("error", "Unknown error")
                raise WorkbookClientError(f"Failed to get query data: {error}")

            return data
        except requests.RequestException as e:
            raise WorkbookClientError(f"Query data request failed: {e}") from e

    def execute(self, code: str, timeout: int = 30) -> Any:
        """
        Execute JavaScript code on the headless server.

        The code is executed in a context where 'workbook' is available,
        which is the main GrapeCity SpreadJS Workbook object.

        Args:
            code: JavaScript code to execute. Should return a value.
            timeout: Request timeout in seconds

        Returns:
            The result of the JavaScript execution (JSON-serializable types)

        Raises:
            WorkbookClientError: If the execution fails

        Example:
            >>> result = client.execute('return workbook.getActiveSheet().getCell("A1").value();')
            >>> client.execute('workbook.getActiveSheet().getCell("A1").value(42);')
        """
        if not self.session_id:
            raise WorkbookClientError("No active session")

        url = f"{self.base_url}/sessions/{self.session_id}/execute_code"
        payload = {"code": code}

        try:
            headers = self.insert_server_id_header({})
            response = self._session.post(url, json=payload, headers=headers, timeout=timeout)
            response.raise_for_status()
            data = response.json()

            if data.get("success"):
                return data.get("result")
            else:
                error = data.get("error", "Unknown error")
                raise WorkbookClientError(f"Execution failed: {error}")

        except requests.RequestException as e:
            raise WorkbookClientError(f"Request failed: {e}") from e

    def close(self) -> None:
        """
        Close the session and clean up resources.

        This terminates the session on the server and closes the HTTP session.
        """
        if self.session_id:
            url = f"{self.base_url}/sessions/{self.session_id}"
            try:
                headers = self.insert_server_id_header({})
                self._session.delete(url, headers=headers, timeout=10)
            except requests.RequestException:
                # Best effort cleanup
                pass
            finally:
                self.session_id = None

        self._session.close()

    def __enter__(self) -> "WorkbookClient":
        """Context manager entry."""
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Context manager exit - ensures cleanup."""
        self.close()

    def __del__(self) -> None:
        """Destructor - cleanup if not already done."""
        try:
            self.close()
        except Exception:
            pass

    def insert_server_id_header(self, headers: dict[str, str]) -> dict[str, str]:
        """Insert the server ID header into the headers."""
        if self.server_id:
            headers["fly-force-instance-id"] = self.server_id
        return headers
