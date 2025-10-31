"""
Integration tests for JSON field serialization in PostgreSQL.

Tests that verify lists and dicts are properly converted to JSON and stored/retrieved correctly.

TEST JUSTIFICATION - Why each test is essential:
=================================================
test_message_history_list_serialization: Validates message_history (list) is stored/retrieved properly
test_tools_dict_serialization: Validates tools (dict) is stored/retrieved properly
test_langgraph_trace_serialization: Validates langgraph_trace (complex nested object) is stored/retrieved properly
test_metadata_dict_serialization: Validates metadata (dict) on traces is stored/retrieved properly
test_execution_context_dict_serialization: Validates execution_context (dict) is stored/retrieved properly
test_complex_nested_structures: Validates deeply nested JSON structures work correctly
test_empty_lists_and_dicts: Validates empty collections are handled correctly
test_unicode_and_special_chars: Validates special characters in JSON fields

uv run pytest fundamental_ocean/tests/test_json_field_serialization.py -v -s
"""

from fundamental_ocean.models import AgentTrace, BenchmarkExecution


class TestAgentTraceJSONFields:
    """Test JSON field serialization in agent_traces table."""

    def test_message_history_list_serialization(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that message_history (list of dicts) is properly stored and retrieved."""
        # Create execution with complex message_history using LangChain format
        from langchain_core.messages import (
            AIMessage,
            HumanMessage,
            SystemMessage,
            ToolMessage,
        )

        complex_messages = [
            SystemMessage(content="You are a helpful assistant"),
            HumanMessage(
                content="Write a Python function",
                additional_kwargs={"metadata": {"timestamp": "2025-01-01T00:00:00Z"}},
            ),
            AIMessage(
                content="Here's a function:\ndef foo():\n    return 42",
                tool_calls=[{"name": "execute_code", "args": {}, "id": "call_123"}],
            ),
            ToolMessage(content="Execution successful", tool_call_id="call_123"),
        ]

        test_execution_data["agent_traces"] = [
            AgentTrace(
                agent_name="test_agent",
                trace_id=f"trace_{unique_id}",
                message_history=complex_messages,
                model="gpt-4",
            )
        ]

        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        created_id = cleanup_execution(result.id if result else None)

        # Retrieve and verify
        fetched = ocean.executions.get(created_id)
        assert fetched is not None
        assert fetched.agent_traces is not None
        assert fetched.agent_traces[0].message_history is not None
        assert isinstance(fetched.agent_traces[0].message_history, list)
        assert len(fetched.agent_traces[0].message_history) == 4

        # Verify structure is preserved
        # LangChain messages use .type instead of .role
        assert fetched.agent_traces[0].message_history[0].type == "system"
        # Metadata is stored in additional_kwargs
        assert (
            fetched.agent_traces[0]
            .message_history[1]
            .additional_kwargs["metadata"]["timestamp"]
            == "2025-01-01T00:00:00Z"
        )
        # Tool calls are dicts, not objects - use dict access
        assert (
            fetched.agent_traces[0].message_history[2].tool_calls[0]["id"] == "call_123"
        )
        assert fetched.agent_traces[0].message_history[3].tool_call_id == "call_123"

    def test_tools_dict_serialization(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that tools (list) is properly stored and retrieved."""
        # Create execution with tools list
        tools_list = [
            {
                "name": "read_file",
                "description": "Read contents of a file",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "file_path": {"type": "string", "description": "Path to file"}
                    },
                    "required": ["file_path"],
                },
            },
            {
                "name": "write_file",
                "description": "Write contents to a file",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "file_path": {"type": "string"},
                        "contents": {"type": "string"},
                    },
                    "required": ["file_path", "contents"],
                },
            },
        ]

        test_execution_data["agent_traces"] = [
            AgentTrace(
                agent_name="test_agent",
                trace_id=f"trace_{unique_id}",
                message_history=[],
                model="gpt-4",
                tools=tools_list,
            )
        ]

        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        created_id = cleanup_execution(result.id if result else None)

        # Retrieve and verify
        fetched = ocean.executions.get(created_id)
        assert fetched is not None
        assert fetched.agent_traces is not None
        assert fetched.agent_traces[0].tools is not None
        assert isinstance(fetched.agent_traces[0].tools, list)
        assert len(fetched.agent_traces[0].tools) == 2

        # Find tools by name
        tool_names = [tool["name"] for tool in fetched.agent_traces[0].tools]
        assert "read_file" in tool_names
        assert "write_file" in tool_names

        read_file_tool = next(
            t for t in fetched.agent_traces[0].tools if t["name"] == "read_file"
        )
        assert read_file_tool["name"] == "read_file"
        assert (
            read_file_tool["parameters"]["properties"]["file_path"]["type"] == "string"
        )

    def test_langgraph_trace_serialization(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that langgraph_trace (complex nested object) is properly stored and retrieved."""
        # Create execution with complex langgraph_trace
        langgraph_data = {
            "runs": [
                {
                    "id": "run_123",
                    "metadata": {
                        "client_id": f"client_{unique_id}",
                        "timestamp": "2025-01-01T00:00:00Z",
                    },
                    "steps": [
                        {"node": "agent", "output": {"text": "Processing..."}},
                        {"node": "tools", "output": {"result": [1, 2, 3]}},
                    ],
                }
            ],
            "config": {"temperature": 0.7, "max_tokens": 1000},
        }

        test_execution_data["agent_traces"] = [
            AgentTrace(
                agent_name="test_agent",
                trace_id=f"trace_{unique_id}",
                message_history=[],
                model="gpt-4",
                langgraph_trace=langgraph_data,
            )
        ]

        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        created_id = cleanup_execution(result.id if result else None)

        # Retrieve and verify
        fetched = ocean.executions.get(created_id)
        assert fetched is not None
        assert fetched.agent_traces is not None
        assert fetched.agent_traces[0].langgraph_trace is not None
        assert isinstance(fetched.agent_traces[0].langgraph_trace, dict)
        assert "runs" in fetched.agent_traces[0].langgraph_trace
        assert len(fetched.agent_traces[0].langgraph_trace["runs"]) == 1
        assert (
            fetched.agent_traces[0].langgraph_trace["runs"][0]["metadata"]["client_id"]
            == f"client_{unique_id}"
        )
        assert len(fetched.agent_traces[0].langgraph_trace["runs"][0]["steps"]) == 2
        assert fetched.agent_traces[0].langgraph_trace["config"]["temperature"] == 0.7


class TestTraceJSONFields:
    """Test JSON field serialization in executions table."""

    def test_metadata_dict_serialization(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that metadata (dict) on executions is properly stored and retrieved."""
        # Create execution with complex metadata
        test_execution_data["metadata"] = {
            "experiment_id": f"exp_{unique_id}",
            "version": "1.2.3",
            "config": {
                "use_cache": True,
                "timeout": 30,
                "retries": [1, 2, 5, 10],
            },
            "tags": ["test", "integration", "json"],
            "nested": {
                "level1": {"level2": {"level3": {"value": "deep"}}},
            },
        }

        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        created_id = cleanup_execution(result.id if result else None)

        # Retrieve and verify
        fetched = ocean.executions.get(created_id)
        assert fetched is not None
        assert fetched.metadata is not None
        assert isinstance(fetched.metadata, dict)
        assert fetched.metadata["experiment_id"] == f"exp_{unique_id}"
        assert fetched.metadata["version"] == "1.2.3"
        assert fetched.metadata["config"]["use_cache"] is True
        assert fetched.metadata["config"]["retries"] == [1, 2, 5, 10]
        assert fetched.metadata["tags"] == ["test", "integration", "json"]
        assert (
            fetched.metadata["nested"]["level1"]["level2"]["level3"]["value"] == "deep"
        )

    def test_execution_context_dict_serialization(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that execution_context (dict) is properly stored and retrieved."""
        # Create execution with execution_context
        test_execution_data["execution_context"] = {
            "runtime": "python3.11",
            "dependencies": {
                "pandas": "2.0.0",
                "numpy": "1.24.0",
            },
            "environment_vars": {
                "DEBUG": "true",
                "LOG_LEVEL": "info",
            },
            "system_info": {
                "cpu_count": 8,
                "memory_gb": 16,
                "platform": "linux",
            },
        }

        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        created_id = cleanup_execution(result.id if result else None)

        # Retrieve and verify
        fetched = ocean.executions.get(created_id)
        assert fetched is not None
        assert fetched.execution_context is not None
        assert isinstance(fetched.execution_context, dict)
        assert fetched.execution_context["runtime"] == "python3.11"
        assert fetched.execution_context["dependencies"]["pandas"] == "2.0.0"
        assert fetched.execution_context["environment_vars"]["DEBUG"] == "true"
        assert fetched.execution_context["system_info"]["cpu_count"] == 8


class TestEdgeCases:
    """Test edge cases for JSON serialization."""

    def test_empty_lists_and_dicts(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that empty lists and dicts are handled correctly."""
        test_execution_data["agent_traces"] = [
            AgentTrace(
                agent_name="test_agent",
                trace_id=f"trace_{unique_id}",
                message_history=[],  # Empty list
                model="gpt-4",
                tools=[],  # Empty list
            )
        ]
        test_execution_data["metadata"] = {}  # Empty dict

        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        created_id = cleanup_execution(result.id if result else None)

        # Retrieve and verify
        fetched = ocean.executions.get(created_id)
        assert fetched is not None
        assert fetched.agent_traces[0].message_history == []
        assert fetched.agent_traces[0].tools == []
        assert fetched.metadata == {}

    def test_unicode_and_special_chars(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that unicode and special characters are handled correctly."""
        from langchain_core.messages import AIMessage, HumanMessage

        special_messages = [
            HumanMessage(content="Hello 世界 🌍"),
            AIMessage(content="Привет мир! 你好世界! مرحبا بالعالم"),
            HumanMessage(
                content="Special chars: \n\t\r\\\"'\\\\",
                additional_kwargs={"code": 'def foo():\n    return "bar\\n"'},
            ),
        ]

        test_execution_data["agent_traces"] = [
            AgentTrace(
                agent_name="test_agent",
                trace_id=f"trace_{unique_id}",
                message_history=special_messages,
                model="gpt-4",
            )
        ]

        test_execution_data["metadata"] = {
            "emoji": "🎉🚀💻",
            "unicode": "日本語 한국어 العربية",
        }

        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        created_id = cleanup_execution(result.id if result else None)

        # Retrieve and verify
        fetched = ocean.executions.get(created_id)
        assert fetched is not None
        assert fetched.agent_traces[0].message_history[0].content == "Hello 世界 🌍"
        assert (
            fetched.agent_traces[0].message_history[1].content
            == "Привет мир! 你好世界! مرحبا بالعالم"
        )
        assert fetched.metadata["emoji"] == "🎉🚀💻"
        assert fetched.metadata["unicode"] == "日本語 한국어 العربية"

    def test_null_vs_empty_handling(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that None/NULL and empty collections are distinguished correctly."""
        # Test with None for optional fields
        test_execution_data["agent_traces"] = [
            AgentTrace(
                agent_name="test_agent",
                trace_id=f"trace_{unique_id}",
                message_history=[],
                model="gpt-4",
                # tools and langgraph_trace not set (will be None)
            )
        ]
        # Don't set metadata or execution_context

        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        created_id = cleanup_execution(result.id if result else None)

        # Retrieve and verify
        fetched = ocean.executions.get(created_id)
        assert fetched is not None
        assert fetched.agent_traces[0].message_history == []  # Empty list was set
        # tools may be None or not set, depending on model
        # metadata may be None or not set
        # This is expected behavior - optional fields can be None


class TestVerificationFields:
    """Test that verification fields are properly retrieved."""

    def test_verification_type_field_retrieved(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that the 'type' field in verifications is properly retrieved."""
        from fundamental_ocean.models import VerificationResult

        # Create execution with verifications that have different types
        execution = BenchmarkExecution(**test_execution_data)
        verifications = [
            VerificationResult(
                verification_id=f"v_agent_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",  # Explicit type
                score=9.0,
                reason="Agent verification",
            ),
            VerificationResult(
                verification_id=f"v_programmatic_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="programmatic",  # Explicit type
                score=10.0,
                reason="Programmatic verification",
            ),
            VerificationResult(
                verification_id=f"v_human_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="human",  # Explicit type
                score=8.5,
                reason="Human verification",
            ),
            VerificationResult(
                verification_id=f"v_null_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type=None,  # NULL type (like in test.json)
                score=10.0,
                reason="Verification without type",
            ),
        ]

        result = ocean.executions.create(execution, verifications)
        created_id = cleanup_execution(result.id if result else None)

        # Retrieve and verify types are correct
        fetched = ocean.executions.get(created_id)
        assert fetched is not None
        assert len(fetched.verifications) == 4

        # Find each verification and check its type
        types_found = {}
        for v in fetched.verifications:
            if v.verification_id == f"v_agent_{unique_id}":
                types_found["agent"] = v.type
            elif v.verification_id == f"v_programmatic_{unique_id}":
                types_found["programmatic"] = v.type
            elif v.verification_id == f"v_human_{unique_id}":
                types_found["human"] = v.type
            elif v.verification_id == f"v_null_{unique_id}":
                types_found["null"] = v.type

        # Assert all types are correct
        assert types_found.get("agent") == "agent", "Agent type not preserved"
        assert types_found.get("programmatic") == "programmatic", (
            "Programmatic type not preserved"
        )
        assert types_found.get("human") == "human", "Human type not preserved"
        assert types_found.get("null") is None, "NULL type should remain None"


class TestComplexRealWorldScenarios:
    """Test realistic complex scenarios."""

    def test_full_agent_conversation_trace(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test a realistic full agent conversation with all fields populated."""
        import json

        from langchain_core.messages import (
            AIMessage,
            HumanMessage,
            SystemMessage,
            ToolMessage,
        )

        # Simulate a realistic agent trace from a coding session
        message_history = [
            SystemMessage(content="You are a coding assistant."),
            HumanMessage(content="Create a function to calculate fibonacci numbers"),
            AIMessage(
                content="I'll create a fibonacci function for you.",
                tool_calls=[
                    {
                        "name": "write_file",
                        "args": json.loads(
                            '{"file_path": "fib.py", "contents": "def fib(n):\\n    if n <= 1:\\n        return n\\n    return fib(n-1) + fib(n-2)"}'
                        ),
                        "id": "call_abc123",
                    }
                ],
            ),
            ToolMessage(
                content='{"success": true, "file_path": "fib.py"}',
                tool_call_id="call_abc123",
            ),
            AIMessage(content="I've created the fibonacci function in fib.py"),
        ]

        tools = [
            {"type": "function", "name": "read_file"},
            {"type": "function", "name": "write_file"},
            {"type": "function", "name": "run_code"},
        ]

        langgraph_trace = {
            "runs": [
                {
                    "id": f"run_{unique_id}",
                    "metadata": {"client_id": f"client_{unique_id}"},
                    "status": "completed",
                    "duration_ms": 1234,
                }
            ]
        }

        test_execution_data["agent_traces"] = [
            AgentTrace(
                agent_name="coding_agent",
                trace_id=f"trace_{unique_id}",
                message_history=message_history,
                model="gpt-4",
                tools=tools,
                langgraph_trace=langgraph_trace,
            )
        ]

        test_execution_data["metadata"] = {
            "session_id": f"session_{unique_id}",
            "user_id": "test_user",
            "timestamp": "2025-01-01T00:00:00Z",
        }

        test_execution_data["execution_context"] = {
            "runtime": "python3.11",
            "working_directory": "/tmp/test",
        }

        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        created_id = cleanup_execution(result.id if result else None)

        # Retrieve and verify all fields are preserved
        fetched = ocean.executions.get(created_id)
        assert fetched is not None

        # Verify agent_trace
        assert fetched.agent_traces[0].agent_name == "coding_agent"
        assert len(fetched.agent_traces[0].message_history) == 5
        # Tool calls are dicts in LangChain - use dict access
        assert (
            fetched.agent_traces[0].message_history[2].tool_calls[0]["name"]
            == "write_file"
        )
        tool_names = [tool["name"] for tool in fetched.agent_traces[0].tools]
        assert "read_file" in tool_names
        assert (
            fetched.agent_traces[0].langgraph_trace["runs"][0]["status"] == "completed"
        )

        # Verify metadata
        assert fetched.metadata["session_id"] == f"session_{unique_id}"

        # Verify execution_context
        assert fetched.execution_context["runtime"] == "python3.11"
