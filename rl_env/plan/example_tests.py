"""
Pattern tests for AI agents to learn from.

These tests demonstrate common rl_env usage patterns.
AI agents should copy these patterns when generating new code.

Each test has a "PATTERN:" comment explaining when to use it.

Run tests:
    pytest plan/example_tests.py -v

Coverage:
    pytest plan/example_tests.py --cov=rl_env --cov-report=term-missing
"""

import asyncio
import pytest
from unittest.mock import Mock, AsyncMock, patch
from typing import Optional

# After migration, these imports will work
# from rl_env.envs.sheet_env import SpreadsheetEnv
# from rl_env.exceptions import (
#     RetryableError,
#     FatalError,
#     NetworkError,
#     InvalidCodeError,
#     SessionSetupError,
#     TimeoutError,
# )
# from rl_env.config import settings


# ============================================================================
# PATTERN TESTS - Copy these patterns when generating code
# ============================================================================

@pytest.mark.asyncio
async def test_basic_workflow():
    """
    PATTERN: Basic task execution workflow.
    USE THIS: When user asks to "evaluate agent on task".

    Steps:
    1. Load task with from_task()
    2. Setup (check success)
    3. Execute code
    4. Get checkpoint
    5. Verify
    6. Cleanup (in finally block)
    """
    # MOCK: In real code, these would be actual imports
    env = Mock()
    task_def = {"user_query": "Calculate sales", "initial_file": "input.xlsx"}

    # Mock async methods
    env.setup = AsyncMock(return_value=True)
    env.execute_code = AsyncMock(return_value={
        "content": {"status": "success", "details": "Done"}
    })
    env.tool_call_sequence = ["checkpoint_1"]
    env.get_checkpoint = AsyncMock(return_value=b"fake_xlsx_data")
    env.verify_with_bytes = AsyncMock(return_value={
        "success": True,
        "score": 9.5,
        "verification_type": "accuracy"
    })
    env.teardown = AsyncMock()

    # PATTERN STARTS HERE - AI agents should copy this structure
    try:
        # 1. Setup (always check success)
        success = await env.setup(timeout_seconds=120)
        assert success, "Session setup failed"

        # 2. Execute code
        code = "async function execute() { return 'Success'; }"
        result = await env.execute_code(code, description="Test execution")
        assert result["content"]["status"] == "success"

        # 3. Get output from latest checkpoint
        checkpoint_id = env.tool_call_sequence[-1]
        output_bytes = await env.get_checkpoint(checkpoint_id)

        # 4. Verify
        verification = await env.verify_with_bytes(
            task_id="Task_3",
            file_bytes=output_bytes,
            summarize=False
        )
        assert verification["score"] > 0.0

    finally:
        # 5. Always cleanup
        await env.teardown()


@pytest.mark.asyncio
async def test_retry_on_transient_error():
    """
    PATTERN: Retry with exponential backoff on transient errors.
    USE THIS: When operations might fail transiently (network, rate limits).

    Key points:
    - Only retry RetryableError
    - Use exponential backoff
    - Limit retry attempts
    - Always re-raise after max retries
    """
    # MOCK: Simulates service that fails twice then succeeds
    call_count = 0

    async def flaky_operation():
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            # Mock RetryableError
            error = Exception("Network timeout")
            error.__class__.__name__ = "NetworkError"
            raise error
        return "success"

    # PATTERN STARTS HERE
    max_retries = 3
    for attempt in range(max_retries):
        try:
            result = await flaky_operation()
            break  # Success, exit retry loop
        except Exception as e:  # In real code: except RetryableError as e
            if attempt == max_retries - 1:
                # Max retries reached, re-raise
                raise
            # Exponential backoff: 1s, 2s, 4s
            wait_time = 2 ** attempt
            await asyncio.sleep(wait_time)

    assert result == "success"
    assert call_count == 3  # Failed twice, succeeded on third try


@pytest.mark.asyncio
async def test_do_not_retry_fatal_error():
    """
    PATTERN: Don't retry fatal errors.
    USE THIS: When error indicates permanent issue (bad code, auth failure).

    Key points:
    - Fatal errors should NOT be retried
    - Log error and fail fast
    - Examples: InvalidCodeError, AuthenticationError, ValidationError
    """
    # MOCK: Operation that fails with fatal error
    async def operation_with_bad_code():
        error = Exception("Syntax error in code")
        error.__class__.__name__ = "InvalidCodeError"
        raise error

    # PATTERN STARTS HERE
    try:
        result = await operation_with_bad_code()
        pytest.fail("Should have raised InvalidCodeError")
    except Exception as e:  # In real code: except FatalError as e
        # Don't retry - log and raise
        print(f"Fatal error, not retrying: {e}")
        # In production: logger.error("fatal_error", error=str(e))
        # Re-raise to caller
        assert "Syntax error" in str(e)


@pytest.mark.asyncio
async def test_multi_step_with_checkpointing():
    """
    PATTERN: Multi-step workflow with checkpoint recovery.
    USE THIS: For complex tasks requiring multiple operations.

    Key points:
    - Save checkpoint after each step
    - Can restore to any previous checkpoint
    - Useful for experimentation and recovery
    """
    # MOCK
    env = Mock()
    env.setup = AsyncMock(return_value=True)
    env.execute_code = AsyncMock(return_value={
        "content": {"status": "success"}
    })
    env.tool_call_sequence = []
    env.get_checkpoint = AsyncMock(return_value=b"data")
    env.restore_checkpoint = AsyncMock()
    env.teardown = AsyncMock()

    # PATTERN STARTS HERE
    try:
        await env.setup()

        # Step 1: Clean data
        result1 = await env.execute_code("// clean data")
        env.tool_call_sequence.append("checkpoint_1")
        checkpoint_1 = env.tool_call_sequence[-1]
        print(f"✅ Step 1 complete (checkpoint: {checkpoint_1})")

        # Step 2: Calculate
        result2 = await env.execute_code("// calculate")
        env.tool_call_sequence.append("checkpoint_2")
        checkpoint_2 = env.tool_call_sequence[-1]
        print(f"✅ Step 2 complete (checkpoint: {checkpoint_2})")

        # Step 3: Format (fails)
        try:
            result3 = await env.execute_code("// bad format code")
        except Exception as e:
            print(f"❌ Step 3 failed: {e}")
            # Restore to checkpoint 2 and try alternative
            await env.restore_checkpoint(checkpoint_2)
            print(f"🔄 Restored to checkpoint 2")

            # Try alternative formatting
            result3 = await env.execute_code("// alternative format")
            env.tool_call_sequence.append("checkpoint_3")

        # Get final output
        final_checkpoint = env.tool_call_sequence[-1]
        output = await env.get_checkpoint(final_checkpoint)

    finally:
        await env.teardown()


@pytest.mark.asyncio
async def test_batch_evaluation():
    """
    PATTERN: Evaluate multiple tasks concurrently.
    USE THIS: When evaluating agent on multiple tasks.

    Key points:
    - Use asyncio.gather() for parallel execution
    - Each task in separate environment
    - Collect results for analysis
    - Handle individual failures gracefully
    """
    # MOCK
    async def evaluate_single(task_id: str) -> dict:
        """Evaluate agent on single task."""
        # Simulate task execution
        await asyncio.sleep(0.01)
        return {
            "task_id": task_id,
            "score": 9.0 if task_id != "Task_2" else 5.0,
            "success": True
        }

    # PATTERN STARTS HERE
    task_ids = ["Task_1", "Task_2", "Task_3", "Task_4"]

    # Run evaluations in parallel
    results = await asyncio.gather(*[
        evaluate_single(task_id) for task_id in task_ids
    ], return_exceptions=True)

    # Filter out exceptions
    successful_results = [
        r for r in results
        if not isinstance(r, Exception)
    ]

    # Calculate statistics
    scores = [r["score"] for r in successful_results]
    avg_score = sum(scores) / len(scores)

    print(f"📊 Evaluated {len(task_ids)} tasks")
    print(f"   Successful: {len(successful_results)}")
    print(f"   Average score: {avg_score:.2f}")

    assert len(successful_results) == 4
    assert 5.0 <= avg_score <= 9.0


@pytest.mark.asyncio
async def test_configuration_validation():
    """
    PATTERN: Validate configuration before starting work.
    USE THIS: At application startup.

    Key points:
    - Check all required config present
    - Validate config values
    - Fail fast with helpful error message
    """
    # MOCK: Config object
    config = Mock()
    config.modal_token_id = "ak-valid-token"
    config.bearer_token = "secure-token"
    config.environment = "production"
    config.get_session_url = Mock(return_value="https://production--service.modal.run")

    # PATTERN STARTS HERE
    def validate_config(config) -> None:
        """Validate configuration."""
        # Check required fields
        required = ["modal_token_id", "bearer_token"]
        for field in required:
            value = getattr(config, field, None)
            if not value:
                raise ValueError(f"Missing required config: {field}")

        # Check for default/insecure values
        if config.bearer_token == "iloveshortcutai":
            raise ValueError("Insecure bearer token detected")

        # Validate environment-specific rules
        if config.environment == "production":
            url = config.get_session_url()
            if "staging" in url or "dev" in url:
                raise ValueError(f"Production cannot use non-prod URL: {url}")

    # Validate
    validate_config(config)  # Should pass
    print("✅ Configuration valid")


@pytest.mark.asyncio
async def test_error_context_preservation():
    """
    PATTERN: Preserve error context when re-raising.
    USE THIS: When catching errors to add context.

    Key points:
    - Add context without losing original error
    - Use exception chaining (raise ... from e)
    - Include relevant details in error message
    """
    # MOCK
    async def risky_operation(task_id: str):
        raise Exception("Database connection failed")

    # PATTERN STARTS HERE
    task_id = "Task_3"
    try:
        result = await risky_operation(task_id)
    except Exception as e:
        # Add context and re-raise with chaining
        raise Exception(
            f"Failed to execute task {task_id}: {str(e)}"
        ) from e


@pytest.mark.asyncio
async def test_timeout_handling():
    """
    PATTERN: Handle operations with timeout.
    USE THIS: For operations that might hang.

    Key points:
    - Use asyncio.wait_for()
    - Catch TimeoutError
    - Provide helpful timeout error message
    """
    # MOCK: Slow operation
    async def slow_operation():
        await asyncio.sleep(10)  # Takes 10 seconds
        return "done"

    # PATTERN STARTS HERE
    try:
        result = await asyncio.wait_for(
            slow_operation(),
            timeout=0.01  # 10ms timeout
        )
        pytest.fail("Should have timed out")
    except asyncio.TimeoutError:
        print("⏱️ Operation timed out as expected")
        # In production: raise TimeoutError("Operation timed out after 0.01s")


# ============================================================================
# ANTI-PATTERNS - Don't copy these!
# ============================================================================

@pytest.mark.skip(reason="Anti-pattern demonstration")
async def test_antipattern_silent_failure():
    """
    ANTI-PATTERN: Silently catching and ignoring errors.
    DON'T DO THIS: Errors should be logged or re-raised.
    """
    # BAD CODE - Don't copy this
    try:
        result = await risky_operation()
    except:  # Bare except - catches everything including KeyboardInterrupt
        pass  # Silently ignore - no logging, no context


@pytest.mark.skip(reason="Anti-pattern demonstration")
async def test_antipattern_no_cleanup():
    """
    ANTI-PATTERN: Not cleaning up resources.
    DON'T DO THIS: Always use try/finally for cleanup.
    """
    # BAD CODE - Don't copy this
    env = SpreadsheetEnv()
    await env.setup()
    result = await env.execute_code(code)
    # Missing: await env.teardown()
    # If execute_code() raises, teardown never called


@pytest.mark.skip(reason="Anti-pattern demonstration")
async def test_antipattern_retry_everything():
    """
    ANTI-PATTERN: Retrying all errors blindly.
    DON'T DO THIS: Only retry transient errors.
    """
    # BAD CODE - Don't copy this
    for attempt in range(10):
        try:
            result = await operation()
            break
        except Exception:  # Catches everything, even fatal errors
            await asyncio.sleep(1)
            # Will retry InvalidCodeError forever!


# ============================================================================
# HELPER FUNCTIONS - Reusable utilities
# ============================================================================

async def execute_with_retry(
    operation,
    max_retries: int = 3,
    base_delay: float = 1.0,
) -> any:
    """
    Execute operation with retry on transient errors.

    Args:
        operation: Async callable to execute
        max_retries: Maximum retry attempts
        base_delay: Base delay for exponential backoff

    Returns:
        Operation result

    Raises:
        Exception: After max retries or on fatal error

    Example:
        >>> result = await execute_with_retry(
        ...     lambda: env.setup(),
        ...     max_retries=3
        ... )
    """
    for attempt in range(max_retries):
        try:
            return await operation()
        except Exception as e:  # In real code: except RetryableError
            if attempt == max_retries - 1:
                raise
            delay = base_delay * (2 ** attempt)
            await asyncio.sleep(delay)


async def safe_cleanup(env) -> None:
    """
    Safely cleanup environment, logging errors.

    Args:
        env: Environment to cleanup

    Example:
        >>> try:
        ...     await env.execute_code(code)
        ... finally:
        ...     await safe_cleanup(env)
    """
    try:
        await env.teardown()
    except Exception as e:
        # Log but don't raise - cleanup errors shouldn't mask main error
        print(f"Warning: Cleanup failed: {e}")
        # In production: logger.warning("cleanup_failed", error=str(e))


if __name__ == "__main__":
    # Run tests
    pytest.main([__file__, "-v", "--tb=short"])
