"""Tests for agent_tools module."""

import pytest
from pydantic import BaseModel

from fundamental_ocean.analyze.agent_tools import parse_ocean_objects
from fundamental_ocean.models import AgentTrace, VerificationResult, Task


class TestParseOceanObjects:
    """Test parse_ocean_objects function with various input types."""

    def test_parse_pydantic_v2_model(self):
        """Test parsing a Pydantic v2 model using model_dump()."""
        # Create a Pydantic model instance
        task = Task(
            task_id="task_123",
            description="Test task",
            tags=["test"],
        )

        # Parse it
        result = parse_ocean_objects(task)

        # Should return a dict
        assert isinstance(result, dict)
        assert result["task_id"] == "task_123"
        assert result["description"] == "Test task"
        assert result["tags"] == ["test"]

    def test_parse_agent_trace_model(self):
        """Test parsing AgentTrace with LangChain messages."""
        from langchain_core.messages import SystemMessage, HumanMessage

        trace = AgentTrace(
            agent_name="test",
            trace_id="trace_456",
            message_history=[
                SystemMessage(content="System"),
                HumanMessage(content="User"),
            ],
            model="test-model",
        )

        result = parse_ocean_objects(trace)

        # Should return a dict
        assert isinstance(result, dict)
        assert result["agent_name"] == "test"
        assert result["trace_id"] == "trace_456"
        assert "message_history" in result
        assert len(result["message_history"]) == 2

    def test_parse_dict(self):
        """Test that plain dicts are returned as-is."""
        input_dict = {"key": "value", "number": 42, "nested": {"inner": "data"}}

        result = parse_ocean_objects(input_dict)

        # Should return the same dict
        assert result is input_dict
        assert result == {"key": "value", "number": 42, "nested": {"inner": "data"}}

    def test_parse_list(self):
        """Test that plain lists are returned as-is."""
        input_list = [1, 2, 3, "four", {"five": 5}]

        result = parse_ocean_objects(input_list)

        # Should return the same list
        assert result is input_list
        assert result == [1, 2, 3, "four", {"five": 5}]

    def test_parse_string(self):
        """Test that strings are converted to string (fallback case)."""
        input_string = "plain string"

        result = parse_ocean_objects(input_string)

        # Should return string representation
        assert result == "plain string"

    def test_parse_integer(self):
        """Test that integers are converted to string (fallback case)."""
        result = parse_ocean_objects(42)

        # Should return string representation
        assert result == "42"

    def test_parse_none(self):
        """Test that None is converted to string (fallback case)."""
        result = parse_ocean_objects(None)

        # Should return string representation
        assert result == "None"

    def test_parse_custom_object(self):
        """Test that custom objects without model_dump fall back to str()."""

        class CustomObject:
            def __init__(self, value):
                self.value = value

            def __str__(self):
                return f"CustomObject({self.value})"

        obj = CustomObject("test")
        result = parse_ocean_objects(obj)

        # Should return string representation
        assert result == "CustomObject(test)"

    def test_parse_verification_result(self):
        """Test parsing VerificationResult model."""
        verification = VerificationResult(
            verification_id="ver_123",
            task_id="task_456",
            benchmark_run_id="run_789",
            score=0.95,
            reason="Test passed",
        )

        result = parse_ocean_objects(verification)

        # Should return a dict
        assert isinstance(result, dict)
        assert result["verification_id"] == "ver_123"
        assert result["task_id"] == "task_456"
        assert result["score"] == 0.95
        assert result["reason"] == "Test passed"

    def test_parse_nested_pydantic_model(self):
        """Test parsing a Pydantic model with nested models."""
        from langchain_core.messages import AIMessage

        trace = AgentTrace(
            agent_name="test",
            message_history=[AIMessage(content="Test")],
            model="test-model",
        )

        verification = VerificationResult(
            verification_id="ver_1",
            task_id="task_1",
            benchmark_run_id="run_1",
            verifier_trace=trace,
        )

        result = parse_ocean_objects(verification)

        # Should return a dict with nested dict
        assert isinstance(result, dict)
        assert "verifier_trace" in result
        assert isinstance(result["verifier_trace"], dict)
        assert result["verifier_trace"]["agent_name"] == "test"


class TestTruncateQueryResult:
    """Test truncate_query_result function with various complexity levels."""

    def test_truncate_short_output_unchanged(self):
        """Test that short output is not truncated."""
        from fundamental_ocean.analyze.agent_tools import truncate_query_result

        output = "This is a short output"
        result = truncate_query_result(output, complexity="metadata")
        assert result == output

    def test_truncate_metadata_complexity(self):
        """Test truncation with metadata complexity (2000 char limit)."""
        from fundamental_ocean.analyze.agent_tools import truncate_query_result

        # Create output longer than 2000 chars
        output = "\n".join([f"Line {i}: " + "x" * 100 for i in range(100)])
        result = truncate_query_result(output, complexity="metadata")

        assert len(result) < len(output)
        assert "[Truncated" in result

    def test_truncate_sample_complexity(self):
        """Test truncation with sample complexity (3000 char limit)."""
        from fundamental_ocean.analyze.agent_tools import truncate_query_result

        output = "\n".join([f"Line {i}: " + "x" * 100 for i in range(100)])
        result = truncate_query_result(output, complexity="sample")

        assert len(result) < len(output)
        assert "[Truncated" in result

    def test_truncate_analysis_complexity(self):
        """Test truncation with analysis complexity (5000 char limit)."""
        from fundamental_ocean.analyze.agent_tools import truncate_query_result

        output = "\n".join([f"Line {i}: " + "x" * 100 for i in range(150)])
        result = truncate_query_result(output, complexity="analysis")

        assert len(result) < len(output)
        assert "[Truncated" in result
        assert "additional analysis results" in result

    def test_truncate_unknown_complexity(self):
        """Test truncation with unknown complexity (3000 char default)."""
        from fundamental_ocean.analyze.agent_tools import truncate_query_result

        output = "\n".join([f"Line {i}: " + "x" * 100 for i in range(100)])
        result = truncate_query_result(output, complexity="unknown")

        assert len(result) < len(output)
        assert "[Truncated" in result

    def test_truncate_custom_max_chars(self):
        """Test truncation with custom max_chars parameter."""
        from fundamental_ocean.analyze.agent_tools import truncate_query_result

        output = "\n".join([f"Line {i}: " + "x" * 100 for i in range(100)])
        result = truncate_query_result(output, max_chars=500)

        assert len(result) < len(output)
        assert len(result) < 700  # Should be around 500 + summary
        assert "[Truncated" in result


class TestQueryExcel:
    """Test query_excel function with various inputs."""

    def test_query_excel_missing_file_path(self):
        """Test error handling when file path is missing."""
        from fundamental_ocean.analyze.agent_tools import query_excel

        result = query_excel("What are the column headers?")
        assert "Error" in result
        assert "Could not find file path" in result

    def test_query_excel_missing_query(self):
        """Test error handling when query is missing."""
        from fundamental_ocean.analyze.agent_tools import query_excel

        result = query_excel("/data/kraken-data/traces/test/file.xlsx")
        assert "Error" in result
        assert "No query found" in result

    def test_query_excel_valid_format(self):
        """Test parsing of valid input format."""
        from fundamental_ocean.analyze.agent_tools import query_excel
        import tempfile
        import os

        # Create a temporary file to avoid file not found error in parsing
        result = query_excel(
            "What are the headers /data/kraken-data/traces/test123/test.xlsx"
        )

        # Should extract query and file path correctly, though file won't exist
        assert "Error" in result
        # Either file doesn't exist or other error, but parsing should work
        assert "Could not find file path" not in result


class TestDownloadFileFromGCS:
    """Test download_file_from_gcs function."""

    def test_download_missing_env_var(self, monkeypatch):
        """Test error handling when GCS_SERVICE_ACCOUNT_JSON is not set."""
        from fundamental_ocean.analyze.agent_tools import download_file_from_gcs

        # Remove the environment variable
        monkeypatch.delenv("GCS_SERVICE_ACCOUNT_JSON", raising=False)

        result = download_file_from_gcs("/data/test/file.xlsx", "trace123")
        assert "Error" in result
        assert "GCS_SERVICE_ACCOUNT_JSON" in result


class TestGetTrace:
    """Test get_trace function."""

    def test_get_trace_strips_whitespace(self):
        """Test that trace_id whitespace is stripped."""
        from fundamental_ocean.analyze.agent_tools import get_trace

        # This will likely fail to find the trace, but should handle whitespace
        result = get_trace("  test_trace_123  ")

        # Should process the ID (may not find it, but shouldn't crash)
        assert isinstance(result, str)


class TestGetFile:
    """Test get_file function."""

    def test_get_file_invalid_file_type(self):
        """Test error handling for invalid file_type parameter."""
        from fundamental_ocean.analyze.agent_tools import get_file

        result = get_file("trace123", "invalid_type")
        assert "Error" in result or "Invalid file_type" in result

    def test_get_file_valid_types(self):
        """Test that valid file types are accepted."""
        from fundamental_ocean.analyze.agent_tools import get_file

        # These will fail to find traces, but should accept the file types
        for file_type in ["golden", "output", "diff"]:
            result = get_file("nonexistent_trace", file_type)
            # Should not complain about invalid file_type
            assert "Invalid file_type" not in result
