#!/usr/bin/env python3
"""
Detailed analysis of LangSmith trace structure for LLM fine-tuning.
"""

import json

import pandas as pd

# Load sample trace
df = pd.read_parquet("/tmp/sample_trace.parquet")

print("=" * 80)
print("DETAILED LLM TRACE ANALYSIS FOR FINE-TUNING")
print("=" * 80)

# Focus on LLM runs
llm_runs = df[df["run_type"] == "llm"].copy()
print(f"\nTotal LLM runs: {len(llm_runs)}")

# Parse JSON strings
print("\nParsing inputs and outputs...")
llm_runs["parsed_inputs"] = llm_runs["inputs"].apply(
    lambda x: json.loads(x) if isinstance(x, str) else x
)
llm_runs["parsed_outputs"] = llm_runs["outputs"].apply(
    lambda x: json.loads(x) if isinstance(x, str) else x
)

# Analyze first LLM call in detail
sample = llm_runs.iloc[0]

print("\n" + "=" * 80)
print("SAMPLE LLM CALL #1")
print("=" * 80)

print(f"\nRun ID: {sample['id']}")
print(f"Name: {sample['name']}")
print(
    f"Tokens - Prompt: {sample['prompt_tokens']}, Completion: {sample['completion_tokens']}, Total: {sample['total_tokens']}"
)
print(f"Cost: ${sample['total_cost']:.6f}")

inputs = sample["parsed_inputs"]
outputs = sample["parsed_outputs"]

print("\n--- INPUT STRUCTURE ---")
print(f"Input type: {type(inputs)}")
print(f"Input keys: {list(inputs.keys()) if isinstance(inputs, dict) else 'N/A'}")

if "messages" in inputs:
    messages = inputs["messages"]
    print(f"\nMessages type: {type(messages)}")
    print(f"Number of messages: {len(messages)}")

    if isinstance(messages, list) and len(messages) > 0:
        for i, msg in enumerate(messages[:3]):  # Show first 3 messages
            print(f"\n  Message {i}:")
            print(f"    Type: {type(msg)}")
            if isinstance(msg, list) and len(msg) > 0:
                msg = msg[0]  # Unwrap if it's a list
            if isinstance(msg, dict):
                print(f"    Keys: {list(msg.keys())}")
                if "kwargs" in msg:
                    kwargs = msg["kwargs"]
                    print(f"    Role: {kwargs.get('type', 'N/A')}")
                    if "content" in kwargs:
                        content = kwargs["content"]
                        if isinstance(content, list):
                            print(f"    Content type: list with {len(content)} items")
                            for j, item in enumerate(content[:2]):
                                if isinstance(item, dict):
                                    print(
                                        f"      Item {j}: {item.get('type', 'unknown')} - {str(item.get('text', ''))[:100]}"
                                    )
                        else:
                            print(f"    Content: {str(content)[:200]}")

print("\n--- OUTPUT STRUCTURE ---")
print(f"Output type: {type(outputs)}")
print(f"Output keys: {list(outputs.keys()) if isinstance(outputs, dict) else 'N/A'}")

if "generations" in outputs:
    generations = outputs["generations"]
    print(f"\nGenerations type: {type(generations)}")
    print(f"Number of generations: {len(generations)}")

    if isinstance(generations, list) and len(generations) > 0:
        gen_group = generations[0]
        if isinstance(gen_group, list) and len(gen_group) > 0:
            gen = gen_group[0]
            print(f"\nGeneration structure:")
            print(f"  Type: {type(gen)}")
            if isinstance(gen, dict):
                print(f"  Keys: {list(gen.keys())}")
                if "message" in gen:
                    msg = gen["message"]
                    print(f"\n  Message structure:")
                    print(f"    Type: {type(msg)}")
                    if isinstance(msg, dict):
                        print(f"    Keys: {list(msg.keys())}")
                        if "kwargs" in msg:
                            kwargs = msg["kwargs"]
                            print(f"    Content keys: {list(kwargs.keys())}")
                            if "content" in kwargs:
                                content = kwargs["content"]
                                print(f"    Content type: {type(content)}")
                                if isinstance(content, list):
                                    print(f"    Content items: {len(content)}")
                                    for i, item in enumerate(content[:3]):
                                        if isinstance(item, dict):
                                            print(
                                                f"      Item {i}: {item.get('type', 'unknown')}"
                                            )
                                            if item.get("type") == "text":
                                                print(
                                                    f"        Text: {item.get('text', '')[:100]}"
                                                )
                                            elif item.get("type") == "tool_use":
                                                print(
                                                    f"        Tool: {item.get('name', 'unknown')}"
                                                )
                                                print(
                                                    f"        Input keys: {list(item.get('input', {}).keys())}"
                                                )

# Extract trainable format
print("\n" + "=" * 80)
print("EXTRACTING TRAINABLE FORMAT")
print("=" * 80)


def extract_messages(parsed_inputs):
    """Extract messages in OpenAI/Anthropic format."""
    messages = []

    if not isinstance(parsed_inputs, dict):
        return messages

    if "messages" in parsed_inputs:
        raw_messages = parsed_inputs["messages"]
        if isinstance(raw_messages, list):
            for raw_msg in raw_messages:
                # Handle nested list
                if isinstance(raw_msg, list) and len(raw_msg) > 0:
                    raw_msg = raw_msg[0]

                if isinstance(raw_msg, dict):
                    # LangChain format with kwargs
                    if "kwargs" in raw_msg:
                        kwargs = raw_msg["kwargs"]
                        msg = {}

                        # Determine role
                        msg_type = raw_msg.get("id", [])
                        if isinstance(msg_type, list) and len(msg_type) > 0:
                            msg_class = msg_type[-1]
                            if "System" in msg_class:
                                msg["role"] = "system"
                            elif "Human" in msg_class or "User" in msg_class:
                                msg["role"] = "user"
                            elif "AI" in msg_class or "Assistant" in msg_class:
                                msg["role"] = "assistant"
                            else:
                                msg["role"] = "unknown"

                        # Extract content
                        if "content" in kwargs:
                            content = kwargs["content"]
                            if isinstance(content, list):
                                # Multi-part content (text + tool calls)
                                msg["content"] = []
                                for item in content:
                                    if isinstance(item, dict):
                                        if item.get("type") == "text":
                                            msg["content"].append(
                                                {
                                                    "type": "text",
                                                    "text": item.get("text", ""),
                                                }
                                            )
                                        elif item.get("type") == "tool_use":
                                            msg["content"].append(
                                                {
                                                    "type": "tool_use",
                                                    "name": item.get("name"),
                                                    "input": item.get("input", {}),
                                                }
                                            )
                            else:
                                msg["content"] = str(content)

                        messages.append(msg)

    return messages


def extract_response(parsed_outputs):
    """Extract assistant response."""
    if not isinstance(parsed_outputs, dict):
        return None

    if "generations" in parsed_outputs:
        generations = parsed_outputs["generations"]
        if isinstance(generations, list) and len(generations) > 0:
            gen_group = generations[0]
            if isinstance(gen_group, list) and len(gen_group) > 0:
                gen = gen_group[0]
                if isinstance(gen, dict):
                    if "message" in gen:
                        msg = gen["message"]
                        if isinstance(msg, dict) and "kwargs" in msg:
                            kwargs = msg["kwargs"]
                            if "content" in kwargs:
                                content = kwargs["content"]
                                response = {"role": "assistant", "content": []}

                                if isinstance(content, list):
                                    for item in content:
                                        if isinstance(item, dict):
                                            if item.get("type") == "text":
                                                response["content"].append(
                                                    {
                                                        "type": "text",
                                                        "text": item.get("text", ""),
                                                    }
                                                )
                                            elif item.get("type") == "tool_use":
                                                response["content"].append(
                                                    {
                                                        "type": "tool_use",
                                                        "name": item.get("name"),
                                                        "input": item.get("input", {}),
                                                    }
                                                )
                                else:
                                    response["content"] = str(content)

                                return response

    return None


# Test extraction
print("\nExtracting from sample LLM call...")
messages = extract_messages(sample["parsed_inputs"])
response = extract_response(sample["parsed_outputs"])

print(f"\nExtracted {len(messages)} input messages")
for i, msg in enumerate(messages):
    role = msg.get("role", "unknown")
    content = msg.get("content", "")
    if isinstance(content, list):
        print(f"  {i}. {role}: [{len(content)} parts]")
        for part in content[:2]:
            if isinstance(part, dict):
                print(f"     - {part.get('type', 'unknown')}")
    else:
        print(f"  {i}. {role}: {str(content)[:80]}")

if response:
    print(f"\nExtracted assistant response:")
    content = response.get("content", "")
    if isinstance(content, list):
        print(f"  [{len(content)} parts]")
        for part in content:
            if isinstance(part, dict):
                ptype = part.get("type", "unknown")
                if ptype == "text":
                    print(f"    - text: {part.get('text', '')[:100]}")
                elif ptype == "tool_use":
                    print(f"    - tool_use: {part.get('name', 'unknown')}")

print("\n" + "=" * 80)
print("DONE")
print("=" * 80)
