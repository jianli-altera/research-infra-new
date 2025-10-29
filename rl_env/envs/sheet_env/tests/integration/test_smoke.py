"""Smoke tests - minimal integration tests to catch catastrophic failures.

These tests verify:
1. SDK can authenticate with real services
2. Can create and delete sessions
3. Can execute basic code
4. API contracts haven't changed dramatically

Run manually before releases:
    export SHEET_ENV_BEARER_TOKEN="your-token"
    pytest tests/integration/test_smoke.py -v -s -m integration
"""

import pytest


@pytest.mark.integration
@pytest.mark.smoke
@pytest.mark.timeout(180)  # 3 minute timeout
async def test_smoke_session_lifecycle(spreadsheet_env):
    """Smoke test: Can create, verify, and delete a real session.

    This is the most critical test - if this fails, the SDK is broken.

    Tests:
    - Authentication works
    - Can create real Modal session
    - Session becomes active
    - Can query session status
    - Can delete session
    """
    # Create session
    print(f"\n🔧 Creating session: {spreadsheet_env.session_id}")
    setup_result = await spreadsheet_env.setup(timeout_seconds=120)
    assert setup_result is True, "Failed to create session"
    print("✅ Session created successfully")

    # Verify session is active
    session = await spreadsheet_env.get_session()
    assert session is not None, "Session not found after creation"
    assert session["status"] == "active", f"Session not active: {session['status']}"
    assert session["session_id"] == spreadsheet_env.session_id
    print(f"✅ Session verified: {session['session_id']} is {session['status']}")

    # Delete session
    print("🧹 Cleaning up session...")
    teardown_result = await spreadsheet_env.teardown()
    assert teardown_result.is_success, f"Failed to delete session: {teardown_result.content.detail}"
    print("✅ Session deleted successfully")

    # Verify session is gone
    session_after = await spreadsheet_env.get_session()
    assert session_after is None or session_after["status"] != "active", (
        "Session still active after deletion"
    )
    print("✅ Session cleanup verified")


@pytest.mark.integration
@pytest.mark.smoke
@pytest.mark.timeout(240)  # 4 minute timeout
async def test_smoke_code_execution(spreadsheet_env):
    """Smoke test: Can execute simple JavaScript code.

    Tests:
    - Can execute code in real session
    - Code execution returns success
    - Can retrieve execution result
    - Checkpoint tracking works

    This verifies the agent proxy service is working.
    """
    # Setup session
    print(f"\n🔧 Creating session: {spreadsheet_env.session_id}")
    await spreadsheet_env.setup(timeout_seconds=120)
    print("✅ Session created")

    # Execute simple code
    simple_code = """
    async function execute() {
        // Simple test - just return a success message
        return "Hello from integration test!";
    }
    """

    print("⚡ Executing test code...")
    result = await spreadsheet_env.execute_code(simple_code)

    # Verify execution succeeded
    assert result.is_success, f"Code execution failed: {result.content.detail}"
    # Note: logs may be empty if code doesn't produce output, just verify it's a list
    assert isinstance(result.content.logs, list), "Expected logs to be a list"
    print("✅ Code executed successfully")
    print(f"   Detail: {result.content.detail}")
    print(f"   Logs: {result.content.logs}")

    # Verify checkpoint was created
    assert len(spreadsheet_env.tool_call_sequence) > 0, "No checkpoint created"
    checkpoint_id = spreadsheet_env.tool_call_sequence[-1]
    print(f"✅ Checkpoint created: {checkpoint_id}")

    # Try to get checkpoint
    checkpoint_bytes = await spreadsheet_env.get_checkpoint(checkpoint_id)
    assert checkpoint_bytes is not None, "Failed to retrieve checkpoint"
    assert len(checkpoint_bytes) > 0, "Checkpoint is empty"
    print(f"✅ Retrieved checkpoint: {len(checkpoint_bytes)} bytes")


@pytest.mark.integration
@pytest.mark.smoke
@pytest.mark.timeout(300)  # 5 minute timeout
async def test_smoke_task_workflow(integration_config, known_test_task_id):
    """Smoke test: Can fetch task and create environment from it.

    Tests:
    - Can fetch task from benchmark service
    - Can create environment from task
    - Task has expected structure
    - Can setup session with task file

    This verifies the benchmark service integration works.
    """
    from sheet_env_sdk.v0 import from_task

    # Fetch task and create environment
    print(f"\n📋 Fetching task: {known_test_task_id}")
    env, task = await from_task(
        task_id=known_test_task_id,
        config=integration_config,
    )

    try:
        # Verify task structure
        assert task.user_query, "Task has no user_query"
        assert task.initial_file, "Task has no initial_file"
        print("✅ Task fetched successfully")
        print(f"   Query: {task.user_query[:100]}...")
        print(f"   Initial file: {task.initial_file}")

        # Verify environment was created
        assert env.initial_file_path == task.initial_file
        print("✅ Environment created from task")

        # Setup session (this will download the task file)
        print("🔧 Setting up session with task file...")
        setup_result = await env.setup(timeout_seconds=120)
        assert setup_result is True, "Failed to setup session with task file"
        print("✅ Session setup with task file successful")

        # Verify session is active
        session = await env.get_session()
        assert session is not None
        assert session["status"] == "active"
        print(f"✅ Session active: {session['session_id']}")

    finally:
        # Cleanup
        print("🧹 Cleaning up...")
        await env.teardown()
        await env.close()
        print("✅ Cleanup complete")
