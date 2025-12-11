"""Async HTTP client for benchmark API."""

import asyncio
from pathlib import Path
from typing import Any

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from ..utils.exceptions import APIError


class BenchmarkAPIClient:
    """
    Async HTTP client for benchmark API.

    Handles:
    - Authentication (if needed)
    - Request/response formatting
    - Error handling and retries
    - Rate limiting
    """

    def __init__(
        self,
        base_url: str,
        max_concurrent: int = 20,
        timeout: int = 600,
        auth_token: str | None = None,
    ):
        """
        Initialize client with base URL and concurrency limit.

        Args:
            base_url: Base URL for API
            max_concurrent: Maximum concurrent requests
            timeout: Request timeout in seconds
            auth_token: Optional authorization token
        """
        self.base_url = base_url.rstrip("/")
        self.max_concurrent = max_concurrent
        self.timeout = timeout
        self.auth_token = auth_token
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self):
        """Async context manager entry."""
        headers = {}
        if self.auth_token:
            headers["Authorization"] = f"ApiKey {self.auth_token}"

        self._client = httpx.AsyncClient(timeout=self.timeout, headers=headers)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self._client:
            await self._client.aclose()

    async def create_task(
        self,
        task_id: str,
        initial_file: bytes,
        user_query: str,
        golden_file: bytes | None = None,
        supplementary_files: list[tuple[str, bytes]] | None = None,
        tags: list[str] | None = None,
        initial_filename: str | None = None,
        golden_filename: str | None = None,
    ) -> dict:
        """
        POST /create-test (API endpoint uses "test" but we call it "task" in codebase)

        Args:
            task_id: Task identifier
            initial_file: Initial Excel file content
            user_query: Task query/prompt
            golden_file: Optional golden file content
            supplementary_files: Optional list of (filename, content) tuples
            tags: Optional list of tags for this task
            initial_filename: Optional filename for initial file (defaults to "init.xlsx")
            golden_filename: Optional filename for golden file (defaults to "golden.xlsx")

        Returns:
            API response dict with task details

        Raises:
            APIError: If request fails
        """
        files_dict: dict[str, tuple[str, bytes, str]] = {
            "initial_file": (
                initial_filename or "init.xlsx",
                initial_file,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
        }

        data: dict[str, str | list[str]] = {
            "task_id": task_id,
            "user_query": user_query,
        }

        if tags:
            data["tags"] = tags

        if golden_file:
            files_dict["golden_file"] = (
                golden_filename or "golden.xlsx",
                golden_file,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        files: dict[str, tuple[str, bytes, str]] | list[tuple[str, tuple[str, bytes, str]]]
        if supplementary_files:
            # For multiple files with the same field name in httpx, use a list of tuples
            # where each tuple is (field_name, file_tuple)
            supplementary_list = [
                ("supplementary_files", (filename, content, self._get_content_type(filename)))
                for filename, content in supplementary_files
            ]
            # Merge with existing files dict - need to convert to list format
            files_list = [(k, v) for k, v in files_dict.items()]
            files_list.extend(supplementary_list)
            files = files_list
        else:
            files = files_dict

        return await self._request(
            method="POST",
            endpoint="/create-test",
            data=data,
            files=files,
        )

    async def start_benchmark(
        self,
        target_url: str,
        task_ids: dict[str, int] | None = None,
        tags: list[str] | None = None,
        require_all_tags: bool = False,
        repeat_count: int = 1,
        programmatic_only: bool = False,
        model: str = "claude-sonnet-4-5-20250929",
        agent_mode: str | None = None,
        pr_link: str = "",
        agent_commit_id: str = "",
        large: bool = False,
        num_verification_runs: int = 1,
        max_concurrent_sessions: int | None = None,
    ) -> dict:
        """
        POST /start-benchmark

        Args:
            target_url: Base URL for benchmark execution (REQUIRED)
            task_ids: Optional dict mapping task IDs to integers
            tags: Optional list of tags to filter by (alternative to task_ids)
            require_all_tags: Require all specified tags match
            repeat_count: Number of runs per task
            programmatic_only: If True, only run programmatic verification
            model: Model identifier
            agent_mode: Optional agent execution mode
            pr_link: Pull request reference
            agent_commit_id: Agent version identifier
            large: Use large-scale configuration
            num_verification_runs: Number of verification repetitions
            max_concurrent_sessions: Maximum number of concurrent sessions (None = unlimited)

        Returns:
            API response dict with run_id

        Raises:
            APIError: If request fails
        """
        json_data: dict[str, Any] = {
            "target_url": target_url,
            "repeat_count": repeat_count,
            "programmatic_only": programmatic_only,
            "trigger_analysis": False,
            "model": model,
            "pr_link": pr_link,
            "agent_commit_id": agent_commit_id,
            "large": large,
            "num_verification_runs": num_verification_runs,
            "require_all_tags": require_all_tags,
        }

        # Either task_ids OR tags must be provided
        if task_ids:
            json_data["tests"] = task_ids  # API expects "tests" key
        elif tags:
            json_data["tags"] = tags
        else:
            raise ValueError("Either 'task_ids' or 'tags' must be provided")

        if agent_mode:
            json_data["agent_mode"] = agent_mode

        if max_concurrent_sessions is not None:
            json_data["max_concurrent_sessions"] = max_concurrent_sessions

        response = await self._request(
            method="POST",
            endpoint="/start-benchmark",
            json=json_data,
        )

        # Normalize response - ensure run_id field exists
        # API may return different field names (run_id, job_id, request_id)
        if "run_id" not in response:
            run_id = response.get("job_id") or response.get("request_id")
            if run_id:
                response["run_id"] = run_id

        return response

    async def get_run_status(self, run_id: str) -> dict:
        """
        GET /runs/{run_id}/status

        Args:
            run_id: Run identifier

        Returns:
            Normalized response dict with status:
            {
                "total": int,
                "completed": int,
                "failed": int,
                ...original fields...
            }

        Raises:
            APIError: If request fails
        """
        response = await self._request(
            method="GET",
            endpoint=f"/runs/{run_id}/status",
        )

        # Normalize field names - API may use different naming conventions
        # Preserve original fields but add normalized ones
        if "total" not in response:
            response["total"] = response.get("total_tasks", 0)

        if "completed" not in response:
            response["completed"] = response.get(
                "completed_stage1",
                response.get("completed_tasks", 0),
            )

        if "failed" not in response:
            response["failed"] = response.get("failed_stage1", 0)

        return response

    async def get_run_details(self, run_id: str, include_metadata: bool = False) -> dict:
        """
        GET /v1/benchmark-runs/{run_id}

        Args:
            run_id: Run identifier
            include_metadata: Include full conversation history (may be large)

        Returns:
            API response dict with detailed results

        Raises:
            APIError: If request fails
        """
        params = {}
        if include_metadata:
            params["include_metadata"] = "true"

        return await self._request(
            method="GET",
            endpoint=f"/v1/benchmark-runs/{run_id}",
            params=params if params else None,
        )

    async def get_programmatic_scores(self, run_id: str) -> dict:
        """
        GET /runs/{run_id}/programmatic-scores

        Args:
            run_id: Run identifier

        Returns:
            API response dict with programmatic scores:
            {
                "programmatic_scores": [
                    {
                        "task_id": str,
                        "score": float,
                        ...
                    },
                    ...
                ]
            }

        Raises:
            APIError: If request fails
        """
        return await self._request(
            method="GET",
            endpoint=f"/runs/{run_id}/programmatic-scores",
        )

    async def get_task_execution_detail(
        self,
        benchmark_run_id: str,
        task_id: str,
        include_trace: bool = True,
        include_verifications: bool = True,
    ) -> dict:
        """
        GET /v1/benchmark-runs/{benchmark_run_id}/{task_id}

        Get detailed execution information for a specific task in a benchmark run,
        including all execution attempts, verification results, and optionally agent trace.

        Args:
            benchmark_run_id: Benchmark run identifier
            task_id: Task identifier
            include_trace: Include agent trace with message history (default: True, can be large)
            include_verifications: Include verification details (default: True)

        Returns:
            API response dict with:
            {
                "benchmark_run_id": str,
                "task_id": str,
                "executions": [
                    {
                        "agent_trace": {
                            "message_history": [...],
                            "trace_id": str,
                            ...
                        },
                        "verification_results": [...],
                        ...
                    },
                    ...
                ],
                ...
            }

        Raises:
            APIError: If request fails
        """
        params = {
            "include_trace": include_trace,
            "include_verifications": include_verifications,
        }

        return await self._request(
            method="GET",
            endpoint=f"/v1/benchmark-runs/{benchmark_run_id}/{task_id}",
            params=params,
        )

    async def get_task(self, task_id: str) -> dict:
        """
        GET /tests/{task_id}

        Args:
            task_id: Task identifier

        Returns:
            Task dict

        Raises:
            APIError: If request fails
        """
        return await self._request(
            method="GET",
            endpoint=f"/tests/{task_id}",
        )

    async def get_tasks(
        self,
        filter_tags: list[str] | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 500,
        require_all_tags: bool = True,
    ) -> dict:
        """
        GET /benchmark/tasks with filters

        Args:
            filter_tags: Optional list of tags to filter by
            search: Optional search query (task_id, user_query, or tags)
            page: Page number (default: 1)
            page_size: Items per page (default: 500, max: 1000)
            require_all_tags: If True, returns tasks with ALL tags (AND logic).
                             If False, returns tasks with ANY tag (OR logic, API default).
                             Default: True

        Returns:
            Dict with pagination info and tasks list

        Raises:
            APIError: If request fails
        """
        params: dict[str, int | list[str] | str] = {
            "page": page,
            "page_size": min(page_size, 1000),  # Respect max
        }

        if filter_tags:
            # Tags are sent as query params - httpx will handle array serialization
            params["tags"] = filter_tags

        if search:
            params["search"] = search

        result = await self._request(
            method="GET",
            endpoint="/benchmark/tasks",
            params=params,
        )

        # If require_all_tags is True and multiple tags specified, filter client-side for AND logic
        if require_all_tags and filter_tags and len(filter_tags) > 1:
            filter_tags_set = set(filter_tags)
            result["tests"] = [
                task
                for task in result.get("tests", [])
                if filter_tags_set.issubset(set(task.get("tags", [])))
            ]

        return result

    async def set_task_tags(self, task_id: str, tags: list[str]) -> dict:
        """
        PUT /set-test-tags/{task_id} (API endpoint uses "test" but we call it "task" in codebase)

        Args:
            task_id: Task identifier
            tags: List of tags to set

        Returns:
            API response dict

        Raises:
            APIError: If request fails
        """
        return await self._request(
            method="PUT",
            endpoint=f"/set-test-tags/{task_id}",
            json={"tags": tags},
        )

    async def delete_task(self, task_id: str) -> dict:
        """
        DELETE /delete-test/{task_id} (API endpoint uses "test" but we call it "task" in codebase)

        Args:
            task_id: Task identifier

        Returns:
            API response dict

        Raises:
            APIError: If request fails
        """
        return await self._request(
            method="DELETE",
            endpoint=f"/delete-test/{task_id}",
        )

    async def create_tasks_batch(
        self,
        tasks: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """
        Create multiple tasks concurrently using semaphore-controlled parallelism.

        Args:
            tasks: List of dicts, each containing:
                - task_id: str (required)
                - initial_file: bytes (required)
                - user_query: str (required)
                - golden_file: bytes (optional)
                - supplementary_files: List[Tuple[str, bytes]] (optional)
                - tags: List[str] (optional)

        Returns:
            Dict with success/failure counts:
            {
                "created": int,
                "failed": int,
                "created_ids": List[str],
                "errors": List[Tuple[str, str]]  # (task_id, error_msg)
            }
        """

        async def create_one(task_params: dict):
            task_id = task_params.get("task_id")
            try:
                await self.create_task(
                    task_id=task_params["task_id"],
                    initial_file=task_params["initial_file"],
                    user_query=task_params["user_query"],
                    golden_file=task_params.get("golden_file"),
                    supplementary_files=task_params.get("supplementary_files"),
                    tags=task_params.get("tags"),
                    initial_filename=task_params.get("initial_filename"),
                    golden_filename=task_params.get("golden_filename"),
                )
                return (task_id, None)
            except Exception as e:
                return (None, (task_id, str(e)))

        results = await asyncio.gather(
            *[create_one(task_params) for task_params in tasks],
            return_exceptions=True,
        )

        created_ids = []
        errors = []
        for result in results:
            if isinstance(result, BaseException):
                errors.append(("unknown", str(result)))
            else:
                task_id, error = result
                if error:
                    errors.append(error)
                else:
                    created_ids.append(task_id)

        return {
            "created": len(created_ids),
            "failed": len(errors),
            "created_ids": created_ids,
            "errors": errors,
        }

    async def set_task_tags_batch(self, task_tag_pairs: list[tuple[str, list[str]]]) -> dict:
        """
        Set tags for multiple tasks concurrently using semaphore-controlled parallelism.

        Args:
            task_tag_pairs: List of (task_id, tags) tuples

        Returns:
            Dict with success/failure counts:
            {
                "updated": int,
                "failed": int,
                "updated_ids": List[str],
                "failed_ids": List[str]
            }
        """

        async def set_one(task_id: str, tags: list[str]):
            try:
                await self.set_task_tags(task_id, tags)
                return (task_id, None)
            except Exception as e:
                return (task_id, str(e))

        results = await asyncio.gather(
            *[set_one(task_id, tags) for task_id, tags in task_tag_pairs],
            return_exceptions=True,
        )

        updated_ids = []
        failed_ids = []
        for result in results:
            if isinstance(result, BaseException):
                failed_ids.append("unknown")
            else:
                task_id, error = result
                if error:
                    failed_ids.append(task_id)
                else:
                    updated_ids.append(task_id)

        return {
            "updated": len(updated_ids),
            "failed": len(failed_ids),
            "updated_ids": updated_ids,
            "failed_ids": failed_ids,
        }

    async def delete_tasks_batch(self, task_ids: list[str]) -> dict:
        """
        Delete multiple tasks concurrently using semaphore-controlled parallelism.

        Args:
            task_ids: List of task identifiers

        Returns:
            Dict with success/failure counts:
            {
                "deleted": int,
                "failed": int,
                "failed_ids": List[str]
            }

        Raises:
            APIError: If all deletions fail
        """
        tasks = [self.delete_task(task_id) for task_id in task_ids]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        deleted = sum(1 for r in results if not isinstance(r, Exception))
        failed_ids = [task_ids[i] for i, r in enumerate(results) if isinstance(r, Exception)]

        return {
            "deleted": deleted,
            "failed": len(failed_ids),
            "failed_ids": failed_ids,
        }

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError)),
    )
    async def _request(
        self,
        method: str,
        endpoint: str,
        json: dict | None = None,
        data: dict | None = None,
        files: dict | list[tuple[str, tuple[str, bytes, str]]] | None = None,
        params: dict | None = None,
    ) -> dict:
        """
        Internal request method with retry logic.

        Args:
            method: HTTP method
            endpoint: API endpoint (will be appended to base_url)
            json: Optional JSON body
            data: Optional form data
            files: Optional files dict
            params: Optional query parameters

        Returns:
            Parsed response dict

        Raises:
            APIError: If request fails after retries
        """
        if not self._client:
            raise APIError("Client not initialized. Use async context manager.")

        url = f"{self.base_url}{endpoint}"

        async with self._semaphore:
            try:
                response = await self._client.request(
                    method=method,
                    url=url,
                    json=json,
                    data=data,
                    files=files,
                    params=params,
                    timeout=self.timeout,
                )

                # Check for errors
                if response.status_code >= 400:
                    error_msg = f"API request failed: {method} {endpoint}"
                    try:
                        error_data = response.json()
                        error_msg = f"{error_msg}: {error_data}"
                    except Exception:
                        error_msg = f"{error_msg}: {response.text}"

                    raise APIError(error_msg, status_code=response.status_code)

                # Parse response
                if response.status_code == 204:
                    return {"status": "success"}

                try:
                    return response.json()
                except Exception:
                    # If response is not JSON, return text
                    return {"result": response.text}

            except httpx.TimeoutException as e:
                raise APIError(f"Request timeout: {method} {endpoint}") from e
            except httpx.NetworkError as e:
                raise APIError(f"Network error: {method} {endpoint}") from e
            except APIError:
                raise
            except Exception as e:
                raise APIError(f"Unexpected error: {method} {endpoint}: {str(e)}") from e

    async def export_task(self, task_id: str) -> bytes:
        """
        GET /export-test/{task_id}

        Export a single task as a ZIP file containing all task files
        (init file, golden file, prompt, tags, supplementary files).

        Args:
            task_id: Task identifier

        Returns:
            ZIP file content as bytes

        Raises:
            APIError: If export fails
        """
        if not self._client:
            raise APIError("Client not initialized. Use async context manager.")

        url = f"{self.base_url}/export-test/{task_id}"

        async with self._semaphore:
            try:
                response = await self._client.get(url, timeout=self.timeout)

                if response.status_code >= 400:
                    error_msg = f"Failed to export task {task_id}"
                    try:
                        error_data = response.json()
                        error_msg = f"{error_msg}: {error_data}"
                    except Exception:
                        error_msg = f"{error_msg}: {response.text}"
                    raise APIError(error_msg, status_code=response.status_code)

                return response.content

            except httpx.TimeoutException as e:
                raise APIError(f"Timeout exporting task {task_id}") from e
            except httpx.NetworkError as e:
                raise APIError(f"Network error exporting task {task_id}") from e
            except APIError:
                raise
            except Exception as e:
                raise APIError(f"Unexpected error exporting task {task_id}: {str(e)}") from e

    async def export_tasks_by_tags(
        self,
        tags: list[str],
        require_all: bool = False,
    ) -> bytes:
        """
        POST /export-tests-by-tags

        Export multiple tasks matching specified tags as a single ZIP file.

        Args:
            tags: List of tags to filter by
            require_all: If True, require ALL tags (AND). If False, require ANY tag (OR).

        Returns:
            ZIP file content as bytes containing all matching tasks

        Raises:
            APIError: If export fails
        """
        if not self._client:
            raise APIError("Client not initialized. Use async context manager.")

        url = f"{self.base_url}/export-tests-by-tags"
        json_data = {
            "tags": tags,
            "require_all": require_all,
        }

        async with self._semaphore:
            try:
                response = await self._client.post(
                    url,
                    json=json_data,
                    timeout=self.timeout,
                )

                if response.status_code >= 400:
                    error_msg = f"Failed to export tasks by tags {tags}"
                    try:
                        error_data = response.json()
                        error_msg = f"{error_msg}: {error_data}"
                    except Exception:
                        error_msg = f"{error_msg}: {response.text}"
                    raise APIError(error_msg, status_code=response.status_code)

                return response.content

            except httpx.TimeoutException as e:
                raise APIError(f"Timeout exporting tasks by tags {tags}") from e
            except httpx.NetworkError as e:
                raise APIError(f"Network error exporting tasks by tags {tags}") from e
            except APIError:
                raise
            except Exception as e:
                raise APIError(f"Unexpected error exporting tasks by tags {tags}: {str(e)}") from e

    async def download_file(self, file_path: str) -> bytes:
        """
        Download a file from the /files/ endpoint.

        Args:
            file_path: File path as returned by API (may include /data/ prefix)

        Returns:
            File content as bytes

        Raises:
            APIError: If download fails
        """
        # Normalize path - remove /data/ prefix if present
        # The API returns paths like "/data/task/..." but the /files/ endpoint
        # expects paths without the /data/ prefix
        if file_path.startswith("/data/"):
            file_path = file_path[6:]  # Remove "/data/"
        elif file_path.startswith("data/"):
            file_path = file_path[5:]  # Remove "data/"

        # Download file
        if not self._client:
            raise APIError("Client not initialized. Use async context manager.")
        response = await self._client.get(f"{self.base_url}/files/{file_path}")
        response.raise_for_status()
        return response.content

    def _get_content_type(self, filename: str) -> str:
        """
        Get content type based on file extension.

        Args:
            filename: Filename

        Returns:
            Content type string
        """
        ext = Path(filename).suffix.lower()
        content_types = {
            ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ".xls": "application/vnd.ms-excel",
            ".pdf": "application/pdf",
            ".csv": "text/csv",
            ".txt": "text/plain",
        }
        return content_types.get(ext, "application/octet-stream")
