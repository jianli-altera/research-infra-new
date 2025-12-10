#!/usr/bin/env python3
"""
Debug script to check what's in tool_use inputs, specifically for execute_code.
"""

import json
import sys

if len(sys.argv) < 2:
    print("Usage: ./debug_tool_input.py <jsonl_file>")
    sys.exit(1)

filepath = sys.argv[1]

print(f"Analyzing: {filepath}")
print("=" * 80)

execute_code_count = 0
has_code_param = 0
missing_code_param = 0

with open(filepath) as f:
    for i, line in enumerate(f):
        ex = json.loads(line)

        for msg in ex.get("messages", []):
            if msg.get("role") == "assistant":
                content = msg.get("content", "")

                if isinstance(content, list):
                    for part in content:
                        if isinstance(part, dict) and part.get("type") == "tool_use":
                            tool_name = part.get("name", "")

                            if (
                                "execute" in tool_name.lower()
                                or "bash" in tool_name.lower()
                            ):
                                execute_code_count += 1
                                tool_input = part.get("input", {})

                                # Check for code/command parameter
                                has_code = False
                                code_value = None

                                if "code" in tool_input:
                                    has_code = True
                                    code_value = tool_input["code"]
                                elif "command" in tool_input:
                                    has_code = True
                                    code_value = tool_input["command"]
                                elif "script" in tool_input:
                                    has_code = True
                                    code_value = tool_input["script"]

                                if has_code:
                                    has_code_param += 1
                                else:
                                    missing_code_param += 1

                                # Show first 5 examples
                                if execute_code_count <= 5:
                                    print(f"\nExample {i}, Tool: {tool_name}")
                                    print(f"Input keys: {list(tool_input.keys())}")

                                    if has_code:
                                        code_preview = str(code_value)[:200]
                                        print(f"Code found: {code_preview}...")
                                    else:
                                        print(f"❌ NO CODE FOUND!")
                                        print(f"Full input: {tool_input}")

                                    print("-" * 80)

print(f"\n{'=' * 80}")
print(f"SUMMARY")
print(f"{'=' * 80}")
print(f"Total execute/bash tool calls: {execute_code_count}")
print(
    f"With code parameter: {has_code_param} ({100 * has_code_param // max(1, execute_code_count)}%)"
)
print(
    f"Missing code parameter: {missing_code_param} ({100 * missing_code_param // max(1, execute_code_count)}%)"
)

if missing_code_param > 0:
    print(f"\n⚠️  WARNING: {missing_code_param} tool calls are missing code!")
    print(
        "This suggests the conversion process may not be extracting tool inputs correctly."
    )
