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
