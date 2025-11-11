"""
Example: Download and run benchmark tasks against session API

This example demonstrates how to:
1. Download a benchmark task (with initial file and user query)
2. Upload the initial file to a session
3. Execute the user query
4. Download the results

Prerequisites:
- Install sheet_env_sdk: pip install -e rl_env/envs/sheet_env/sheet_env_sdk
- Set environment variables or update Config below
"""

import asyncio
import logging
import os
import uuid
from pathlib import Path

import httpx
from sheet_env_sdk.clients.benchmark import BenchmarkClient
from sheet_env_sdk.clients.session import SheetSessionClient
from sheet_env_sdk.config import Config
from sheet_env_sdk.models import TaskDefinition

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class BenchmarkTaskRunner:
    """Runner for benchmark tasks against session API."""

    def __init__(
        self,
        session_url: str,
        benchmark_url: str,
        api_url: str,
        bearer_token: str = "dummy-token",
    ):
        """Initialize the task runner.

        Args:
            session_url: Session API base URL (e.g., https://api.example.com)
            benchmark_url: Benchmark service URL
            api_url: SpreadJS frontend URL (e.g., https://pr-sc-2442.shortcut.ai)
            bearer_token: Authentication token
        """
        self.session_url = session_url
        self.api_url = api_url

        # Initialize SDK clients
        config = Config(
            session_url=session_url,
            benchmark_url=benchmark_url,
            api_url=api_url,
            bearer_token=bearer_token,
        )

        self.benchmark_client = BenchmarkClient(
            base_url=str(config.benchmark_url),
            bearer_token=config.bearer_token,
            timeout=config.default_timeout,
        )

        self.session_client = SheetSessionClient(
            base_url=str(config.session_url),
            bearer_token=config.bearer_token,
            timeout=config.session_timeout,
        )

        # HTTP client for direct API calls
        self.http_client = httpx.AsyncClient(timeout=120.0)

    async def cleanup(self):
        """Cleanup resources."""
        await self.http_client.aclose()

    async def get_task(self, task_id: str) -> TaskDefinition:
        """Download task definition from benchmark service.

        Args:
            task_id: The benchmark task ID

        Returns:
            TaskDefinition with user_query, initial_file, and file_uploads
        """
        logger.info(f"Fetching task definition: {task_id}")
        task_def = await self.benchmark_client.get_task_definition(task_id)

        logger.info(f"Task definition:")
        logger.info(f"  user_query: {task_def.user_query}")
        logger.info(f"  initial_file: {task_def.initial_file}")
        logger.info(f"  file_uploads: {task_def.file_uploads}")

        return task_def

    def download_file(self, file_path: str, dest_dir: str = "./downloads") -> str:
        """Download a file from benchmark service.

        Args:
            file_path: Relative file path on benchmark service
            dest_dir: Local directory to save file

        Returns:
            Path to downloaded file
        """
        # Create destination directory
        Path(dest_dir).mkdir(parents=True, exist_ok=True)

        # Generate local filename
        filename = Path(file_path).name
        dest_path = os.path.join(dest_dir, filename)

        logger.info(f"Downloading file: {file_path} -> {dest_path}")

        # Download file (synchronous)
        local_path = self.benchmark_client.download_file(file_path, dest_path)

        logger.info(f"File downloaded: {local_path}")
        return local_path

    async def create_session(self, session_id: str) -> dict:
        """Create a new SpreadJS session.

        Args:
            session_id: Unique session identifier

        Returns:
            Session creation response
        """
        logger.info(f"Creating session: {session_id}")

        result = await self.session_client.create_session(
            session_id=session_id,
            spreadsheet_type="spreadjs",
            init_file_url=None,  # We'll upload files separately
            api_url=self.api_url,
            agent_url=f"{self.session_url}/agents",  # Use proxy
            use_proxy=True,
        )

        logger.info(f"Session created: {session_id}")
        return result

    async def wait_for_session_ready(self, session_id: str, timeout: int = 120) -> bool:
        """Wait for session to become ready.

        Args:
            session_id: Session identifier
            timeout: Maximum seconds to wait

        Returns:
            True if session is ready, False if timeout
        """
        logger.info(f"Waiting for session to be ready: {session_id}")

        is_ready = await self.session_client.wait_for_ready(
            session_id=session_id,
            timeout_seconds=timeout,
        )

        if is_ready:
            logger.info(f"✓ Session ready: {session_id}")
        else:
            logger.error(f"✗ Session not ready after {timeout}s: {session_id}")

        return is_ready

    async def upload_file(self, session_id: str, file_path: str) -> str:
        """Upload a local file to the session.

        Args:
            session_id: Session identifier
            file_path: Path to local file

        Returns:
            file:// URL to use in subsequent operations
        """
        logger.info(f"Uploading file to session: {file_path}")

        with open(file_path, "rb") as f:
            response = await self.http_client.post(
                f"{self.session_url}/sessions/{session_id}/upload_file",
                files={"file": (Path(file_path).name, f)},
            )
            response.raise_for_status()
            result = response.json()

        file_url = result["file_url"]
        logger.info(f"File uploaded: {file_url}")

        return file_url

    async def execute_user_query(
        self,
        session_id: str,
        user_query: str,
        file_uploads: list[str] = None,
        timeout_ms: int = 600000,
    ) -> dict:
        """Execute a user query in the session.

        Args:
            session_id: Session identifier
            user_query: The query to execute
            file_uploads: Optional list of file:// URLs
            timeout_ms: Query timeout in milliseconds

        Returns:
            Execution result with status
        """
        logger.info(f"Executing user query: {user_query}")

        response = await self.http_client.post(
            f"{self.session_url}/sessions/{session_id}/user_input",
            json={
                "user_query": user_query,
                "file_uploads": file_uploads or [],
                "timeout_ms": timeout_ms,
            },
        )
        response.raise_for_status()
        result = response.json()

        logger.info(f"Query result: {result['status']}")
        return result

    async def download_checkpoint(self, session_id: str, output_path: str):
        """Download the final spreadsheet checkpoint.

        Args:
            session_id: Session identifier
            output_path: Where to save the checkpoint file
        """
        logger.info(f"Downloading checkpoint: {session_id}")

        checkpoint_data = await self.session_client.get_checkpoint(session_id)

        if checkpoint_data:
            with open(output_path, "wb") as f:
                f.write(checkpoint_data)
            logger.info(f"Checkpoint saved: {output_path}")
        else:
            logger.error("Failed to download checkpoint")

    async def delete_session(self, session_id: str):
        """Delete the session and cleanup resources.

        Args:
            session_id: Session identifier
        """
        logger.info(f"Deleting session: {session_id}")
        success = await self.session_client.delete_session(session_id)

        if success:
            logger.info(f"✓ Session deleted: {session_id}")
        else:
            logger.error(f"✗ Failed to delete session: {session_id}")

    async def run_task(
        self,
        task_id: str,
        session_id: str = None,
        download_checkpoint: bool = True,
    ) -> dict:
        """Run a complete benchmark task.

        Args:
            task_id: Benchmark task ID
            session_id: Optional session ID (auto-generated if not provided)
            download_checkpoint: Whether to download final checkpoint

        Returns:
            dict with execution results
        """
        session_id = session_id or f"task-{task_id}-{uuid.uuid4().hex[:8]}"

        try:
            # Step 1: Get task definition
            logger.info("=" * 60)
            logger.info(f"Step 1: Fetching task {task_id}")
            logger.info("=" * 60)
            task_def = await self.get_task(task_id)

            # Step 2: Download initial file
            logger.info("\n" + "=" * 60)
            logger.info(f"Step 2: Downloading initial file")
            logger.info("=" * 60)
            initial_file_local = self.download_file(task_def.initial_file)

            # Step 3: Download supplementary files (if any)
            file_uploads_local = []
            if task_def.file_uploads:
                logger.info("\n" + "=" * 60)
                logger.info(f"Step 3: Downloading supplementary files")
                logger.info("=" * 60)
                for file_path in task_def.file_uploads:
                    local_path = self.download_file(file_path)
                    file_uploads_local.append(local_path)

            # Step 4: Create session
            logger.info("\n" + "=" * 60)
            logger.info(f"Step 4: Creating session {session_id}")
            logger.info("=" * 60)
            await self.create_session(session_id)

            # Step 5: Wait for session to be ready
            logger.info("\n" + "=" * 60)
            logger.info(f"Step 5: Waiting for session to be ready")
            logger.info("=" * 60)
            is_ready = await self.wait_for_session_ready(session_id)

            if not is_ready:
                raise Exception("Session did not become ready in time")

            # Step 6: Upload initial file
            logger.info("\n" + "=" * 60)
            logger.info(f"Step 6: Uploading initial file")
            logger.info("=" * 60)
            initial_file_url = await self.upload_file(session_id, initial_file_local)

            # Step 7: Upload supplementary files
            file_uploads_urls = []
            if file_uploads_local:
                logger.info("\n" + "=" * 60)
                logger.info(f"Step 7: Uploading supplementary files")
                logger.info("=" * 60)
                for local_path in file_uploads_local:
                    file_url = await self.upload_file(session_id, local_path)
                    file_uploads_urls.append(file_url)

            # Step 8: Execute user query
            logger.info("\n" + "=" * 60)
            logger.info(f"Step 8: Executing user query")
            logger.info("=" * 60)
            result = await self.execute_user_query(
                session_id=session_id,
                user_query=task_def.user_query,
                file_uploads=file_uploads_urls,
            )

            # Step 9: Download checkpoint (optional)
            if download_checkpoint:
                logger.info("\n" + "=" * 60)
                logger.info(f"Step 9: Downloading checkpoint")
                logger.info("=" * 60)
                checkpoint_path = f"./results/{session_id}_checkpoint.xlsx"
                Path("./results").mkdir(exist_ok=True)
                await self.download_checkpoint(session_id, checkpoint_path)

            # Step 10: Cleanup
            logger.info("\n" + "=" * 60)
            logger.info(f"Step 10: Cleanup")
            logger.info("=" * 60)
            await self.delete_session(session_id)

            logger.info("\n" + "=" * 60)
            logger.info(f"✓ Task {task_id} completed successfully!")
            logger.info("=" * 60)

            return {
                "task_id": task_id,
                "session_id": session_id,
                "status": result["status"],
                "checkpoint_path": checkpoint_path if download_checkpoint else None,
            }

        except Exception as e:
            logger.error(f"\n✗ Task {task_id} failed: {e}")

            # Attempt cleanup
            try:
                await self.delete_session(session_id)
            except Exception:
                pass

            raise


async def main():
    """Main example function."""

    # Configuration (update these values)
    SESSION_API_URL = os.getenv("SESSION_API_URL", "https://api.example.com")
    BENCHMARK_URL = os.getenv("BENCHMARK_URL", "https://benchmark.example.com")
    SPREADJS_URL = os.getenv("SPREADJS_URL", "https://pr-sc-2442.shortcut.ai")
    BEARER_TOKEN = os.getenv("BEARER_TOKEN", "dummy-token")
    TASK_ID = os.getenv("TASK_ID", "shortcut_challenge_1")

    # Create runner
    runner = BenchmarkTaskRunner(
        session_url=SESSION_API_URL,
        benchmark_url=BENCHMARK_URL,
        api_url=SPREADJS_URL,
        bearer_token=BEARER_TOKEN,
    )

    try:
        # Run the task
        result = await runner.run_task(
            task_id=TASK_ID,
            download_checkpoint=True,
        )

        print("\n" + "=" * 60)
        print("FINAL RESULT:")
        print("=" * 60)
        print(f"Task ID:         {result['task_id']}")
        print(f"Session ID:      {result['session_id']}")
        print(f"Status:          {result['status']}")
        print(f"Checkpoint:      {result['checkpoint_path']}")
        print("=" * 60)

    finally:
        await runner.cleanup()


if __name__ == "__main__":
    # Run the example
    asyncio.run(main())
