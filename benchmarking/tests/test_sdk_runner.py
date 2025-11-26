"""Simple integration test for SdkRunner using type_1 task."""

import os
import tempfile
from pathlib import Path

import pytest
import requests

from benchmarking.runners.sdk_runner import SdkRunner


@pytest.mark.asyncio
async def test_sdk_runner_type_1(auth_headers):
    """
    Integration test for SdkRunner with type_1 task.

    This test runs a real benchmark and verifies the result using the
    verification API.

    Uses:
    - Executor URL: $TEST_SESSION_API_URL env var (CI) or prod session API (local)
    - Test data file from benchmarking/tests/data/empty_file.xlsx
    """
    # Use deployed session API if available (for CI), otherwise default to prod
    executor_url = os.environ.get(
        "TEST_SESSION_API_URL",
        "https://fairies-dev--prod-spreadsheet-session-api.modal.run",
    )

    # Use default staging URLs
    environment_url = "https://staging.tryshortcut.ai"
    agent_url = "https://staging-agent.fundamentalresearch.ai"

    # Create runner instance
    runner = SdkRunner(
        executor_url=executor_url,
        environment_url=environment_url,
        agent_url=agent_url,
        timeout_seconds=300,  # 5 minutes for testing
    )

    # Use the test data file
    test_data_dir = Path(__file__).parent / "data"
    input_file = test_data_dir / "empty_file.xlsx"

    assert input_file.exists(), f"Test data file not found: {input_file}"

    # Create temporary output directory
    with tempfile.TemporaryDirectory() as tmpdir:
        # Simple query for type_1 task
        query = "type 1 into sheet 1, cell A1"

        print(f"\n🧪 Running SDK benchmark with query: {query}")
        print(f"   Input file: {input_file}")
        print(f"   Output dir: {tmpdir}")

        # Run the benchmark
        result = await runner.run(
            user_query=query,
            input_file=str(input_file),
            output_dir=tmpdir,
            task_name="type_1",
        )

        # Verify result structure
        print("\n📊 Result:")
        print(f"   Success: {result.success}")
        print(f"   Total time: {result.total_time_ms / 1000:.2f}s")
        print(f"   Output file: {result.output_file}")
        print(f"   Share link: {result.share_link}")
        print(f"   Conversation parts: {len(result.conversation_parts)}")

        assert result.success, f"Benchmark failed: {result.error}"
        assert result.output_file is not None, "No output file generated"
        assert Path(result.output_file).exists(), "Output file does not exist"
        assert result.total_time_ms > 0, "Invalid execution time"
        assert result.share_link, "No share link generated"

        # Verify with the verification API using file upload
        verification_api_url = (
            "https://shortcut-longdev--prod-verification-api-verification-api.modal.run"
        )

        print("\n🔍 Running verification for task_id=type_1...")

        # Upload the output file as a blob using /verify-with-file endpoint
        with open(result.output_file, "rb") as f:
            files = {"output_file": f}
            data = {"task_id": "type_1"}

            verify_response = requests.post(
                f"{verification_api_url}/learning/verify-with-file",
                files=files,
                data=data,
                headers=auth_headers,
                timeout=60,
            )

        # Verification must succeed with HTTP 200
        assert verify_response.status_code == 200, (
            f"Verification API returned {verify_response.status_code}: {verify_response.text}"
        )

        score_data = verify_response.json()
        print(f"   Verification score: {score_data.get('score', 'N/A')}")
        print(f"   Verification type: {score_data.get('verification_type', 'N/A')}")

        # Verify score is present and must be exactly 10
        assert "score" in score_data, "No score in verification response"
        score = score_data["score"]
        assert isinstance(score, (int, float)), f"Invalid score type: {type(score)}"
        assert score == 10, f"Score must be 10, got {score}"

        print("\n✅ Test completed successfully!")
