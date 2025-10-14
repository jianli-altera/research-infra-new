import logging
import os
import uuid

from benchmarking.service.agents.diff_agent import DiffConfig, run_diff_comparison
from benchmarking.type.event import TaskDefinition


async def run_programmatic_diff_summary(
    output_file: str,
    golden_file: str,
    task_definition: TaskDefinition,
    url: str,
    cookie: str,
    vercel_bypass_header: str | None,
) -> tuple[str, str]:
    """Summarize differences between output and golden file."""
    task_uuid = str(uuid.uuid4())
    diff_dir = f"/tmp/programmatic_diff/{task_uuid}"
    os.makedirs(diff_dir, exist_ok=True)

    logging.info(
        f"Running programmatic diff summary for task '{task_definition.task_id}'"
    )

    config = DiffConfig(
        url=url,
        session_cookie=cookie,
        vercel_bypass_header=vercel_bypass_header,
        primary_file=output_file,
        supplementary_file=golden_file,
        output_dir=f"/tmp/programmatic_diff_output_{task_definition.task_id}",
        task_name="programmatic_diff_summary",
        mode="ask",
        model="claude-sonnet-4-20250514",
        query=f"""summarize the differences between the output (open) and golden (attached) file. All cells with expected changes have a green border and correct cells have a green background.
the original user request was to: {task_definition.task_description}
        """,
    )

    diff_summary, share_link = await run_diff_comparison(config)

    logging.info(
        f"Generated programmatic diff summary for task '{task_definition.task_id}': {len(diff_summary)} characters"
    )

    return diff_summary, share_link
