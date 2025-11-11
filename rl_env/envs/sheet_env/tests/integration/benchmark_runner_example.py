"""
Simple example: Run benchmark task using only httpx (no SDK required)

This example shows how to run a benchmark task against the session API
using only httpx, without needing the sheet_env_sdk.

Prerequisites:
- pip install httpx
"""

import asyncio
import logging
import os
import time
import uuid
from pathlib import Path

import httpx

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def get_task_definition(benchmark_url: str, task_id: str) -> dict:
    """Fetch task definition from benchmark service."""
    logger.info(f"Fetching task: {task_id}")

    async with httpx.AsyncClient() as client:
        response = await client.get(f"{benchmark_url}/tests/{task_id}")
        response.raise_for_status()
        task = response.json()

    logger.info(f"  Query: {task['user_query']}")
    logger.info(f"  Initial file: {task['initial_file']}")
    logger.info(f"  File uploads: {task.get('file_uploads', [])}")

    return task


def download_file(benchmark_url: str, file_path: str, dest_dir: str = "./downloads") -> str:
    """Download file from benchmark service."""
    Path(dest_dir).mkdir(parents=True, exist_ok=True)

    filename = Path(file_path).name
    dest_path = os.path.join(dest_dir, filename)

    logger.info(f"Downloading: {filename}")

    # Strip leading slash from file_path
    clean_path = file_path.lstrip("/")
    url = f"{benchmark_url}/files/{clean_path}"

    with httpx.Client(timeout=60.0) as client:
        response = client.get(url)
        response.raise_for_status()

        with open(dest_path, "wb") as f:
            f.write(response.content)

    logger.info(f"  Saved to: {dest_path}")
    return dest_path


async def create_session(session_url: str, session_id: str, api_url: str) -> dict:
    """Create a new SpreadJS session."""
    logger.info(f"Creating session: {session_id}")

    async with httpx.AsyncClient(timeout=180.0) as client:
        response = await client.post(
            f"{session_url}/sessions",
            json={
                "session_id": session_id,
                "spreadsheet_type": "spreadjs",
                "api_url": api_url,
                "agent_url": f"{session_url}/agents",
                "use_proxy": True,
            }
        )
        response.raise_for_status()
        result = response.json()

    logger.info(f"  Status: {result['status']}")
    return result


async def wait_for_session_ready(session_url: str, session_id: str, timeout: int = 120) -> bool:
    """Wait for session to become ready."""
    logger.info(f"Waiting for session to be ready...")

    start_time = time.time()
    deadline = start_time + timeout

    async with httpx.AsyncClient(timeout=10.0) as client:
        while time.time() < deadline:
            try:
                response = await client.get(f"{session_url}/sessions/{session_id}")
                response.raise_for_status()
                session = response.json()

                if session.get("status") == "active" and session.get("is_alive"):
                    elapsed = time.time() - start_time
                    logger.info(f"  ✓ Session ready after {elapsed:.1f}s")
                    return True

            except Exception as e:
                logger.debug(f"  Waiting... ({e})")

            await asyncio.sleep(2.0)

    logger.error(f"  ✗ Session not ready after {timeout}s")
    return False


async def upload_file(session_url: str, session_id: str, file_path: str) -> str:
    """Upload file to session and get file:// URL."""
    logger.info(f"Uploading: {Path(file_path).name}")

    async with httpx.AsyncClient(timeout=120.0) as client:
        with open(file_path, "rb") as f:
            response = await client.post(
                f"{session_url}/sessions/{session_id}/upload_file",
                files={"file": (Path(file_path).name, f)}
            )
            response.raise_for_status()
            result = response.json()

    file_url = result["file_url"]
    logger.info(f"  file_url: {file_url}")
    return file_url


async def execute_query(
    session_url: str,
    session_id: str,
    user_query: str,
    file_uploads: list = None
) -> dict:
    """Execute user query in the session."""
    logger.info(f"Executing query: {user_query[:60]}...")

    async with httpx.AsyncClient(timeout=610.0) as client:
        response = await client.post(
            f"{session_url}/sessions/{session_id}/user_input",
            json={
                "user_query": user_query,
                "file_uploads": file_uploads or [],
                "timeout_ms": 600000,
            }
        )
        response.raise_for_status()
        result = response.json()

    logger.info(f"  Result: {result['status']}")
    return result


async def download_checkpoint(session_url: str, session_id: str, output_path: str):
    """Download final checkpoint."""
    logger.info(f"Downloading checkpoint...")

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            f"{session_url}/sessions/{session_id}/download_checkpoint"
        )
        response.raise_for_status()

        with open(output_path, "wb") as f:
            f.write(response.content)

    logger.info(f"  Saved to: {output_path}")


async def delete_session(session_url: str, session_id: str):
    """Delete the session."""
    logger.info(f"Deleting session...")

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.delete(f"{session_url}/sessions/{session_id}")
        response.raise_for_status()

    logger.info(f"  ✓ Session deleted")


async def run_benchmark_task(
    task_id: str,
    session_url: str,
    benchmark_url: str,
    api_url: str,
):
    """Run a complete benchmark task."""

    session_id = f"task-{task_id}-{uuid.uuid4().hex[:8]}"

    try:
        # Step 1: Get task definition
        print("\n" + "=" * 60)
        print(f"Step 1/9: Fetch task definition")
        print("=" * 60)
        task = await get_task_definition(benchmark_url, task_id)

        # Step 2: Download initial file
        print("\n" + "=" * 60)
        print(f"Step 2/9: Download initial file")
        print("=" * 60)
        initial_file = download_file(benchmark_url, task["initial_file"])

        # Step 3: Download supplementary files
        file_uploads_local = []
        if task.get("file_uploads"):
            print("\n" + "=" * 60)
            print(f"Step 3/9: Download supplementary files")
            print("=" * 60)
            for file_path in task["file_uploads"]:
                local_path = download_file(benchmark_url, file_path)
                file_uploads_local.append(local_path)

        # Step 4: Create session
        print("\n" + "=" * 60)
        print(f"Step 4/9: Create session")
        print("=" * 60)
        await create_session(session_url, session_id, api_url)

        # Step 5: Wait for ready
        print("\n" + "=" * 60)
        print(f"Step 5/9: Wait for session ready")
        print("=" * 60)
        is_ready = await wait_for_session_ready(session_url, session_id)
        if not is_ready:
            raise Exception("Session not ready")

        # Step 6: Upload initial file
        print("\n" + "=" * 60)
        print(f"Step 6/9: Upload initial file")
        print("=" * 60)
        initial_file_url = await upload_file(session_url, session_id, initial_file)

        # Step 7: Upload supplementary files
        file_urls = []
        if file_uploads_local:
            print("\n" + "=" * 60)
            print(f"Step 7/9: Upload supplementary files")
            print("=" * 60)
            for local_path in file_uploads_local:
                file_url = await upload_file(session_url, session_id, local_path)
                file_urls.append(file_url)

        # Step 8: Execute query
        print("\n" + "=" * 60)
        print(f"Step 8/9: Execute user query")
        print("=" * 60)
        result = await execute_query(
            session_url,
            session_id,
            task["user_query"],
            file_urls
        )

        # Step 9: Download checkpoint
        print("\n" + "=" * 60)
        print(f"Step 9/9: Download checkpoint")
        print("=" * 60)
        checkpoint_path = f"./results/{session_id}_checkpoint.xlsx"
        Path("./results").mkdir(exist_ok=True)
        await download_checkpoint(session_url, session_id, checkpoint_path)

        # Cleanup
        print("\n" + "=" * 60)
        print(f"Cleanup")
        print("=" * 60)
        await delete_session(session_url, session_id)

        # Success!
        print("\n" + "=" * 60)
        print(f"✓ TASK COMPLETED SUCCESSFULLY")
        print("=" * 60)
        print(f"Task ID:    {task_id}")
        print(f"Session ID: {session_id}")
        print(f"Status:     {result['status']}")
        print(f"Checkpoint: {checkpoint_path}")
        print("=" * 60)

        return {
            "task_id": task_id,
            "session_id": session_id,
            "status": result["status"],
            "checkpoint": checkpoint_path,
        }

    except Exception as e:
        logger.error(f"\n✗ Task failed: {e}")

        # Attempt cleanup
        try:
            await delete_session(session_url, session_id)
        except Exception:
            pass

        raise


async def main():
    """Main entry point."""

    # Configuration
    SESSION_URL = os.getenv("SESSION_API_URL", "https://api.example.com")
    BENCHMARK_URL = os.getenv("BENCHMARK_URL", "https://benchmark.example.com")
    SPREADJS_URL = os.getenv("SPREADJS_URL", "https://pr-sc-2442.shortcut.ai")
    TASK_ID = os.getenv("TASK_ID", "shortcut_challenge_1")

    print("=" * 60)
    print("Benchmark Task Runner")
    print("=" * 60)
    print(f"Session API:  {SESSION_URL}")
    print(f"Benchmark:    {BENCHMARK_URL}")
    print(f"SpreadJS:     {SPREADJS_URL}")
    print(f"Task ID:      {TASK_ID}")
    print("=" * 60)

    # Run task
    await run_benchmark_task(
        task_id=TASK_ID,
        session_url=SESSION_URL,
        benchmark_url=BENCHMARK_URL,
        api_url=SPREADJS_URL,
    )


if __name__ == "__main__":
    asyncio.run(main())
