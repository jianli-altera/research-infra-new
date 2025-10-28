"""
Integration tests for verifier trace persistence.

Tests that verifier_trace in VerificationResult is properly saved to the agent_traces table.

TEST JUSTIFICATION - Why each test is essential:
=================================================
test_verifier_trace_is_saved: Validates that verifier traces are inserted into agent_traces table
test_verifier_trace_is_retrieved: Validates that verifier traces are properly retrieved with verifications
test_multiple_verifier_traces: Validates multiple verifications can have different verifier traces
test_verifier_trace_with_all_fields: Validates all verifier trace fields are preserved

uv run pytest fundamental_ocean/tests/test_verifier_trace_persistence.py -v -s
"""

from fundamental_ocean.models import AgentTrace, BenchmarkExecution, VerificationResult


class TestVerifierTracePersistence:
    """Test that verifier traces are properly saved and retrieved."""

    def test_verifier_trace_is_saved(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that verifier_trace is saved to agent_traces table."""
        # Create execution with a verification that has a verifier_trace
        execution = BenchmarkExecution(**test_execution_data)

        verifier_trace = AgentTrace(
            agent_name="verifier",
            trace_id=f"verifier_trace_{unique_id}",
            message_history=[
                {"role": "system", "content": "You are a verifier"},
                {"role": "user", "content": "Verify this result"},
                {"role": "assistant", "content": "The result is correct"},
            ],
            model="claude-sonnet-4-20250514",
        )

        verifications = [
            VerificationResult(
                verification_id=f"v_with_trace_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=9.5,
                reason="Verified by agent",
                verifier_trace=verifier_trace,
            )
        ]

        result = ocean.executions.create(execution, verifications)
        created_id = cleanup_execution(result.id if result else None)

        # Retrieve and verify the verifier_trace is present
        fetched = ocean.executions.get(created_id)
        assert fetched is not None
        assert len(fetched.verifications) == 1

        verification = fetched.verifications[0]
        assert verification.verifier_trace is not None, "Verifier trace should be saved"
        assert verification.verifier_trace.agent_name == "verifier"
        assert verification.verifier_trace.trace_id == f"verifier_trace_{unique_id}"
        assert verification.verifier_trace.model == "claude-sonnet-4-20250514"
        assert len(verification.verifier_trace.message_history) == 3
        assert verification.verifier_trace.message_history[0]["role"] == "system"

    def test_verifier_trace_is_retrieved(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that verifier traces are properly retrieved with verifications."""
        execution = BenchmarkExecution(**test_execution_data)

        verifications = [
            VerificationResult(
                verification_id=f"v_retrieve_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=10.0,
                reason="Perfect execution",
                verifier_trace=AgentTrace(
                    agent_name="verifier",
                    trace_id=f"ver_trace_{unique_id}",
                    message_history=[{"role": "user", "content": "Test"}],
                    model="gpt-4",
                ),
            )
        ]

        result = ocean.executions.create(execution, verifications)
        created_id = cleanup_execution(result.id if result else None)

        # Query and verify
        fetched = ocean.executions.get(created_id)
        assert fetched.verifications[0].verifier_trace is not None
        assert fetched.verifications[0].verifier_trace.agent_name == "verifier"

    def test_multiple_verifier_traces(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that multiple verifications can have different verifier traces."""
        execution = BenchmarkExecution(**test_execution_data)

        verifications = [
            VerificationResult(
                verification_id=f"v_multi_1_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=9.0,
                reason="First verification",
                verifier_trace=AgentTrace(
                    agent_name="verifier_1",
                    trace_id=f"ver_1_{unique_id}",
                    message_history=[{"role": "user", "content": "Verify 1"}],
                    model="claude-sonnet-4",
                ),
            ),
            VerificationResult(
                verification_id=f"v_multi_2_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=8.5,
                reason="Second verification",
                verifier_trace=AgentTrace(
                    agent_name="verifier_2",
                    trace_id=f"ver_2_{unique_id}",
                    message_history=[{"role": "user", "content": "Verify 2"}],
                    model="gpt-4",
                ),
            ),
            VerificationResult(
                verification_id=f"v_multi_3_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="programmatic",
                score=10.0,
                reason="No verifier trace",
                # No verifier_trace - this is valid
            ),
        ]

        result = ocean.executions.create(execution, verifications)
        created_id = cleanup_execution(result.id if result else None)

        # Verify all verifications have correct verifier traces
        fetched = ocean.executions.get(created_id)
        assert len(fetched.verifications) == 3

        # Find each verification and check its verifier_trace
        verif_map = {v.verification_id: v for v in fetched.verifications}

        v1 = verif_map[f"v_multi_1_{unique_id}"]
        assert v1.verifier_trace is not None
        assert v1.verifier_trace.agent_name == "verifier_1"
        assert v1.verifier_trace.model == "claude-sonnet-4"

        v2 = verif_map[f"v_multi_2_{unique_id}"]
        assert v2.verifier_trace is not None
        assert v2.verifier_trace.agent_name == "verifier_2"
        assert v2.verifier_trace.model == "gpt-4"

        v3 = verif_map[f"v_multi_3_{unique_id}"]
        assert (
            v3.verifier_trace is None
        ), "Programmatic verification should have no verifier trace"

    def test_verification_timing_fields(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that timing fields (started_at, ended_at, duration_ms) are properly handled."""

        execution = BenchmarkExecution(**test_execution_data)

        # Create verification with timing fields as strings (ISO format)
        verifications = [
            VerificationResult(
                verification_id=f"v_timing_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=9.0,
                reason="Timed verification",
                started_at="2025-01-13T12:00:00Z",
                ended_at="2025-01-13T12:05:30Z",
                duration_ms=330000.0,
                verifier_trace=AgentTrace(
                    agent_name="verifier",
                    trace_id=f"timing_verifier_{unique_id}",
                    message_history=[{"role": "user", "content": "Test"}],
                    model="gpt-4",
                ),
            )
        ]

        result = ocean.executions.create(execution, verifications)
        created_id = cleanup_execution(result.id if result else None)

        # Retrieve and verify timing fields are preserved as strings
        fetched = ocean.executions.get(created_id)
        v = fetched.verifications[0]

        # Verify they're strings, not datetime objects
        assert isinstance(v.started_at, str), "started_at should be a string"
        assert isinstance(v.ended_at, str), "ended_at should be a string"
        assert v.duration_ms == 330000.0

        # Parse timestamps to compare (handle any timezone)
        from datetime import datetime
        started_dt = datetime.fromisoformat(v.started_at.replace('Z', '+00:00'))
        ended_dt = datetime.fromisoformat(v.ended_at.replace('Z', '+00:00'))
        expected_start = datetime.fromisoformat("2025-01-13T12:00:00+00:00")
        expected_end = datetime.fromisoformat("2025-01-13T12:05:30+00:00")

        # Compare as datetime objects (handles timezone conversion)
        assert started_dt == expected_start, f"Expected {expected_start}, got {started_dt}"
        assert ended_dt == expected_end, f"Expected {expected_end}, got {ended_dt}"

    def test_verifier_trace_with_all_fields(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that all verifier trace fields are preserved."""
        execution = BenchmarkExecution(**test_execution_data)

        verifier_trace = AgentTrace(
            agent_name="comprehensive_verifier",
            trace_id=f"comprehensive_{unique_id}",
            message_history=[
                {"role": "system", "content": "System prompt"},
                {"role": "user", "content": "User message"},
                {
                    "role": "assistant",
                    "content": "Assistant response",
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {"name": "verify"},
                        }
                    ],
                },
            ],
            tools=[
                {
                    "name": "verify",
                    "description": "Verify the result",
                    "parameters": {"type": "object"},
                }
            ],
            model="claude-sonnet-4-20250514",
            langgraph_trace={
                "runs": [{"id": "run_1", "status": "completed"}],
            },
        )

        verifications = [
            VerificationResult(
                verification_id=f"v_comprehensive_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=9.8,
                reason="Comprehensive verification",
                verifier_trace=verifier_trace,
            )
        ]

        result = ocean.executions.create(execution, verifications)
        created_id = cleanup_execution(result.id if result else None)

        # Verify all fields are preserved
        fetched = ocean.executions.get(created_id)
        v = fetched.verifications[0]

        assert v.verifier_trace is not None
        assert v.verifier_trace.agent_name == "comprehensive_verifier"
        assert v.verifier_trace.trace_id == f"comprehensive_{unique_id}"
        assert v.verifier_trace.model == "claude-sonnet-4-20250514"
        assert len(v.verifier_trace.message_history) == 3
        assert v.verifier_trace.message_history[2]["tool_calls"][0]["id"] == "call_1"
        assert v.verifier_trace.tools is not None
        tool_names = [tool["name"] for tool in v.verifier_trace.tools]
        assert "verify" in tool_names
        assert v.verifier_trace.langgraph_trace is not None
        assert v.verifier_trace.langgraph_trace["runs"][0]["status"] == "completed"
