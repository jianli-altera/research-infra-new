#!/usr/bin/env python3
"""
Download and analyze benchmark task outputs across multiple runs.

Usage:
    # Download outputs from multiple runs:
    uv run -m data.scripts.analyze_benchmark_tasks \
        --run-id benchmark_20251211_abc123 \
        --goldens-dir /path/to/pv_v2_1 \
        --base-dir ./benchmark_outputs_20251211

    # Download and analyze:
    uv run -m data.scripts.analyze_benchmark_tasks \
        --run-id benchmark_20251211_abc123 \
        --goldens-dir /path/to/pv_v2_1 \
        --base-dir ./benchmark_outputs_20251211 \
        --analyze

    # Analyze specific task:
    ... --analyze --task-filter cre_waterfall

Environment Variables:
    BENCHMARK_API_KEY: API key for benchmark service (required for download)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
from datetime import datetime
from pathlib import Path

from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.config import BENCHMARK_API_URL, get_benchmark_api_key
from data.src.core.utils.logger import setup_logger

logger = setup_logger(__name__)

# Constants
VERIFIED_DIR = "verified"
SCORES_FILE = "scores.json"
COLORED_SUFFIX = "_colored.xlsx"


def get_task_dirs(base_dir: Path) -> list[Path]:
    """Get all task directories (excludes hidden and verified dirs)."""
    return [
        d
        for d in base_dir.iterdir()
        if d.is_dir() and not d.name.startswith(".") and d.name != VERIFIED_DIR
    ]


async def download_run_outputs(
    client: BenchmarkAPIClient,
    run_id: str,
    base_dir: Path,
) -> dict[str, list[str]]:
    """
    Download all outputs for a benchmark run, organized by task.

    Creates structure:
        base_dir/{task_id}/{run_id}.xlsx
        base_dir/{task_id}/verified/{run_id}_colored.xlsx
        base_dir/{task_id}/verified/scores.json
    """
    base_dir.mkdir(parents=True, exist_ok=True)
    logger.info(f"Fetching run details for: {run_id}")

    run_overview = await client._request(method="GET", endpoint=f"/v1/benchmark-runs/{run_id}")
    task_runs = run_overview.get("task_runs", {})
    if not task_runs:
        logger.warning(f"No tasks found in run {run_id}")
        return {}

    task_ids = list(task_runs.keys())
    logger.info(f"Found {len(task_ids)} tasks in run")

    # Get programmatic scores
    scores_by_task: dict[str, dict] = {}
    try:
        scores_data = await client.get_programmatic_scores(run_id)
        for score in scores_data.get("programmatic_scores", []):
            task_id = score.get("task_id")
            if task_id:
                scores_by_task.setdefault(task_id, {})[run_id] = {
                    "accuracy": score.get("accuracy"),
                    "annotated_output_file": score.get("annotated_output_file"),
                }
    except Exception as e:
        logger.warning(f"Failed to get programmatic scores: {e}")

    async def download_task(task_id: str) -> tuple[str, list[str]]:
        """Download a single task's outputs. Returns (task_id, files_downloaded)."""
        task_dir = base_dir / task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        verified_dir = task_dir / VERIFIED_DIR
        verified_dir.mkdir(exist_ok=True)
        files = []

        try:
            detail = await client.get_task_execution_detail(
                benchmark_run_id=run_id,
                task_id=task_id,
                include_trace=False,
                include_verifications=False,
            )
            executions = detail.get("executions", [])
            if not executions:
                logger.warning(f"No executions for task {task_id}")
                return task_id, files

            # Download agent output
            output_files = executions[0].get("output_files", [])
            if output_files:
                content = await client.download_file(output_files[0])
                filename = f"{run_id}.xlsx"
                (task_dir / filename).write_bytes(content)
                files.append(filename)
                logger.info(f"Downloaded: {task_id}/{filename}")

            # Download colored output if available
            score_info = scores_by_task.get(task_id, {}).get(run_id, {})
            if annotated_path := score_info.get("annotated_output_file"):
                try:
                    content = await client.download_file(annotated_path)
                    colored_filename = f"{run_id}{COLORED_SUFFIX}"
                    (verified_dir / colored_filename).write_bytes(content)
                    files.append(f"{VERIFIED_DIR}/{colored_filename}")
                    logger.info(f"Downloaded: {task_id}/{VERIFIED_DIR}/{colored_filename}")
                except Exception as e:
                    logger.warning(f"Failed to download colored output for {task_id}: {e}")

        except Exception as e:
            logger.error(f"Failed to download {task_id}: {e}")

        return task_id, files

    # Download all tasks concurrently (client handles rate limiting)
    results = await asyncio.gather(*[download_task(tid) for tid in task_ids])
    downloaded = {task_id: files for task_id, files in results if files}

    # Write scores files after all downloads complete (avoids race condition)
    for task_id, score_info in scores_by_task.items():
        if run_id not in score_info:
            continue
        scores_file = base_dir / task_id / VERIFIED_DIR / SCORES_FILE
        existing = json.loads(scores_file.read_text()) if scores_file.exists() else {}
        existing[run_id] = score_info[run_id].get("accuracy")
        scores_file.write_text(json.dumps(existing, indent=2))

    logger.info(f"Downloaded {len(downloaded)}/{len(task_ids)} tasks for {run_id}")
    return downloaded


async def download_multiple_runs(run_ids: list[str], base_dir: Path) -> Path:
    """Download outputs from multiple benchmark runs."""
    base_dir.mkdir(parents=True, exist_ok=True)
    async with BenchmarkAPIClient(
        base_url=BENCHMARK_API_URL,
        auth_token=get_benchmark_api_key(),
        max_concurrent=20,
        timeout=600,
    ) as client:
        for run_id in run_ids:
            await download_run_outputs(client, run_id, base_dir)
    return base_dir


ANALYSIS_PROMPT_TEMPLATE = """Analyze benchmark task "{task_id}" to classify failures.

## Standard
Use the "competent IB analyst" standard: if a reasonable investment banking analyst could figure out what to do from the prompt and spreadsheet context, it is NOT a task issue.

## Verdicts
- TASK_ISSUE: Only if a competent analyst could NOT reasonably complete the task (e.g., truly ambiguous requirements, wrong golden, unfilled placeholders with no value in spreadsheet)
- AGENT_ERROR: Task is clear enough for a competent analyst, but agent made mistakes
- MIXED: Both issues present

## Notes
- Verification checks OUTPUT VALUES and CELL PLACEMENT, not formulas. Multiple valid formula approaches that produce the same output values are fine - this is NOT a task issue.
- If a competent IB analyst can determine the correct approach from the spreadsheet context (existing formulas, cell labels, data patterns) and task prompt, it is NOT a task issue - even if the prompt alone seems ambiguous.
- External data pulls (web fetches, PDF extraction) are ACCEPTABLE - agent has these tools
- Vague prompts are OK if spreadsheet context makes requirements clear
- "Figure it out from context" is expected of a competent analyst

## Files
Golden: {golden_dir} (prompt.txt, init_*.xlsx, golden_*.xlsx)
Outputs: {task_dir} (*.xlsx, {verified_dir}/{scores_file})

## Instructions
1. Read prompt.txt and examine the spreadsheet to understand requirements
2. Ask: "Could a competent IB analyst figure this out?" If yes → not a task issue
3. Check scores.json for run performance and variance
4. Compare low-scoring outputs against golden
5. Classify root cause

## Output (JSON)
```json
{{
    "task_id": "{task_id}",
    "verdict": "TASK_ISSUE" | "AGENT_ERROR" | "MIXED",
    "confidence": "HIGH" | "MEDIUM" | "LOW",
    "summary": "One sentence",
    "evidence": "Key observations",
    "recommendation": "How to fix (if needed)"
}}
```
"""


def build_analysis_prompt(task_id: str, task_dir: Path, golden_dir: Path) -> str:
    """Build the analysis prompt for Claude to analyze a task."""
    return ANALYSIS_PROMPT_TEMPLATE.format(
        task_id=task_id,
        golden_dir=golden_dir,
        task_dir=task_dir,
        verified_dir=VERIFIED_DIR,
        scores_file=SCORES_FILE,
    )


def extract_json(text: str) -> dict | None:
    """Extract JSON from text, looking for ```json blocks first."""
    if match := re.search(r"```json\s*(.*?)\s*```", text, re.DOTALL):
        return json.loads(match.group(1))
    return None


async def analyze_task(
    task_id: str,
    task_dir: Path,
    golden_dir: Path,
    analysis_dir: Path,
) -> dict | None:
    """Analyze a single task using Claude Agent SDK."""
    from claude_agent_sdk import (
        AssistantMessage,
        ClaudeAgentOptions,
        ResultMessage,
        TextBlock,
        query,
    )

    logger.info(f"[{task_id}] Starting analysis...")
    prompt = build_analysis_prompt(task_id, task_dir, golden_dir)

    options = ClaudeAgentOptions(
        allowed_tools=["Read", "Glob", "Grep", "Bash"],
        permission_mode="acceptEdits",
        cwd=str(task_dir.parent),
        max_turns=50,
    )

    response_parts = []
    stats = None

    try:
        async for message in query(prompt=prompt, options=options):
            if isinstance(message, AssistantMessage):
                response_parts.extend(
                    block.text for block in message.content if isinstance(block, TextBlock)
                )
            elif isinstance(message, ResultMessage):
                stats = {
                    "cost_usd": message.total_cost_usd,
                    "duration_ms": message.duration_ms,
                    "turns": message.num_turns,
                }
    except Exception as e:
        logger.error(f"[{task_id}] Analysis failed: {e}")
        return {"task_id": task_id, "error": str(e), "timestamp": datetime.now().isoformat()}

    analysis_text = "\n".join(response_parts)

    try:
        result = extract_json(analysis_text)
        if not result:
            result = {
                "task_id": task_id,
                "raw_analysis": analysis_text,
                "parse_error": "No JSON block found",
            }
    except json.JSONDecodeError as e:
        result = {"task_id": task_id, "raw_analysis": analysis_text, "parse_error": str(e)}

    result["timestamp"] = datetime.now().isoformat()
    if stats:
        result["agent_stats"] = stats

    output_file = analysis_dir / f"{task_id}_analysis.json"
    output_file.write_text(json.dumps(result, indent=2))

    logger.info(f"[{task_id}] Analysis complete. Verdict: {result.get('verdict', 'UNKNOWN')}")
    return result


async def run_analysis(
    base_dir: Path,
    goldens_dir: Path,
    analysis_dir: Path,
    task_filter: str | None = None,
) -> None:
    """Run Claude agent analysis on downloaded outputs."""
    analysis_dir.mkdir(parents=True, exist_ok=True)

    task_dirs = get_task_dirs(base_dir)
    if task_filter:
        task_dirs = [d for d in task_dirs if task_filter in d.name]

    logger.info(f"Found {len(task_dirs)} task directories to analyze")

    results = []
    for task_dir in sorted(task_dirs):
        task_id = task_dir.name
        golden_dir = goldens_dir / task_id
        if not golden_dir.exists():
            logger.warning(f"[{task_id}] No golden directory found, skipping")
            continue

        if result := await analyze_task(task_id, task_dir, golden_dir, analysis_dir):
            results.append(result)

    # Generate summary
    verdicts = ["TASK_ISSUE", "AGENT_ERROR", "MIXED"]
    verdict_counts = {v: sum(1 for r in results if r.get("verdict") == v) for v in verdicts}
    verdict_counts["ERROR"] = sum(1 for r in results if "error" in r)
    verdict_counts["UNKNOWN"] = len(results) - sum(verdict_counts.values())

    summary = {
        "timestamp": datetime.now().isoformat(),
        "total_tasks": len(results),
        "verdicts": verdict_counts,
        "results": [
            {
                "task_id": r.get("task_id"),
                "verdict": r.get("verdict", "ERROR" if "error" in r else "UNKNOWN"),
                "summary": r.get("summary", r.get("error", "No summary")),
            }
            for r in results
        ],
    }

    (analysis_dir / "analysis_summary.json").write_text(json.dumps(summary, indent=2))

    # Print summary
    print(f"\n{'=' * 60}\nANALYSIS COMPLETE\n{'=' * 60}")
    print(f"Tasks analyzed: {len(results)}")
    print("\nVerdicts:")
    for verdict, count in verdict_counts.items():
        if count > 0:
            print(f"  {verdict}: {count}")
    print(f"\nResults saved to: {analysis_dir}\n{'=' * 60}")


async def main(
    goldens_dir: Path,
    base_dir: Path,
    run_ids: list[str] | None = None,
    task_filter: str | None = None,
    analyze: bool = False,
) -> None:
    """Download and optionally analyze benchmark tasks."""
    if run_ids:
        logger.info(f"Downloading outputs for {len(run_ids)} run(s)")
        await download_multiple_runs(run_ids, base_dir)
    elif not base_dir.exists():
        logger.error("Either --run-id or existing --base-dir must be provided")
        return

    if not goldens_dir.exists():
        logger.error(f"Goldens directory not found: {goldens_dir}")
        return

    task_dirs = get_task_dirs(base_dir)
    print(f"\n{'=' * 60}\nDOWNLOAD COMPLETE\n{'=' * 60}")
    print(f"Tasks: {len(task_dirs)}")
    print(f"Directory: {base_dir.absolute()}\n{'=' * 60}")

    if analyze:
        await run_analysis(base_dir, goldens_dir, base_dir / "analysis", task_filter)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Download and analyze benchmark task outputs")

    parser.add_argument(
        "--run-id",
        "-r",
        type=str,
        action="append",
        dest="run_ids",
        help="Benchmark run ID(s) to download (can specify multiple)",
    )
    parser.add_argument(
        "--goldens-dir",
        "-g",
        type=Path,
        required=True,
        help="Directory containing golden task folders",
    )
    parser.add_argument(
        "--base-dir",
        "-b",
        type=Path,
        default=Path("./benchmark_outputs"),
        help="Directory for outputs (default: ./benchmark_outputs)",
    )
    parser.add_argument(
        "--task-filter",
        "-t",
        type=str,
        help="Only process tasks matching this substring",
    )
    parser.add_argument(
        "--analyze",
        "-a",
        action="store_true",
        help="Run Claude agent analysis on tasks",
    )

    args = parser.parse_args()

    if not args.run_ids and not args.base_dir.exists():
        parser.error("Either --run-id or existing --base-dir must be provided")

    asyncio.run(
        main(
            goldens_dir=args.goldens_dir,
            base_dir=args.base_dir,
            run_ids=args.run_ids,
            task_filter=args.task_filter,
            analyze=args.analyze,
        )
    )
