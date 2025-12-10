#!/usr/bin/env python3
"""
Extract full conversations from LangSmith traces by linking LLM runs with their parent chains.

This fixes the issue where only system messages are extracted because the user messages
are stored in the parent chain run, not in the individual LLM run.
"""

import json
from typing import Dict, List, Optional

import pandas as pd


def parse_simple_message(msg: Dict) -> Optional[Dict]:
    """
    Parse simple message format from parent chain.

    Parent chain messages have format:
    {
        "type": "human" | "ai" | "system" | "tool",
        "content": "..." or [{"type": "text", "text": "..."}, ...],
        ...
    }
    """
    if not isinstance(msg, dict):
        return None

    msg_type = msg.get("type", "")
    result = {}

    # Map type to role
    if msg_type == "human":
        result["role"] = "user"
    elif msg_type == "ai":
        result["role"] = "assistant"
    elif msg_type == "system":
        result["role"] = "system"
    elif msg_type == "tool":
        result["role"] = "tool"
    else:
        return None

    # Extract content
    content = msg.get("content", "")
    if isinstance(content, str):
        result["content"] = content
    elif isinstance(content, list):
        # Multi-part content
        result["content"] = []
        for part in content:
            if isinstance(part, dict):
                part_type = part.get("type", "")
                if part_type == "text":
                    result["content"].append(
                        {"type": "text", "text": part.get("text", "")}
                    )
                elif part_type == "tool_use":
                    # Extract tool input
                    tool_input = part.get("input", {})
                    if not tool_input and "partial_json" in part:
                        try:
                            tool_input = json.loads(part["partial_json"])
                        except:
                            tool_input = {}

                    result["content"].append(
                        {
                            "type": "tool_use",
                            "id": part.get("id", ""),
                            "name": part.get("name", ""),
                            "input": tool_input,
                        }
                    )

    return result


def extract_conversation_from_chat_chain(
    chat_chain: pd.Series, all_runs_df: pd.DataFrame
) -> Optional[Dict]:
    """
    Extract full conversation from a chat chain run.

    Chat chains contain the complete conversation history in their inputs.
    The LLM child contains the assistant's response that follows.

    Args:
        chat_chain: The chat chain run (has full conversation in inputs)
        all_runs_df: DataFrame with all runs to find LLM child

    Returns:
        Dictionary with full conversation or None if invalid
    """
    try:
        # Parse chat chain inputs
        chat_inputs = chat_chain.get("parsed_inputs")
        if not isinstance(chat_inputs, dict):
            return None

        # Get full conversation from chat chain
        messages = chat_inputs.get("messages", [])
        if not isinstance(messages, list) or len(messages) == 0:
            return None

        # Parse all messages from chat chain
        conversation_messages = []
        for msg in messages:
            parsed = parse_simple_message(msg)
            if parsed:
                conversation_messages.append(parsed)

        if not conversation_messages:
            return None

        # Find LLM child for the response
        llm_children = all_runs_df[
            (all_runs_df["parent_run_id"] == chat_chain["id"])
            & (all_runs_df["run_type"] == "llm")
        ]

        if len(llm_children) == 0:
            # No LLM child - can't get response
            return None

        llm_child = llm_children.iloc[0]

        # Get the assistant's response from LLM outputs
        llm_outputs = llm_child.get("parsed_outputs")
        if not isinstance(llm_outputs, dict) or "generations" not in llm_outputs:
            return None

        generations = llm_outputs["generations"]
        if not isinstance(generations, list) or len(generations) == 0:
            return None

        gen = generations[0][0] if isinstance(generations[0], list) else generations[0]
        if not isinstance(gen, dict) or "message" not in gen:
            return None

        # Parse assistant response from LLM output
        response_msg = gen["message"]
        if not isinstance(response_msg, dict) or "kwargs" not in response_msg:
            return None

        kwargs = response_msg["kwargs"]
        response = {"role": "assistant"}

        content = kwargs.get("content", "")
        if isinstance(content, list):
            response["content"] = []
            for item in content:
                if isinstance(item, dict):
                    if item.get("type") == "text":
                        response["content"].append(
                            {"type": "text", "text": item.get("text", "")}
                        )
                    elif item.get("type") == "tool_use":
                        # Extract tool input - try 'input' first, then 'partial_json'
                        tool_input = item.get("input", {})
                        if not tool_input and "partial_json" in item:
                            try:
                                tool_input = json.loads(item["partial_json"])
                            except:
                                tool_input = {}

                        response["content"].append(
                            {
                                "type": "tool_use",
                                "id": item.get("id", ""),
                                "name": item.get("name", ""),
                                "input": tool_input,
                            }
                        )
        elif isinstance(content, str):
            response["content"] = content

        return {
            "messages": conversation_messages,
            "response": response,
            "metadata": {
                "run_id": llm_child["id"],
                "trace_id": chat_chain["trace_id"],
                "parent_run_id": chat_chain["id"],
                "prompt_tokens": int(llm_child["prompt_tokens"])
                if pd.notna(llm_child.get("prompt_tokens"))
                else None,
                "completion_tokens": int(llm_child["completion_tokens"])
                if pd.notna(llm_child.get("completion_tokens"))
                else None,
                "total_cost": float(llm_child["total_cost"])
                if pd.notna(llm_child.get("total_cost"))
                else None,
                "model_name": llm_child["name"],
                "timestamp": chat_chain["start_time"].isoformat()
                if pd.notna(chat_chain.get("start_time"))
                else None,
            },
        }

    except Exception as e:
        print(f"Error extracting conversation: {e}")
        import traceback

        traceback.print_exc()
        return None


def extract_conversation_with_parent(
    llm_run: pd.Series, all_runs_df: pd.DataFrame
) -> Optional[Dict]:
    """
    DEPRECATED: Extract full conversation by looking at parent chain run for user messages.

    This function is kept for backward compatibility but should not be used.
    Use extract_conversation_from_chat_chain() instead.

    Args:
        llm_run: The LLM run (has system message + assistant response)
        all_runs_df: DataFrame with all runs to find parent

    Returns:
        Dictionary with full conversation or None if invalid
    """
    try:
        # Get parent chain run
        parent_id = llm_run.get("parent_run_id")
        if pd.isna(parent_id):
            return None

        parent_runs = all_runs_df[all_runs_df["id"] == parent_id]
        if len(parent_runs) == 0:
            return None

        parent_run = parent_runs.iloc[0]

        # Parse parent inputs
        parent_inputs = parent_run.get("parsed_inputs")
        if not isinstance(parent_inputs, dict):
            return None

        # Get full conversation from parent
        parent_messages = parent_inputs.get("messages", [])
        if not isinstance(parent_messages, list) or len(parent_messages) == 0:
            return None

        # Parse messages from parent chain
        conversation_messages = []
        for msg in parent_messages:
            parsed = parse_simple_message(msg)
            if parsed:
                conversation_messages.append(parsed)

        if not conversation_messages:
            return None

        # Get the assistant's response from the LLM run
        llm_outputs = llm_run.get("parsed_outputs")
        if not isinstance(llm_outputs, dict) or "generations" not in llm_outputs:
            return None

        generations = llm_outputs["generations"]
        if not isinstance(generations, list) or len(generations) == 0:
            return None

        gen = generations[0][0] if isinstance(generations[0], list) else generations[0]
        if not isinstance(gen, dict) or "message" not in gen:
            return None

        # Parse assistant response
        response_msg = gen["message"]
        if not isinstance(response_msg, dict) or "kwargs" not in response_msg:
            return None

        kwargs = response_msg["kwargs"]
        response = {"role": "assistant"}

        content = kwargs.get("content", "")
        if isinstance(content, list):
            response["content"] = []
            for item in content:
                if isinstance(item, dict):
                    if item.get("type") == "text":
                        response["content"].append(
                            {"type": "text", "text": item.get("text", "")}
                        )
                    elif item.get("type") == "tool_use":
                        # Extract tool input - try 'input' first, then 'partial_json'
                        tool_input = item.get("input", {})
                        if not tool_input and "partial_json" in item:
                            try:
                                tool_input = json.loads(item["partial_json"])
                            except:
                                tool_input = {}

                        response["content"].append(
                            {
                                "type": "tool_use",
                                "id": item.get("id", ""),
                                "name": item.get("name", ""),
                                "input": tool_input,
                            }
                        )
        elif isinstance(content, str):
            response["content"] = content

        return {
            "messages": conversation_messages,
            "response": response,
            "metadata": {
                "run_id": llm_run["id"],
                "trace_id": llm_run["trace_id"],
                "parent_run_id": parent_id,
                "prompt_tokens": int(llm_run["prompt_tokens"])
                if pd.notna(llm_run.get("prompt_tokens"))
                else None,
                "completion_tokens": int(llm_run["completion_tokens"])
                if pd.notna(llm_run.get("completion_tokens"))
                else None,
                "total_cost": float(llm_run["total_cost"])
                if pd.notna(llm_run.get("total_cost"))
                else None,
                "model_name": llm_run["name"],
                "timestamp": llm_run["start_time"].isoformat()
                if pd.notna(llm_run.get("start_time"))
                else None,
            },
        }

    except Exception as e:
        print(f"Error extracting conversation: {e}")
        import traceback

        traceback.print_exc()
        return None


def main():
    """Test function."""
    import sys
    from pathlib import Path

    if len(sys.argv) < 2:
        print("Usage: ./extract_full_conversations.py <parquet_file>")
        sys.exit(1)

    # Load parquet file
    df = pd.read_parquet(sys.argv[1])
    print(f"Loaded {len(df)} runs")

    # Parse JSON fields
    df["parsed_inputs"] = df["inputs"].apply(
        lambda x: json.loads(x) if isinstance(x, str) else x
    )
    df["parsed_outputs"] = df["outputs"].apply(
        lambda x: json.loads(x) if isinstance(x, str) else x
    )

    # Get chat chains (NEW METHOD)
    chat_chains = df[(df["run_type"] == "chain") & (df["name"] == "chat")]
    print(f"Found {len(chat_chains)} chat chains")

    # Extract first conversation from chat chain
    for idx, chat_chain in chat_chains.head(1).iterrows():
        conv = extract_conversation_from_chat_chain(chat_chain, df)

        if conv:
            print("\n" + "=" * 80)
            print("EXTRACTED CONVERSATION (from chat chain):")
            print("=" * 80)
            print(f"\nMessages: {len(conv['messages'])}")

            for i, msg in enumerate(conv["messages"][:5]):
                print(f"\nMessage {i + 1} ({msg['role']}):")
                content = msg.get("content", "")
                if isinstance(content, str):
                    print(f"  {content[:200]}...")
                elif isinstance(content, list):
                    print(f"  [{len(content)} parts]")

            print(f"\nResponse ({conv['response']['role']}):")
            response_content = conv["response"].get("content", "")
            if isinstance(response_content, list):
                print(f"  [{len(response_content)} parts]")
                for part in response_content:
                    if part.get("type") == "tool_use":
                        print(
                            f"    - Tool: {part['name']}, input keys: {list(part.get('input', {}).keys())}"
                        )
            else:
                print(f"  {str(response_content)[:200]}...")
        else:
            print("Failed to extract conversation")


if __name__ == "__main__":
    main()
