"""Tests for LangChain message models and backward compatibility."""

import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from pydantic import ValidationError

from fundamental_ocean.models import AgentTrace


class TestLangChainMessageModels:
    """Test LangChain message model classes."""

    def test_system_message_creation(self):
        """Test creating a system message."""
        msg = SystemMessage(content="You are a helpful assistant")
        assert msg.type == "system"
        assert msg.content == "You are a helpful assistant"

    def test_human_message_creation(self):
        """Test creating a human message (maps to 'user' role)."""
        msg = HumanMessage(content="Create a pivot table")
        assert msg.type == "human"
        assert msg.content == "Create a pivot table"

    def test_ai_message_simple(self):
        """Test creating a simple AI message without tool calls."""
        msg = AIMessage(content="Here's how to create a pivot table...")
        assert msg.type == "ai"
        assert msg.content == "Here's how to create a pivot table..."
        assert msg.tool_calls == []

    def test_ai_message_with_tool_calls(self):
        """Test creating an AI message with tool calls."""
        msg = AIMessage(
            content="I'll execute the code for you.",
            tool_calls=[
                {
                    "name": "execute_code",
                    "args": {"code": 'print("hello")'},
                    "id": "call_abc123",
                }
            ],
        )
        assert msg.type == "ai"
        assert len(msg.tool_calls) == 1
        assert msg.tool_calls[0]["id"] == "call_abc123"
        assert msg.tool_calls[0]["name"] == "execute_code"

    def test_tool_message_creation(self):
        """Test creating a tool message."""
        msg = ToolMessage(
            content='{"success": true, "output": "hello"}',
            tool_call_id="call_abc123",
        )
        assert msg.type == "tool"
        assert msg.tool_call_id == "call_abc123"
        assert '"success": true' in msg.content


class TestAgentTrace:
    """Test AgentTrace with LangChain messages."""

    def test_agent_trace_with_langchain_messages(self):
        """Test creating AgentTrace with LangChain message objects."""
        trace = AgentTrace(
            agent_name="verifier",
            trace_id="trace_123",
            message_history=[
                SystemMessage(content="You are a verifier"),
                HumanMessage(content="Verify this result"),
                AIMessage(content="The result is correct"),
            ],
            model="claude-sonnet-4-20250514",
        )

        assert trace.agent_name == "verifier"
        assert len(trace.message_history) == 3
        assert isinstance(trace.message_history[0], SystemMessage)
        assert isinstance(trace.message_history[1], HumanMessage)
        assert isinstance(trace.message_history[2], AIMessage)

    def test_agent_trace_with_tool_calls(self):
        """Test AgentTrace with tool calls using LangChain format."""
        trace = AgentTrace(
            agent_name="shortcut",
            trace_id="trace_456",
            message_history=[
                AIMessage(
                    content="I'll write a file",
                    tool_calls=[
                        {
                            "name": "write_file",
                            "args": {"path": "test.py", "content": "print(1)"},
                            "id": "call_1",
                        }
                    ],
                ),
                ToolMessage(
                    content='{"success": true}',
                    tool_call_id="call_1",
                ),
            ],
            model="claude-sonnet-4-20250514",
        )

        assert len(trace.message_history) == 2
        ai_msg = trace.message_history[0]
        tool_msg = trace.message_history[1]

        assert isinstance(ai_msg, AIMessage)
        assert len(ai_msg.tool_calls) == 1
        assert ai_msg.tool_calls[0]["id"] == "call_1"
        assert ai_msg.tool_calls[0]["name"] == "write_file"

        assert isinstance(tool_msg, ToolMessage)
        assert tool_msg.tool_call_id == "call_1"

    def test_agent_trace_serialization(self):
        """Test that AgentTrace serializes to dict format correctly."""
        trace = AgentTrace(
            agent_name="verifier",
            trace_id="trace_789",
            message_history=[
                SystemMessage(content="You are a verifier"),
                HumanMessage(content="Verify this"),
                AIMessage(
                    content="Verified",
                    tool_calls=[
                        {
                            "name": "verify",
                            "args": {},
                            "id": "call_1",
                        }
                    ],
                ),
            ],
            model="claude-sonnet-4-20250514",
        )

        # Serialize to dict (as would happen for database storage)
        serialized = trace.model_dump()

        # message_history should be list of dicts
        assert isinstance(serialized["message_history"], list)
        assert all(isinstance(msg, dict) for msg in serialized["message_history"])

        # Check structure - uses LangChain's native 'type' field
        assert serialized["message_history"][0]["type"] == "system"
        assert serialized["message_history"][1]["type"] == "human"
        assert serialized["message_history"][2]["type"] == "ai"
        assert "tool_calls" in serialized["message_history"][2]

    def test_agent_trace_round_trip(self):
        """Test that AgentTrace can be serialized and deserialized."""
        original = AgentTrace(
            agent_name="longcut",
            trace_id="trace_round_trip",
            message_history=[
                SystemMessage(content="System prompt"),
                HumanMessage(content="User query"),
            ],
            model="claude-sonnet-4-20250514",
        )

        # Serialize to dict (simulating database storage)
        serialized = original.model_dump()

        # Deserialize back (simulating database retrieval)
        restored = AgentTrace(**serialized)

        # Should be equivalent
        assert restored.agent_name == original.agent_name
        assert restored.trace_id == original.trace_id
        assert len(restored.message_history) == len(original.message_history)
        assert (
            restored.message_history[0].content == original.message_history[0].content
        )
        assert (
            restored.message_history[1].content == original.message_history[1].content
        )


class TestMultimodalContent:
    """Test multimodal content in LangChain messages."""

    def test_multimodal_message_with_list_content(self):
        """Test creating a message with list content (multimodal)."""
        # LangChain supports list content for multimodal messages
        msg = HumanMessage(
            content=[
                {"type": "text", "text": "Analyze this image"},
                {
                    "type": "image_url",
                    "image_url": {"url": "data:image/png;base64,..."},
                },
            ]
        )
        assert isinstance(msg.content, list)
        assert len(msg.content) == 2

    def test_agent_trace_with_multimodal_messages(self):
        """Test AgentTrace with multimodal content using LangChain messages."""
        trace = AgentTrace(
            agent_name="test",
            message_history=[
                HumanMessage(
                    content=[
                        {"type": "text", "text": "Analyze this"},
                        {"type": "image_url", "image_url": {"url": "base64_data"}},
                    ]
                )
            ],
            model="test-model",
        )

        human_msg = trace.message_history[0]
        assert isinstance(human_msg, HumanMessage)
        assert isinstance(human_msg.content, list)
        assert len(human_msg.content) == 2


class TestExtraFields:
    """Test that extra fields are preserved in LangChain messages."""

    def test_message_with_extra_fields(self):
        """Test that LangChain messages accept additional fields."""
        msg = AIMessage(
            content="Response",
            additional_kwargs={"model_id": "claude-3"},
            response_metadata={"usage": {"tokens": 100}},
        )

        serialized = msg.model_dump()
        assert "additional_kwargs" in serialized
        assert "response_metadata" in serialized

    def test_extra_fields_preserved_in_trace(self):
        """Test that extra fields from dicts are mapped correctly."""
        # Note: When converting from dict, we only extract standard fields
        # LangChain messages have their own additional_kwargs for extras
        trace = AgentTrace(
            agent_name="test",
            message_history=[
                AIMessage(
                    content="Test",
                    additional_kwargs={"cache_control": {"type": "ephemeral"}},
                )
            ],
            model="test-model",
        )

        serialized = trace.model_dump()
        assert "additional_kwargs" in serialized["message_history"][0]


class TestMessageSerializationEdgeCases:
    """Test edge cases in message serialization."""

    def test_agent_trace_with_dict_messages(self):
        """Test that AgentTrace can handle pre-serialized dict messages."""
        # This tests the elif branch in serialize_message_history (line 98-99)
        trace = AgentTrace(
            agent_name="test",
            message_history=[
                SystemMessage(content="System"),
                {"type": "human", "content": "User message as dict"},
            ],
            model="test-model",
        )

        serialized = trace.model_dump()
        assert len(serialized["message_history"]) == 2
        assert serialized["message_history"][0]["type"] == "system"
        assert serialized["message_history"][1]["type"] == "human"
        assert serialized["message_history"][1]["content"] == "User message as dict"

    def test_agent_trace_mixed_message_types(self):
        """Test AgentTrace with a mix of BaseMessage objects, dicts, and edge cases."""
        trace = AgentTrace(
            agent_name="test",
            message_history=[
                SystemMessage(content="System prompt"),
                {"type": "human", "content": "Pre-serialized dict"},
                AIMessage(content="AI response"),
                {"type": "tool", "content": "Tool result", "tool_call_id": "call_1"},
            ],
            model="test-model",
        )

        serialized = trace.model_dump()
        assert len(serialized["message_history"]) == 4
        assert all(isinstance(msg, dict) for msg in serialized["message_history"])

        # Verify all messages were serialized correctly
        assert serialized["message_history"][0]["type"] == "system"
        assert serialized["message_history"][1]["type"] == "human"
        assert serialized["message_history"][2]["type"] == "ai"
        assert serialized["message_history"][3]["type"] == "tool"
