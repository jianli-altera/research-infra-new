import json
import logging
import os
from dataclasses import dataclass

from benchmarking.runners.playwright_runner import ShortcutRunner


@dataclass
class DiffConfig:
    url: str
    session_cookie: str
    vercel_bypass_header: str | None
    primary_file: str
    supplementary_file: str
    task_name: str
    output_dir: str | None = None
    timeout_ms: int = 1200000
    mode: str = "ask"
    model: str = "claude-sonnet-4-20250514"
    query: str | None = None


COMPARISON_QUERY = """Compare the initial (attached) and golden (final) Excel files and list ALL modifications, additions, and deletions across ALL sheets.

Structure your response in the following format:

1. First list any sheets that were added or deleted:
- Added sheets: [list names]
- Deleted sheets: [list names]

2. Then for each modified sheet, list ALL changes in this format:
[Sheet Name]:
- Modified ranges: [list all changed cell ranges and their modifications]
- Added ranges: [list all new cell ranges that didn't exist in initial file]
- Deleted ranges: [list all ranges that were in initial file but removed]
- Formula changes: [list any cells where formulas changed]
- Formatting changes: [list any cells with modified formatting]

Only refer to the files as the "initial" and "golden" file.
Be comprehensive and ensure you check every sheet and capture all differences. DO NOT JUST COMPARE DIMENSIONS, COMPARE THE ACTUAL CELLS AND RANGES FOR MODIFICATIONS.
Do not include any analysis statements (e.g. "The analysis shows that...") - just list the differences directly.
"""


async def run_diff_comparison(config: DiffConfig) -> tuple[str, str]:
    """Run AI diff comparison between two Excel files."""
    import tempfile

    runner = ShortcutRunner(
        test_url=config.url,
        session_cookie=config.session_cookie,
        vercel_bypass_header=config.vercel_bypass_header,
        capture_network=False,
        record_video=False,
        downloads_path="downloads",
        query_params={
            "mode": config.mode,
            "model": config.model,
        },
        console_flush_time_s=60,
    )

    query = config.query if config.query else COMPARISON_QUERY
    output_dir = config.output_dir if config.output_dir else tempfile.mkdtemp()

    result = await runner.run(
        user_query=query,
        input_file=config.primary_file,
        supplementary_file_paths=[config.supplementary_file],
        output_dir=output_dir,
        task_name=config.task_name,
        timeout_ms=config.timeout_ms,
    )

    if not result.success:
        logging.info("Diff comparison failed, retrying once...")
        result = await runner.run(
            user_query=query,
            input_file=config.primary_file,
            supplementary_file_paths=[config.supplementary_file],
            output_dir=output_dir,
            task_name=config.task_name,
            timeout_ms=config.timeout_ms,
        )

    return extract_assistant_response(result.conversation_parts), result.share_link


def extract_assistant_response(conversation_parts: list[dict]) -> str:
    """Extract diff text from conversation parts."""
    if not conversation_parts:
        raise Exception("no conversation parts found")

    assistant_messages = [
        msg for msg in conversation_parts if msg.get("role") == "assistant"
    ]
    if not assistant_messages:
        raise Exception("no assistant messages found", assistant_messages)

    last_assistant_msg = assistant_messages[-1]
    diff = last_assistant_msg.get("content", "")
    if isinstance(diff, list):
        diff = [x for x in diff if x.get("type") == "text"][-1].get("text", "")
    if not isinstance(diff, str):
        diff = str(diff)

    return diff


def save_conversation(conversation_parts: list[dict], output_path: str) -> None:
    """Save conversation parts to file."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(conversation_parts, f, indent=2)
