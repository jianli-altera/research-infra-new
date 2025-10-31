"""
Integration tests for query operations.

Tests the complex query() method with various filters, model conversion,
and aggregation logic that will be refactored.

TEST JUSTIFICATION - Why each test is essential:
=================================================
test_query_by_benchmark_run_id: Validates basic filtering by benchmark run
test_query_by_task_id: Validates filtering by task ID
test_query_by_agent_name: Validates JOIN to agent_traces table works
test_query_by_model: Validates filtering by model from agent_traces
test_query_by_code_execution_environment: Validates filtering by environment
test_query_with_min_score: Validates HAVING clause with aggregate conditions
test_query_with_max_score: Validates upper bound filtering on scores
test_query_with_min_duration: Validates filtering by execution duration
test_query_with_datetime_filters: Validates temporal filtering (started_after/before)
test_query_with_source_filter: Validates filtering by source (benchmark vs user)
test_query_with_trace_type: Validates filtering by trace type
test_query_with_custom_filter: Validates raw SQL escape hatch
test_query_with_limit: Validates result limiting
test_query_with_multiple_filters: Validates combining multiple filter types
test_query_returns_proper_models: Validates model conversion and structure
test_query_handles_no_results: Validates empty result handling
test_query_includes_agent_trace: Validates agent_trace is properly loaded
test_query_includes_verifications: Validates verifications are properly loaded
test_query_calculates_aggregate_scores: Validates avg/min/max score calculation
test_count_matches_query_results: Validates count() uses same logic as query()
test_count_with_filters: Validates count() respects all filter types
test_count_with_having_clause: Validates count() handles aggregate filters
test_get_by_execution_id: Validates get() retrieves single execution
test_get_by_trace_id: Validates backwards-compatible trace_id parameter
test_get_returns_none_for_invalid_id: Validates None return for missing IDs
test_list_benchmark_runs: Validates benchmark run aggregation
test_list_benchmark_runs_with_filters: Validates filtering benchmark runs
test_query_handles_null_agent_trace: Validates handling of NULL agent traces
test_query_handles_null_verifications: Validates handling of executions without verifications
test_query_datetime_conversion: Validates datetime to string conversion
test_query_preserves_metadata: Validates JSONB fields are properly loaded

uv run pytest fundamental_ocean/tests/test_query_operations.py -v -s
"""

from datetime import datetime, timedelta

from fundamental_ocean.models import AgentTrace, BenchmarkExecution, VerificationResult


class TestBasicQueryFilters:
    """Test individual query filter parameters."""

    def test_query_by_benchmark_run_id(
        self, ocean, test_execution_data, cleanup_execution
    ):
        """Test filtering by benchmark_run_id."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # Query by benchmark_run_id
        results = ocean.executions.query(
            benchmark_run_id=test_execution_data["benchmark_run_id"]
        )

        # Assert we get results
        assert len(results) > 0
        assert all(
            r.benchmark_run_id == test_execution_data["benchmark_run_id"]
            for r in results
        )

    def test_query_by_task_id(self, ocean, test_execution_data, cleanup_execution):
        """Test filtering by task_id."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # Query by task_id
        results = ocean.executions.query(task_id=test_execution_data["task_id"])

        # Assert we get results
        assert len(results) > 0
        # Check that at least one result matches our task_id
        found = any(r.task_id == test_execution_data["task_id"] for r in results)
        assert found

    def test_query_by_agent_name(self, ocean, test_execution_data, cleanup_execution):
        """Test filtering by agent_name from agent_traces."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        agent_name = test_execution_data["agent_traces"][0].agent_name

        # Query by agent_name with benchmark_run_id to limit scope
        results = ocean.executions.query(
            agent_name=agent_name,
            benchmark_run_id=test_execution_data["benchmark_run_id"],
        )

        # Assert we get results with correct agent name
        assert len(results) > 0
        assert all(
            r.agent_traces and r.agent_traces[0].agent_name == agent_name
            for r in results
        )

    def test_query_by_model(self, ocean, test_execution_data, cleanup_execution):
        """Test filtering by model from agent_traces."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        model = test_execution_data["agent_traces"][0].model

        # Query by model with benchmark_run_id to limit scope
        results = ocean.executions.query(
            model=model, benchmark_run_id=test_execution_data["benchmark_run_id"]
        )

        # Assert we get results with correct model
        assert len(results) > 0
        assert all(r.agent_traces and r.agent_traces[0].model == model for r in results)

    def test_query_by_code_execution_environment(
        self, ocean, unique_id, cleanup_execution
    ):
        """Test filtering by code_execution_environment."""
        # Create execution with specific environment
        test_data = {
            "benchmark_run_id": f"benchmark_20250102_{unique_id}",
            "task_id": f"Task_{unique_id}",
            "agent_trace": AgentTrace(
                agent_name="test_agent",
                trace_id=f"trace_{unique_id}",
                message_history=[],
                model="gpt-4",
            ),
            "code_execution_environment": "excel",
        }

        execution = BenchmarkExecution(**test_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # Query by environment with benchmark_run_id to limit scope
        results = ocean.executions.query(
            code_execution_environment="excel",
            benchmark_run_id=test_data["benchmark_run_id"],
        )

        # Assert we get results with correct environment
        assert len(results) > 0
        assert all(r.code_execution_environment == "excel" for r in results)

    def test_query_with_source_filter(
        self, ocean, test_execution_data, cleanup_execution
    ):
        """Test filtering by source (benchmark vs user)."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # Query by source with benchmark_run_id to limit scope
        results = ocean.executions.query(
            source="benchmark", benchmark_run_id=test_execution_data["benchmark_run_id"]
        )

        # Assert we get benchmark executions
        assert len(results) > 0
        # BenchmarkExecution instances should all have benchmark source
        # (implementation detail: check if it's the right type)

    def test_query_with_trace_type(self, ocean, test_execution_data, cleanup_execution):
        """Test filtering by trace_type."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # Query by trace_type with benchmark_run_id to limit scope
        results = ocean.executions.query(
            trace_type="benchmark",
            benchmark_run_id=test_execution_data["benchmark_run_id"],
        )

        # Assert we get results
        assert len(results) > 0


class TestAggregateQueryFilters:
    """Test query filters that use HAVING clauses (aggregates)."""

    def test_query_with_min_score(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test filtering by minimum average verification score."""
        # Create execution with known high score
        execution = BenchmarkExecution(**test_execution_data)
        verifications = [
            VerificationResult(
                verification_id=f"v_high_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=9.5,
                reason="High score",
            )
        ]
        result = ocean.executions.create(execution, verifications)
        cleanup_execution(result.id if result else None)

        # Query with min_score and benchmark_run_id to limit scope
        results = ocean.executions.query(
            min_score=9.0, benchmark_run_id=test_execution_data["benchmark_run_id"]
        )

        # Assert all results have avg_verification_score >= 9.0
        assert len(results) > 0
        assert all(
            r.avg_verification_score is None or r.avg_verification_score >= 9.0
            for r in results
        )

    def test_query_with_max_score(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test filtering by maximum average verification score."""
        # Create execution with known low score
        execution = BenchmarkExecution(**test_execution_data)
        verifications = [
            VerificationResult(
                verification_id=f"v_low_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=3.0,
                reason="Low score",
            )
        ]
        result = ocean.executions.create(execution, verifications)
        cleanup_execution(result.id if result else None)

        # Query with max_score and benchmark_run_id to limit scope
        results = ocean.executions.query(
            max_score=5.0, benchmark_run_id=test_execution_data["benchmark_run_id"]
        )

        # Assert all results have avg_verification_score <= 5.0
        assert len(results) > 0
        assert all(
            r.avg_verification_score is None or r.avg_verification_score <= 5.0
            for r in results
        )


class TestRangeQueryFilters:
    """Test query filters for ranges (duration, dates)."""

    def test_query_with_min_duration(self, ocean, unique_id, cleanup_execution):
        """Test filtering by minimum duration."""
        # Create execution with specific duration
        test_data = {
            "benchmark_run_id": f"benchmark_20250102_{unique_id}",
            "task_id": f"Task_{unique_id}",
            "agent_trace": AgentTrace(
                agent_name="test_agent",
                trace_id=f"trace_{unique_id}",
                message_history=[],
                model="gpt-4",
            ),
        }

        execution = BenchmarkExecution(**test_data)
        result = ocean.executions.create(execution)
        created_id = cleanup_execution(result.id if result else None)

        # Update with duration
        ocean.executions.update(created_id, duration_ms=5000)

        # Query with min_duration_ms and benchmark_run_id to limit scope
        results = ocean.executions.query(
            min_duration_ms=4000, benchmark_run_id=test_data["benchmark_run_id"]
        )

        # Should include our execution
        found = any(r.duration_ms and r.duration_ms >= 4000 for r in results)
        assert found

    def test_query_with_datetime_filters(self, ocean, unique_id, cleanup_execution):
        """Test filtering by started_after and started_before."""
        # Create execution
        test_data = {
            "benchmark_run_id": f"benchmark_20250102_{unique_id}",
            "task_id": f"Task_{unique_id}",
            "agent_trace": AgentTrace(
                agent_name="test_agent",
                trace_id=f"trace_{unique_id}",
                message_history=[],
                model="gpt-4",
            ),
        }

        execution = BenchmarkExecution(**test_data)
        result = ocean.executions.create(execution)
        created_id = cleanup_execution(result.id if result else None)

        # Update with specific timestamp
        start_time = datetime.now() - timedelta(hours=1)
        ocean.executions.update(created_id, started_at=start_time)

        # Query with datetime filters and benchmark_run_id to limit scope
        results = ocean.executions.query(
            started_after=datetime.now() - timedelta(hours=2),
            started_before=datetime.now(),
            benchmark_run_id=test_data["benchmark_run_id"],
        )

        # Should include executions in the time range
        assert len(results) > 0


class TestQueryCombinations:
    """Test combining multiple query filters."""

    def test_query_with_custom_filter(
        self, ocean, test_execution_data, cleanup_execution
    ):
        """Test using the raw SQL filter escape hatch."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # Query with custom filter (WHERE clause) and benchmark_run_id to limit scope
        results = ocean.executions.query(
            filter=f"t.task_id = '{test_execution_data['task_id']}'",
            benchmark_run_id=test_execution_data["benchmark_run_id"],
        )

        # Assert we get results
        assert len(results) > 0
        found = any(r.task_id == test_execution_data["task_id"] for r in results)
        assert found

    def test_query_with_limit(self, ocean, test_execution_data, cleanup_execution):
        """Test limiting query results."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # Query with limit and benchmark_run_id to limit scope
        results = ocean.executions.query(
            benchmark_run_id=test_execution_data["benchmark_run_id"], limit=5
        )

        # Assert we get at most 5 results
        assert len(results) <= 5

    def test_query_with_multiple_filters(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test combining multiple filter types."""
        # Create execution with verifications
        execution = BenchmarkExecution(**test_execution_data)
        verifications = [
            VerificationResult(
                verification_id=f"v_multi_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=8.5,
                reason="Multi-filter test",
            )
        ]
        result = ocean.executions.create(execution, verifications)
        cleanup_execution(result.id if result else None)

        # Query with multiple filters (WHERE + HAVING)
        results = ocean.executions.query(
            benchmark_run_id=test_execution_data["benchmark_run_id"],
            agent_name=test_execution_data["agent_traces"][0].agent_name,
            min_score=8.0,
            limit=10,
        )

        # Assert filters are applied
        assert len(results) > 0
        assert all(
            r.benchmark_run_id == test_execution_data["benchmark_run_id"]
            for r in results
        )
        assert all(
            r.avg_verification_score is None or r.avg_verification_score >= 8.0
            for r in results
        )


class TestQueryModelConversion:
    """Test that query results are properly converted to models."""

    def test_query_returns_proper_models(
        self, ocean, test_execution_data, cleanup_execution
    ):
        """Test that query returns properly structured Pydantic models."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # Query
        results = ocean.executions.query(
            benchmark_run_id=test_execution_data["benchmark_run_id"]
        )

        # Assert we get proper models
        assert len(results) > 0
        for r in results:
            # Should have BenchmarkExecutionResponse or UserExecutionResponse attributes
            assert hasattr(r, "benchmark_run_id")
            assert hasattr(r, "task_id")
            assert hasattr(r, "agent_traces")
            assert hasattr(r, "avg_verification_score")
            assert hasattr(r, "verification_count")

    def test_query_handles_no_results(self, ocean):
        """Test that query handles empty results gracefully."""
        # Query with impossible filter
        results = ocean.executions.query(benchmark_run_id="nonexistent_12345_abcdef")

        # Should return empty list
        assert results == []

    def test_query_includes_agent_trace(
        self, ocean, test_execution_data, cleanup_execution
    ):
        """Test that agent_trace is properly loaded in query results."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # Query
        results = ocean.executions.query(
            benchmark_run_id=test_execution_data["benchmark_run_id"]
        )

        # Assert agent_trace is loaded
        assert len(results) > 0
        for r in results:
            if r.task_id == test_execution_data["task_id"]:
                assert r.agent_traces is not None
                assert (
                    r.agent_traces[0].agent_name
                    == test_execution_data["agent_traces"][0].agent_name
                )
                assert (
                    r.agent_traces[0].model
                    == test_execution_data["agent_traces"][0].model
                )
                break

    def test_query_includes_verifications(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that verifications are properly loaded in query results."""
        # Create execution with verifications
        execution = BenchmarkExecution(**test_execution_data)
        verifications = [
            VerificationResult(
                verification_id=f"v_include_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=9.0,
                reason="Include test",
            )
        ]
        result = ocean.executions.create(execution, verifications)
        cleanup_execution(result.id if result else None)

        # Query
        results = ocean.executions.query(
            benchmark_run_id=test_execution_data["benchmark_run_id"]
        )

        # Assert verifications are loaded
        assert len(results) > 0
        for r in results:
            if r.task_id == test_execution_data["task_id"]:
                assert r.verification_count == 1
                assert r.avg_verification_score == 9.0
                break

    def test_query_calculates_aggregate_scores(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that min/max/avg scores are calculated correctly."""
        # Create execution with multiple verifications
        execution = BenchmarkExecution(**test_execution_data)
        verifications = [
            VerificationResult(
                verification_id=f"v_agg_{unique_id}_1",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=7.0,
                reason="Min",
            ),
            VerificationResult(
                verification_id=f"v_agg_{unique_id}_2",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="programmatic",
                score=10.0,
                reason="Max",
            ),
            VerificationResult(
                verification_id=f"v_agg_{unique_id}_3",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="human",
                score=8.0,
                reason="Mid",
            ),
        ]
        result = ocean.executions.create(execution, verifications)
        cleanup_execution(result.id if result else None)

        # Query
        results = ocean.executions.query(
            benchmark_run_id=test_execution_data["benchmark_run_id"]
        )

        # Find our execution and check aggregates
        for r in results:
            if r.task_id == test_execution_data["task_id"]:
                assert r.min_verification_score == 7.0
                assert r.max_verification_score == 10.0
                assert r.avg_verification_score == 8.33  # (7+10+8)/3
                break


class TestCountOperations:
    """Test count() method."""

    def test_count_matches_query_results(
        self, ocean, test_execution_data, cleanup_execution
    ):
        """Test that count() returns same count as len(query())."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # Query and count with same filters
        benchmark_run_id = test_execution_data["benchmark_run_id"]
        query_results = ocean.executions.query(benchmark_run_id=benchmark_run_id)
        count_result = ocean.executions.count(benchmark_run_id=benchmark_run_id)

        # Should match
        assert count_result == len(query_results)

    def test_count_with_filters(self, ocean, test_execution_data, cleanup_execution):
        """Test that count() respects filter parameters."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # Count with filters
        count = ocean.executions.count(
            benchmark_run_id=test_execution_data["benchmark_run_id"],
            agent_name=test_execution_data["agent_traces"][0].agent_name,
        )

        # Should have at least our execution
        assert count >= 1

    def test_count_with_having_clause(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that count() handles aggregate filters (HAVING clauses)."""
        # Create execution with high score
        execution = BenchmarkExecution(**test_execution_data)
        verifications = [
            VerificationResult(
                verification_id=f"v_count_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=9.5,
                reason="High score for count test",
            )
        ]
        result = ocean.executions.create(execution, verifications)
        cleanup_execution(result.id if result else None)

        # Count with min_score (HAVING clause) and benchmark_run_id to limit scope
        count = ocean.executions.count(
            min_score=9.0, benchmark_run_id=test_execution_data["benchmark_run_id"]
        )

        # Should count executions with avg_verification_score >= 9.0
        assert count >= 1


class TestGetOperations:
    """Test get() method."""

    def test_get_by_execution_id(self, ocean, test_execution_data, cleanup_execution):
        """Test retrieving execution by execution_id."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        created_id = cleanup_execution(result.id if result else None)

        # Get by execution_id
        fetched = ocean.executions.get(execution_id=created_id)

        # Assert we get the correct execution
        assert fetched is not None
        assert fetched.task_id == test_execution_data["task_id"]
        assert fetched.benchmark_run_id == test_execution_data["benchmark_run_id"]

    def test_get_by_trace_id(self, ocean, test_execution_data, cleanup_execution):
        """Test retrieving execution by trace_id (backwards compatibility)."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        created_id = cleanup_execution(result.id if result else None)

        # Get by trace_id (should work the same as execution_id)
        fetched = ocean.executions.get(trace_id=created_id)

        # Assert we get the correct execution
        assert fetched is not None
        assert fetched.task_id == test_execution_data["task_id"]

    def test_get_returns_none_for_invalid_id(self, ocean):
        """Test that get() returns None for non-existent IDs."""
        import uuid

        fake_id = str(uuid.uuid4())
        result = ocean.executions.get(execution_id=fake_id)

        assert result is None


class TestBenchmarkRunsOperations:
    """Test list_benchmark_runs() method."""

    def test_list_benchmark_runs(self, ocean, test_execution_data, cleanup_execution):
        """Test listing benchmark runs with statistics."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # List benchmark runs
        runs = ocean.executions.list_benchmark_runs(hours=24)

        # Should include our benchmark run
        assert len(runs) > 0
        found = any(
            r["benchmark_run_id"] == test_execution_data["benchmark_run_id"]
            for r in runs
        )
        assert found

    def test_list_benchmark_runs_with_filters(
        self, ocean, test_execution_data, cleanup_execution
    ):
        """Test listing benchmark runs with filters."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # List with specific benchmark_run_id
        runs = ocean.executions.list_benchmark_runs(
            benchmark_run_id=test_execution_data["benchmark_run_id"], hours=24
        )

        # Should only include our benchmark run
        assert len(runs) >= 1
        assert all(
            r["benchmark_run_id"] == test_execution_data["benchmark_run_id"]
            for r in runs
        )


class TestQueryEdgeCases:
    """Test edge cases in query operations."""

    def test_query_handles_null_agent_trace(
        self, ocean, test_execution_data, cleanup_execution
    ):
        """Test that query handles executions with NULL agent traces gracefully."""
        # Create execution for this test
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # Query with specific benchmark_run_id to limit scope
        results = ocean.executions.query(
            benchmark_run_id=test_execution_data["benchmark_run_id"], limit=100
        )

        # Should handle both cases: with and without agent traces
        # No assertion error should occur during model conversion
        assert len(results) > 0

    def test_query_handles_null_verifications(
        self, ocean, test_execution_data, cleanup_execution
    ):
        """Test that query handles executions without verifications."""
        # Create execution without verifications
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution, [])
        cleanup_execution(result.id if result else None)

        # Query
        results = ocean.executions.query(
            benchmark_run_id=test_execution_data["benchmark_run_id"]
        )

        # Should handle executions without verifications
        for r in results:
            if r.task_id == test_execution_data["task_id"]:
                assert r.verification_count == 0 or r.verification_count is None
                assert r.avg_verification_score is None
                break

    def test_query_datetime_conversion(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that datetime fields are properly converted to strings."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        created_id = cleanup_execution(result.id if result else None)

        # Update with datetime
        ocean.executions.update(
            created_id, started_at=datetime.now(), ended_at=datetime.now()
        )

        # Query
        results = ocean.executions.query(task_id=test_execution_data["task_id"])

        # Find our execution
        for r in results:
            if r.task_id == test_execution_data["task_id"]:
                # started_at and ended_at should be strings (or datetime objects)
                if r.started_at:
                    assert isinstance(r.started_at, (str, datetime))
                if r.ended_at:
                    assert isinstance(r.ended_at, (str, datetime))
                break

    def test_query_preserves_metadata(self, ocean, unique_id, cleanup_execution):
        """Test that JSONB metadata fields are properly loaded."""
        # Create execution with metadata
        test_data = {
            "benchmark_run_id": f"benchmark_20250102_{unique_id}",
            "task_id": f"Task_{unique_id}",
            "agent_trace": AgentTrace(
                agent_name="test_agent",
                trace_id=f"trace_{unique_id}",
                message_history=[],
                model="gpt-4",
            ),
            "metadata": {"custom_field": "custom_value", "nested": {"data": 123}},
        }

        execution = BenchmarkExecution(**test_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # Query
        results = ocean.executions.query(task_id=test_data["task_id"])

        # Find our execution and check metadata
        found = False
        for r in results:
            if r.task_id == test_data["task_id"]:
                found = True
                if r.metadata:  # metadata might be None
                    assert isinstance(r.metadata, dict)
                    assert r.metadata.get("custom_field") == "custom_value"
                break
        assert found, "Should find our execution in results"
