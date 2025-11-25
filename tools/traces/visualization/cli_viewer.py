#!/usr/bin/env python3
"""
CLI JSONL Conversation/Fine-tuning Data Viewer

Browse JSONL files directly in the terminal with colored output.
Supports both conversation format (from extract_*_conversations.py)
and fine-tuning format (from convert_to_finetuning_data.py).

Usage:
    ./cli_viewer.py <jsonl_file> [--index N] [--all] [--stats]

Examples:
    # View first example
    ./cli_viewer.py data.jsonl

    # View specific example
    ./cli_viewer.py data.jsonl --index 5

    # View all examples
    ./cli_viewer.py data.jsonl --all

    # Show just statistics
    ./cli_viewer.py data.jsonl --stats
"""

import argparse
import json
import sys
from typing import Dict, Any, List


# ANSI color codes
class Colors:
    HEADER = "\033[95m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    BOLD = "\033[1m"
    UNDERLINE = "\033[4m"
    END = "\033[0m"
    GRAY = "\033[90m"
    PURPLE = "\033[35m"


def detect_format(example: Dict[str, Any]) -> str:
    """Detect if this is conversation format or fine-tuning format."""
    if "turns" in example and "metadata" in example:
        return "conversation"
    elif "messages" in example:
        return "finetuning"
    return "unknown"


def load_examples(filepath: str) -> List[Dict[str, Any]]:
    """Load all examples from JSONL file."""
    examples = []
    with open(filepath, "r") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                example = json.loads(line)
                examples.append(example)
            except json.JSONDecodeError as e:
                print(
                    f"{Colors.RED}Warning: Line {i} invalid JSON: {e}{Colors.END}",
                    file=sys.stderr,
                )
    return examples


def get_stats(examples: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Calculate dataset statistics."""
    if not examples:
        return {}

    format_type = detect_format(examples[0]) if examples else "unknown"

    stats = {
        "format": format_type,
        "total": len(examples),
        "with_system": 0,
        "with_tools": 0,
        "avg_messages": 0,
        "min_messages": float("inf"),
        "max_messages": 0,
        "tools_used": set(),
    }

    # Add conversation-specific stats
    if format_type == "conversation":
        stats["avg_turns"] = 0
        stats["total_llm_calls"] = 0
        stats["total_tokens"] = 0
        stats["total_cost"] = 0
        total_turns = 0

    total_messages = 0

    for ex in examples:
        if format_type == "conversation":
            # Conversation format: turns with type field
            messages = ex.get("turns", [])
            msg_count = len(messages)
            total_messages += msg_count
            stats["min_messages"] = min(stats["min_messages"], msg_count)
            stats["max_messages"] = max(stats["max_messages"], msg_count)

            # Conversation stats
            total_turns += ex.get("num_turns", 0)
            metadata = ex.get("metadata", {})
            stats["total_llm_calls"] += metadata.get("num_llm_calls", 0)
            stats["total_tokens"] += metadata.get("total_tokens", 0) or 0
            stats["total_cost"] += metadata.get("total_cost", 0) or 0

            # Check for system message
            if any(m.get("type") == "system" for m in messages):
                stats["with_system"] += 1

            # Check for tool usage
            if any(m.get("type") == "tool" for m in messages):
                stats["with_tools"] += 1

        else:
            # Fine-tuning format: messages with role field
            messages = ex.get("messages", [])
            msg_count = len(messages)
            total_messages += msg_count
            stats["min_messages"] = min(stats["min_messages"], msg_count)
            stats["max_messages"] = max(stats["max_messages"], msg_count)

            # Check for system prompt
            if any(m.get("role") == "system" for m in messages):
                stats["with_system"] += 1

            # Check for tool usage
            has_tools = False
            for msg in messages:
                if msg.get("role") == "assistant":
                    content = msg.get("content", "")
                    if isinstance(content, list):
                        for part in content:
                            if (
                                isinstance(part, dict)
                                and part.get("type") == "tool_use"
                            ):
                                has_tools = True
                                stats["tools_used"].add(part.get("name", "unknown"))

            if has_tools:
                stats["with_tools"] += 1

    stats["avg_messages"] = total_messages / len(examples) if examples else 0
    stats["tools_used"] = sorted(list(stats["tools_used"]))

    if format_type == "conversation":
        stats["avg_turns"] = total_turns / len(examples) if examples else 0

    if stats["min_messages"] == float("inf"):
        stats["min_messages"] = 0

    return stats


def print_stats(stats: Dict[str, Any]):
    """Print dataset statistics."""
    print(f"\n{Colors.BOLD}{Colors.HEADER}{'=' * 60}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.HEADER}DATASET STATISTICS{Colors.END}")
    print(f"{Colors.BOLD}{Colors.HEADER}{'=' * 60}{Colors.END}\n")

    format_type = stats.get("format", "unknown")
    print(
        f"{Colors.CYAN}Format:{Colors.END} {Colors.BOLD}{format_type.title()}{Colors.END}"
    )

    total = stats["total"]
    print(f"{Colors.CYAN}Total Examples:{Colors.END} {Colors.BOLD}{total}{Colors.END}")
    print(
        f"{Colors.CYAN}With System Prompts:{Colors.END} {stats['with_system']} ({100 * stats['with_system'] // total if total else 0}%)"
    )
    print(
        f"{Colors.CYAN}With Tool Calls:{Colors.END} {stats['with_tools']} ({100 * stats['with_tools'] // total if total else 0}%)"
    )
    print(
        f"{Colors.CYAN}Messages per Example:{Colors.END} {stats['avg_messages']:.1f} avg, {stats['min_messages']}-{stats['max_messages']} range"
    )

    if format_type == "conversation":
        print(f"\n{Colors.CYAN}Conversation Stats:{Colors.END}")
        print(f"  Avg Turns: {stats.get('avg_turns', 0):.1f}")
        print(f"  Total LLM Calls: {stats.get('total_llm_calls', 0):,}")
        print(f"  Total Tokens: {stats.get('total_tokens', 0):,}")
        if stats.get("total_cost", 0) > 0:
            print(f"  Total Cost: ${stats.get('total_cost', 0):.2f}")

    if stats["tools_used"]:
        print(f"\n{Colors.CYAN}Tools Used ({len(stats['tools_used'])}):{Colors.END}")
        for i, tool in enumerate(stats["tools_used"], 1):
            print(f"  {i}. {tool}")

    print()


def print_message(msg: Dict[str, Any], msg_num: int):
    """Print a single message with formatting."""
    # Support both conversation format (type) and fine-tuning format (role)
    role = msg.get("type") or msg.get("role", "unknown")
    content = msg.get("content", "")

    # Map conversation types to display format
    type_map = {
        "human": ("user", Colors.BLUE, "👤 USER"),
        "ai": ("assistant", Colors.GREEN, "🤖 ASSISTANT"),
        "tool": ("tool", Colors.CYAN, "🔧 TOOL"),
        "system": ("system", Colors.YELLOW, "⚙️  SYSTEM"),
    }

    # Role badge with color
    if role in type_map:
        _, role_color, badge = type_map[role]
    elif role == "user":
        role_color = Colors.BLUE
        badge = "👤 USER"
    elif role == "assistant":
        role_color = Colors.GREEN
        badge = "🤖 ASSISTANT"
    elif role == "system":
        role_color = Colors.YELLOW
        badge = "⚙️  SYSTEM"
    else:
        role_color = Colors.GRAY
        badge = f"? {role.upper()}"

    print(f"\n{role_color}{Colors.BOLD}[{msg_num}] {badge}{Colors.END}")
    print(f"{Colors.GRAY}{'─' * 60}{Colors.END}")

    # Print content
    if isinstance(content, str):
        print_text_content(content)
    elif isinstance(content, list):
        for i, part in enumerate(content):
            if isinstance(part, dict):
                part_type = part.get("type", "unknown")
                if part_type == "text":
                    print_text_content(part.get("text", ""))
                elif part_type == "tool_use":
                    print_tool_use(part)
                elif part_type == "tool_result":
                    print_tool_result(part)
                else:
                    print(f"{Colors.GRAY}[{part_type}]{Colors.END}")
            if i < len(content) - 1:
                print()


def print_text_content(text: str):
    """Print text content."""
    # Indent multi-line content
    lines = text.split("\n")
    for line in lines:
        print(f"  {line}")


def print_tool_use(part: Dict[str, Any]):
    """Print tool_use content part."""
    print(f"\n  {Colors.PURPLE}{Colors.BOLD}🔧 TOOL CALL{Colors.END}")
    print(f"  {Colors.GRAY}┌─────────────────{Colors.END}")

    name = part.get("name", "unknown")
    print(
        f"  {Colors.GRAY}│{Colors.END} {Colors.BOLD}Name:{Colors.END} {Colors.PURPLE}{name}{Colors.END}"
    )

    if "id" in part:
        print(
            f"  {Colors.GRAY}│{Colors.END} {Colors.BOLD}ID:{Colors.END} {Colors.GRAY}{part['id']}{Colors.END}"
        )

    # Try to get input from partial_json first (LangSmith format), then fall back to input
    input_data = part.get("input", {})
    if part.get("partial_json"):
        try:
            input_data = json.loads(part["partial_json"])
        except json.JSONDecodeError:
            # If parsing fails, use the string as-is
            input_data = part["partial_json"]

    if input_data:
        print(f"  {Colors.GRAY}│{Colors.END} {Colors.BOLD}Input:{Colors.END}")
        if isinstance(input_data, str):
            # String format
            for line in input_data.split("\n")[:20]:  # Limit lines
                print(f"  {Colors.GRAY}│{Colors.END}   {line}")
            if input_data.count("\n") > 20:
                print(
                    f"  {Colors.GRAY}│{Colors.END}   {Colors.GRAY}... (truncated){Colors.END}"
                )
        else:
            # JSON format
            input_json = json.dumps(input_data, indent=2)
            lines = input_json.split("\n")
            for line in lines[:20]:  # Limit lines
                print(f"  {Colors.GRAY}│{Colors.END}   {line}")
            if len(lines) > 20:
                print(
                    f"  {Colors.GRAY}│{Colors.END}   {Colors.GRAY}... (truncated){Colors.END}"
                )

    print(f"  {Colors.GRAY}└─────────────────{Colors.END}")


def print_tool_result(part: Dict[str, Any]):
    """Print tool_result content part."""
    print(f"\n  {Colors.CYAN}{Colors.BOLD}📋 TOOL RESULT{Colors.END}")
    print(f"  {Colors.GRAY}┌─────────────────{Colors.END}")

    if "tool_use_id" in part:
        print(
            f"  {Colors.GRAY}│{Colors.END} {Colors.BOLD}Tool ID:{Colors.END} {Colors.GRAY}{part['tool_use_id']}{Colors.END}"
        )

    result = part.get("content", "")
    if result:
        print(f"  {Colors.GRAY}│{Colors.END} {Colors.BOLD}Result:{Colors.END}")
        result_str = result if isinstance(result, str) else json.dumps(result, indent=2)
        for line in result_str.split("\n")[:20]:  # Limit to 20 lines
            print(f"  {Colors.GRAY}│{Colors.END}   {line}")
        if len(result_str.split("\n")) > 20:
            print(
                f"  {Colors.GRAY}│{Colors.END}   {Colors.GRAY}... (truncated){Colors.END}"
            )

    print(f"  {Colors.GRAY}└─────────────────{Colors.END}")


def print_example(example: Dict[str, Any], index: int, total: int):
    """Print a complete example."""
    format_type = detect_format(example)

    print(f"\n{Colors.BOLD}{Colors.HEADER}{'=' * 60}{Colors.END}")
    if format_type == "conversation":
        conv_id = example.get("conversation_id", index)
        print(
            f"{Colors.BOLD}{Colors.HEADER}CONVERSATION {conv_id} ({index + 1} / {total}){Colors.END}"
        )
    else:
        print(f"{Colors.BOLD}{Colors.HEADER}EXAMPLE {index + 1} / {total}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.HEADER}{'=' * 60}{Colors.END}")

    # Get messages based on format
    if format_type == "conversation":
        messages = example.get("turns", [])
        metadata = example.get("metadata", {})

        print(
            f"\n{Colors.GRAY}Messages: {len(messages)}, Turns: {example.get('num_turns', 0)}{Colors.END}"
        )
        if metadata:
            print(
                f"{Colors.GRAY}LLM Calls: {metadata.get('num_llm_calls', 0)}, ", end=""
            )
            if metadata.get("total_tokens"):
                print(f"Tokens: {metadata['total_tokens']:,}, ", end="")
            if metadata.get("total_cost"):
                print(f"Cost: ${metadata['total_cost']:.4f}", end="")
            print(f"{Colors.END}")
    else:
        messages = example.get("messages", [])
        print(f"\n{Colors.GRAY}Messages: {len(messages)}{Colors.END}")

    if not messages:
        print(f"{Colors.RED}No messages found{Colors.END}")
        return

    for i, msg in enumerate(messages, 1):
        print_message(msg, i)

    print(f"\n{Colors.GRAY}{'─' * 60}{Colors.END}")


def interactive_mode(examples: List[Dict[str, Any]]):
    """Interactive browsing mode."""
    index = 0
    total = len(examples)

    print(f"\n{Colors.BOLD}Interactive Mode{Colors.END}")
    print(
        f"{Colors.GRAY}Commands: [n]ext, [p]revious, [g]oto N, [s]tats, [j]son, [q]uit{Colors.END}"
    )

    while True:
        print_example(examples[index], index, total)

        print(f"\n{Colors.CYAN}> {Colors.END}", end="")
        try:
            cmd = input().strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting...")
            break

        if cmd in ("n", "next", ""):
            index = min(index + 1, total - 1)
        elif cmd in ("p", "prev", "previous"):
            index = max(index - 1, 0)
        elif cmd.startswith("g") or cmd.isdigit():
            try:
                num = int(cmd[1:].strip()) if cmd.startswith("g") else int(cmd)
                if 1 <= num <= total:
                    index = num - 1
                else:
                    print(f"{Colors.RED}Invalid index. Range: 1-{total}{Colors.END}")
            except ValueError:
                print(f"{Colors.RED}Invalid number{Colors.END}")
        elif cmd in ("s", "stats"):
            stats = get_stats(examples)
            print_stats(stats)
            input(f"\n{Colors.GRAY}Press Enter to continue...{Colors.END}")
        elif cmd in ("j", "json"):
            print(f"\n{Colors.GRAY}{'─' * 60}{Colors.END}")
            print(json.dumps(examples[index], indent=2))
            print(f"{Colors.GRAY}{'─' * 60}{Colors.END}")
            input(f"\n{Colors.GRAY}Press Enter to continue...{Colors.END}")
        elif cmd in ("q", "quit", "exit"):
            print("Exiting...")
            break
        elif cmd in ("h", "help", "?"):
            print(f"\n{Colors.BOLD}Commands:{Colors.END}")
            print(f"  n, next     - Next example")
            print(f"  p, previous - Previous example")
            print(f"  g N, N      - Go to example N")
            print(f"  s, stats    - Show statistics")
            print(f"  j, json     - Show raw JSON")
            print(f"  q, quit     - Exit")
            input(f"\n{Colors.GRAY}Press Enter to continue...{Colors.END}")


def main():
    parser = argparse.ArgumentParser(
        description="CLI JSONL Fine-tuning Data Viewer",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("jsonl_file", help="Path to JSONL file to view")
    parser.add_argument(
        "-i", "--index", type=int, help="Show specific example (0-based index)"
    )
    parser.add_argument("-a", "--all", action="store_true", help="Show all examples")
    parser.add_argument(
        "-s", "--stats", action="store_true", help="Show only statistics"
    )
    parser.add_argument(
        "-n", "--no-color", action="store_true", help="Disable colored output"
    )
    parser.add_argument(
        "--interactive", action="store_true", help="Interactive browsing mode"
    )

    args = parser.parse_args()

    # Disable colors if requested
    if args.no_color:
        for attr in dir(Colors):
            if not attr.startswith("_"):
                setattr(Colors, attr, "")

    # Load examples
    try:
        examples = load_examples(args.jsonl_file)
    except FileNotFoundError:
        print(
            f"{Colors.RED}Error: File not found: {args.jsonl_file}{Colors.END}",
            file=sys.stderr,
        )
        return 1
    except Exception as e:
        print(f"{Colors.RED}Error loading file: {e}{Colors.END}", file=sys.stderr)
        return 1

    if not examples:
        print(
            f"{Colors.RED}No valid examples found in file{Colors.END}", file=sys.stderr
        )
        return 1

    # Show stats
    stats = get_stats(examples)

    if args.stats:
        print_stats(stats)
        return 0

    # Show all examples
    if args.all:
        for i, example in enumerate(examples):
            print_example(example, i, len(examples))
            if i < len(examples) - 1:
                print("\n" * 2)
        return 0

    # Show specific example
    if args.index is not None:
        if 0 <= args.index < len(examples):
            print_example(examples[args.index], args.index, len(examples))
        else:
            print(
                f"{Colors.RED}Error: Index out of range (0-{len(examples) - 1}){Colors.END}",
                file=sys.stderr,
            )
            return 1
        return 0

    # Interactive mode (default)
    interactive_mode(examples)

    return 0


if __name__ == "__main__":
    exit(main())
