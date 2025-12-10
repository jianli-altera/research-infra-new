#!/usr/bin/env python3
"""
Validate fine-tuning data quality and format compliance.

This script checks:
- JSON format validity
- Message structure correctness
- Content completeness
- Format-specific requirements (Anthropic, OpenAI)
- Statistical analysis of the dataset

Usage:
    ./validate_finetuning_data.py <input_file> [--format anthropic|openai|generic]
"""

import argparse
import json
import sys
from collections import defaultdict
from typing import Any, Dict, List, Tuple


class FinetuningDataValidator:
    """Validates fine-tuning data format and quality."""

    def __init__(self, format_type: str = "anthropic"):
        self.format_type = format_type
        self.errors = []
        self.warnings = []
        self.stats = defaultdict(int)

    def validate_file(self, filepath: str) -> Tuple[bool, List[Dict]]:
        """Validate entire file and return (is_valid, examples)."""
        print(f"Validating {filepath} (format: {self.format_type})...")
        print("=" * 80)

        examples = []
        line_num = 0

        try:
            with open(filepath, "r") as f:
                for line_num, line in enumerate(f, 1):
                    line = line.strip()
                    if not line:
                        continue

                    try:
                        example = json.loads(line)
                        examples.append(example)
                    except json.JSONDecodeError as e:
                        self.errors.append(f"Line {line_num}: Invalid JSON - {e}")
                        continue

                    # Validate individual example
                    self._validate_example(example, line_num)

        except FileNotFoundError:
            self.errors.append(f"File not found: {filepath}")
            return False, []
        except Exception as e:
            self.errors.append(f"Error reading file: {e}")
            return False, []

        print(f"\nProcessed {len(examples)} examples from {line_num} lines")

        # Analyze statistics
        self._analyze_statistics(examples)

        # Print results
        self._print_results()

        return len(self.errors) == 0, examples

    def _validate_example(self, example: Dict, line_num: int) -> None:
        """Validate a single example."""
        self.stats["total_examples"] += 1

        # Check top-level structure
        if not isinstance(example, dict):
            self.errors.append(f"Line {line_num}: Example must be a dictionary")
            return

        if "messages" not in example:
            self.errors.append(f"Line {line_num}: Missing 'messages' field")
            return

        messages = example["messages"]
        if not isinstance(messages, list):
            self.errors.append(f"Line {line_num}: 'messages' must be a list")
            return

        if len(messages) == 0:
            self.errors.append(f"Line {line_num}: Empty messages list")
            return

        # Validate message sequence
        self._validate_message_sequence(messages, line_num)

        # Format-specific validation
        if self.format_type == "anthropic":
            self._validate_anthropic_format(example, line_num)
        elif self.format_type == "openai":
            self._validate_openai_format(example, line_num)

    def _validate_message_sequence(self, messages: List[Dict], line_num: int) -> None:
        """Validate message sequence structure."""
        roles = []
        has_system = False
        has_assistant = False

        for i, msg in enumerate(messages):
            if not isinstance(msg, dict):
                self.errors.append(
                    f"Line {line_num}, Message {i}: Must be a dictionary"
                )
                continue

            # Check required fields
            if "role" not in msg:
                self.errors.append(
                    f"Line {line_num}, Message {i}: Missing 'role' field"
                )
                continue

            if "content" not in msg:
                self.errors.append(
                    f"Line {line_num}, Message {i}: Missing 'content' field"
                )
                continue

            role = msg["role"]
            roles.append(role)

            if role == "system":
                has_system = True
                if i != 0:
                    self.warnings.append(
                        f"Line {line_num}: System message not at start (position {i})"
                    )

            elif role == "assistant":
                has_assistant = True
                self._validate_content(msg["content"], line_num, i)

            elif role == "user":
                self._validate_content(msg["content"], line_num, i)

            else:
                self.warnings.append(
                    f"Line {line_num}, Message {i}: Unknown role '{role}'"
                )

        # Check sequence patterns
        if has_system:
            self.stats["examples_with_system"] += 1

        if has_assistant:
            self.stats["examples_with_assistant"] += 1

        if not has_assistant:
            self.warnings.append(f"Line {line_num}: No assistant response found")

        # Check for alternating user/assistant pattern (after system)
        start_idx = 1 if roles[0] == "system" else 0
        conversation_roles = roles[start_idx:]

        for i in range(len(conversation_roles) - 1):
            if conversation_roles[i] == conversation_roles[i + 1]:
                self.warnings.append(
                    f"Line {line_num}: Non-alternating roles at position {start_idx + i}: "
                    f"{conversation_roles[i]} -> {conversation_roles[i + 1]}"
                )

    def _validate_content(self, content: Any, line_num: int, msg_idx: int) -> None:
        """Validate message content."""
        if isinstance(content, str):
            if not content.strip():
                self.warnings.append(
                    f"Line {line_num}, Message {msg_idx}: Empty string content"
                )
            else:
                self.stats["string_content"] += 1

        elif isinstance(content, list):
            if len(content) == 0:
                self.warnings.append(
                    f"Line {line_num}, Message {msg_idx}: Empty content list"
                )
                return

            self.stats["list_content"] += 1
            has_tool_use = False

            for part_idx, part in enumerate(content):
                if not isinstance(part, dict):
                    self.errors.append(
                        f"Line {line_num}, Message {msg_idx}, Part {part_idx}: "
                        f"Content part must be a dictionary"
                    )
                    continue

                if "type" not in part:
                    self.errors.append(
                        f"Line {line_num}, Message {msg_idx}, Part {part_idx}: "
                        f"Missing 'type' field"
                    )
                    continue

                part_type = part["type"]

                if part_type == "text":
                    if "text" not in part:
                        self.errors.append(
                            f"Line {line_num}, Message {msg_idx}, Part {part_idx}: "
                            f"Text part missing 'text' field"
                        )

                elif part_type == "tool_use":
                    has_tool_use = True
                    self._validate_tool_use(part, line_num, msg_idx, part_idx)

                elif part_type == "tool_result":
                    self._validate_tool_result(part, line_num, msg_idx, part_idx)

                else:
                    self.warnings.append(
                        f"Line {line_num}, Message {msg_idx}, Part {part_idx}: "
                        f"Unknown content type '{part_type}'"
                    )

            if has_tool_use:
                self.stats["examples_with_tools"] += 1

        else:
            self.errors.append(
                f"Line {line_num}, Message {msg_idx}: "
                f"Content must be string or list, got {type(content).__name__}"
            )

    def _validate_tool_use(
        self, part: Dict, line_num: int, msg_idx: int, part_idx: int
    ) -> None:
        """Validate tool_use content part."""
        required_fields = ["name", "input"]

        for field in required_fields:
            if field not in part:
                self.errors.append(
                    f"Line {line_num}, Message {msg_idx}, Part {part_idx}: "
                    f"tool_use missing '{field}' field"
                )

        if "id" not in part:
            self.warnings.append(
                f"Line {line_num}, Message {msg_idx}, Part {part_idx}: "
                f"tool_use missing 'id' field (recommended)"
            )

        if "input" in part and not isinstance(part["input"], dict):
            self.errors.append(
                f"Line {line_num}, Message {msg_idx}, Part {part_idx}: "
                f"tool_use 'input' must be a dictionary"
            )

    def _validate_tool_result(
        self, part: Dict, line_num: int, msg_idx: int, part_idx: int
    ) -> None:
        """Validate tool_result content part."""
        required_fields = ["tool_use_id", "content"]

        for field in required_fields:
            if field not in part:
                self.errors.append(
                    f"Line {line_num}, Message {msg_idx}, Part {part_idx}: "
                    f"tool_result missing '{field}' field"
                )

    def _validate_anthropic_format(self, example: Dict, line_num: int) -> None:
        """Validate Anthropic-specific format requirements."""
        messages = example["messages"]

        # Anthropic requires alternating user/assistant after system
        if messages and messages[0]["role"] == "system":
            conv_messages = messages[1:]
        else:
            conv_messages = messages

        if conv_messages:
            # First conversation message should be user
            if conv_messages[0]["role"] != "user":
                self.warnings.append(
                    f"Line {line_num}: Anthropic format expects first message to be 'user' "
                    f"(got '{conv_messages[0]['role']}')"
                )

            # Last message should be assistant
            if conv_messages[-1]["role"] != "assistant":
                self.warnings.append(
                    f"Line {line_num}: Anthropic format expects last message to be 'assistant' "
                    f"(got '{conv_messages[-1]['role']}')"
                )

    def _validate_openai_format(self, example: Dict, line_num: int) -> None:
        """Validate OpenAI-specific format requirements."""
        # OpenAI is more flexible, just check for function calls if tools are used
        messages = example["messages"]

        for i, msg in enumerate(messages):
            if msg["role"] == "assistant":
                content = msg.get("content")
                if isinstance(content, list):
                    # OpenAI might use function_call or tool_calls instead
                    self.warnings.append(
                        f"Line {line_num}, Message {i}: "
                        f"OpenAI format typically uses 'function_call' or 'tool_calls' "
                        f"for tool usage, not content list"
                    )

    def _analyze_statistics(self, examples: List[Dict]) -> None:
        """Analyze overall dataset statistics."""
        if not examples:
            return

        # Token estimation (rough)
        total_chars = 0
        for example in examples:
            for msg in example.get("messages", []):
                content = msg.get("content", "")
                if isinstance(content, str):
                    total_chars += len(content)
                elif isinstance(content, list):
                    for part in content:
                        if isinstance(part, dict) and "text" in part:
                            total_chars += len(part["text"])

        self.stats["estimated_tokens"] = total_chars // 4  # Rough estimate

        # Message length statistics
        message_counts = []
        for example in examples:
            message_counts.append(len(example.get("messages", [])))

        if message_counts:
            self.stats["avg_messages_per_example"] = sum(message_counts) / len(
                message_counts
            )
            self.stats["min_messages"] = min(message_counts)
            self.stats["max_messages"] = max(message_counts)

    def _print_results(self) -> None:
        """Print validation results."""
        print("\n" + "=" * 80)
        print("VALIDATION RESULTS")
        print("=" * 80)

        # Statistics
        print("\nDataset Statistics:")
        print(f"  Total examples: {self.stats['total_examples']}")
        print(
            f"  With system prompts: {self.stats['examples_with_system']} "
            f"({100 * self.stats['examples_with_system'] // max(1, self.stats['total_examples'])}%)"
        )
        print(
            f"  With assistant responses: {self.stats['examples_with_assistant']} "
            f"({100 * self.stats['examples_with_assistant'] // max(1, self.stats['total_examples'])}%)"
        )
        print(
            f"  With tool calls: {self.stats['examples_with_tools']} "
            f"({100 * self.stats['examples_with_tools'] // max(1, self.stats['total_examples'])}%)"
        )

        if "avg_messages_per_example" in self.stats:
            print(
                f"\n  Avg messages per example: {self.stats['avg_messages_per_example']:.1f}"
            )
            print(
                f"  Message count range: {self.stats['min_messages']} - {self.stats['max_messages']}"
            )

        if "estimated_tokens" in self.stats:
            print(f"\n  Estimated total tokens: ~{self.stats['estimated_tokens']:,}")

        # Errors
        print(f"\nErrors: {len(self.errors)}")
        if self.errors:
            print("\nCritical Issues (must fix):")
            for error in self.errors[:20]:  # Show first 20
                print(f"  ❌ {error}")
            if len(self.errors) > 20:
                print(f"  ... and {len(self.errors) - 20} more errors")

        # Warnings
        print(f"\nWarnings: {len(self.warnings)}")
        if self.warnings:
            print("\nRecommendations (should review):")
            for warning in self.warnings[:20]:  # Show first 20
                print(f"  ⚠️  {warning}")
            if len(self.warnings) > 20:
                print(f"  ... and {len(self.warnings) - 20} more warnings")

        # Overall result
        print("\n" + "=" * 80)
        if len(self.errors) == 0:
            print("✅ VALIDATION PASSED")
            if len(self.warnings) > 0:
                print(f"   (with {len(self.warnings)} warnings to review)")
        else:
            print("❌ VALIDATION FAILED")
            print(f"   Fix {len(self.errors)} errors before proceeding")
        print("=" * 80)


def main():
    parser = argparse.ArgumentParser(
        description="Validate fine-tuning data format and quality"
    )
    parser.add_argument("input_file", help="Input JSONL file to validate")
    parser.add_argument(
        "--format",
        choices=["anthropic", "openai", "generic"],
        default="anthropic",
        help="Target format to validate against (default: anthropic)",
    )

    args = parser.parse_args()

    validator = FinetuningDataValidator(format_type=args.format)
    is_valid, examples = validator.validate_file(args.input_file)

    sys.exit(0 if is_valid else 1)


if __name__ == "__main__":
    main()
