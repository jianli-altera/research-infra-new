#!/usr/bin/env python3
"""
Extract complete task data for agent improvement analysis.

Outputs comprehensive JSON with:
- Task prompt and scores
- Session/share links
- Agent reasoning steps (full conversation)
- Cell-by-cell diffs (computed from golden vs agent output)
- Paths to colored xlsx files
"""

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from data.src.core.verification.verifier_utils.dataframe_utils import (
    align_multiple_dataframes,
    cells_differ,
    load_workbook_as_dataframes,
)


def extract_agent_reasoning(conversation_parts: list) -> list[dict]:
    """Extract agent's reasoning steps from conversation."""
    steps = []
    for part in conversation_parts:
        part_type = part.get("type")

        if part_type == "ai":
            # AI message - extract tool calls and text
            content = part.get("content", [])
            tool_calls = part.get("tool_calls", [])

            for tc in tool_calls:
                steps.append(
                    {
                        "type": "tool_call",
                        "tool": tc.get("name"),
                        "description": tc.get("args", {}).get("description", ""),
                        "code": tc.get("args", {}).get("code", "")[:500]
                        if tc.get("args", {}).get("code")
                        else None,
                    }
                )

            # Text content
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    text = block.get("text", "")
                    if text and len(text) > 10:
                        steps.append({"type": "text", "content": text[:1000]})

        elif part_type == "tool":
            # Tool result
            name = part.get("name")
            status = part.get("status")
            additional = part.get("additional_kwargs", {})

            # Get key info from tool result
            logs = additional.get("logs", [])
            detail = additional.get("detail")
            change_count = additional.get("change_count", 0)

            steps.append(
                {
                    "type": "tool_result",
                    "tool": name,
                    "status": status,
                    "change_count": change_count,
                    "logs": logs[:3] if logs else None,  # First 3 logs
                    "error": detail if status == "error" else None,
                }
            )

    return steps


def compute_cell_diffs(
    golden_path: Path,
    agent_path: Path,
    init_path: Path | None = None,
) -> list[dict]:
    """Compute cell-by-cell diffs between golden and agent output."""
    diffs = []

    try:
        golden_dfs = load_workbook_as_dataframes(str(golden_path))
        agent_dfs = load_workbook_as_dataframes(str(agent_path))
        init_dfs = load_workbook_as_dataframes(str(init_path)) if init_path else {}
    except Exception as e:
        return [{"error": f"Failed to load workbooks: {e}"}]

    for sheet_name, golden_df in golden_dfs.items():
        agent_df = agent_dfs.get(sheet_name)
        init_df = init_dfs.get(sheet_name)

        if agent_df is None:
            diffs.append(
                {
                    "sheet": sheet_name,
                    "error": "Sheet missing in agent output",
                }
            )
            continue

        # Align dataframes
        aligned = align_multiple_dataframes([golden_df, agent_df])
        golden_aligned, agent_aligned = aligned[0], aligned[1]

        # Find cells that should have changed (golden vs init)
        if init_df is not None:
            init_aligned = align_multiple_dataframes([golden_df, init_df])[1]
            should_change = cells_differ(init_aligned, golden_aligned)
        else:
            should_change = np.ones(golden_aligned.shape, dtype=bool)

        # Find mistakes (golden vs agent)
        mistakes = cells_differ(golden_aligned, agent_aligned)

        # Only report mistakes in cells that should have changed
        mistake_mask = np.logical_and(should_change, mistakes)

        # Extract cell details
        rows, cols = np.where(mistake_mask)
        for r, c in zip(rows, cols):
            if r < len(golden_aligned.index) and c < len(golden_aligned.columns):
                cell_addr = f"{golden_aligned.columns[c]}{golden_aligned.index[r]}"
                expected = golden_aligned.iloc[r, c]
                actual = (
                    agent_aligned.iloc[r, c]
                    if r < len(agent_aligned) and c < len(agent_aligned.columns)
                    else None
                )

                # Convert numpy types to Python types
                if pd.isna(expected):
                    expected = None
                elif isinstance(expected, (np.integer, np.floating)):
                    expected = float(expected)

                if pd.isna(actual):
                    actual = None
                elif isinstance(actual, (np.integer, np.floating)):
                    actual = float(actual)

                diffs.append(
                    {
                        "sheet": sheet_name,
                        "cell": cell_addr,
                        "expected": expected,
                        "actual": actual,
                    }
                )

        # Limit to first 100 diffs per sheet
        if len([d for d in diffs if d.get("sheet") == sheet_name]) > 100:
            diffs.append(
                {
                    "sheet": sheet_name,
                    "note": "Truncated - more than 100 cell diffs",
                }
            )

    return diffs[:500]  # Limit total diffs


def find_colored_xlsx(task_id: str, benchmark_dir: Path) -> str | None:
    """Find the colored xlsx file for a task."""
    # Check in the metadata for annotated_output_file path
    metadata_file = benchmark_dir / f"_run_metadata_v21_{task_id}.json"
    if metadata_file.exists():
        with open(metadata_file) as f:
            data = json.load(f)

        for exec_data in data.get("executions", []):
            for verif in exec_data.get("verifications", []):
                annotated = verif.get("metadata", {}).get("annotated_output_file")
                if annotated:
                    return annotated

    return None


def find_golden_and_agent_files(task_id: str, goldens_dir: Path, benchmark_dir: Path) -> tuple:
    """Find golden, init, and agent output files for a task."""
    # Find golden directory
    golden_dir = None
    for d in goldens_dir.iterdir():
        if d.is_dir() and task_id.replace("_", " ") in d.name.lower().replace("_", " "):
            golden_dir = d
            break

    if not golden_dir:
        # Try exact match
        for d in goldens_dir.iterdir():
            clean_name = d.name.lower().replace("v21 ", "").replace(" ", "_")
            if clean_name == task_id:
                golden_dir = d
                break

    golden_file = None
    init_file = None
    if golden_dir:
        for f in golden_dir.glob("golden_*.xlsx"):
            golden_file = f
            break
        for f in golden_dir.glob("init_*.xlsx"):
            init_file = f
            break

    # Find agent output
    agent_file = None
    metadata_file = benchmark_dir / f"_run_metadata_v21_{task_id}.json"
    if metadata_file.exists():
        with open(metadata_file) as f:
            data = json.load(f)

        for exec_data in data.get("executions", []):
            output_files = exec_data.get("output_files", [])
            if output_files:
                # Convert remote path to local path pattern
                remote_path = output_files[0]
                # Look for downloaded file
                task_output_dir = benchmark_dir / f"task_v21_{task_id}_run_0" / "outputs"
                if task_output_dir.exists():
                    for f in task_output_dir.glob("*.xlsx"):
                        agent_file = f
                        break

    return golden_file, init_file, agent_file


def extract_task_data(
    task_id: str,
    metadata_path: Path,
    goldens_dir: Path,
    benchmark_dir: Path,
    scores: dict,
) -> dict:
    """Extract complete data for a single task."""
    with open(metadata_path) as f:
        metadata = json.load(f)

    # Basic info
    result = {
        "task_id": task_id,
        "prompt": metadata.get("task_description", ""),
        "accuracy": scores.get("accuracy"),
        "placement": scores.get("placement"),
        "hardcodes": scores.get("hardcodes"),
    }

    # Session link and agent reasoning
    for exec_data in metadata.get("executions", []):
        exec_meta = exec_data.get("metadata", {})
        result["share_link"] = exec_meta.get("share_link")
        result["modal_url"] = exec_meta.get("modal_url")
        result["session_id"] = exec_meta.get("session_id")

        conversation = exec_meta.get("conversation_parts", [])
        result["agent_reasoning"] = extract_agent_reasoning(conversation)
        result["total_conversation_parts"] = len(conversation)

        # Colored xlsx path
        for verif in exec_data.get("verifications", []):
            annotated = verif.get("metadata", {}).get("annotated_output_file")
            if annotated:
                result["colored_xlsx_path"] = annotated

    # Compute cell diffs
    golden_file, init_file, agent_file = find_golden_and_agent_files(
        task_id, goldens_dir, benchmark_dir
    )

    if golden_file and agent_file:
        result["cell_diffs"] = compute_cell_diffs(golden_file, agent_file, init_file)
        result["golden_file"] = str(golden_file)
        result["agent_output_file"] = str(agent_file)
    else:
        result["cell_diffs"] = []
        result["cell_diffs_error"] = f"Missing files: golden={golden_file}, agent={agent_file}"

    return result


def main():
    benchmark_dir = Path(
        "/Users/user/Documents/GitHub/research-infra/local_data/benchmark_20251210_156d09da"
    )
    goldens_dir = Path("/Users/user/Documents/GitHub/research-infra/local_data/pv_release_v21")
    output_path = Path(
        "/Users/user/Documents/GitHub/research-infra/data/docs/benchmark_task_data.json"
    )

    # Load verification scores
    with open(benchmark_dir / "_verification.json") as f:
        verification = json.load(f)

    # Build scores lookup
    scores_by_task = {}
    for result in verification.get("results", []):
        raw_id = result.get("task_id", "")
        task_id = re.sub(r"^v\d+_", "", raw_id)
        task_id = re.sub(r"_run_\d+$", "", task_id)

        if task_id not in scores_by_task:
            scores_by_task[task_id] = {"runs": []}
        scores_by_task[task_id]["runs"].append(result.get("scores", {}))

    # Average scores
    for task_id, data in scores_by_task.items():
        runs = data["runs"]
        for key in ["accuracy", "placement", "hardcodes", "overwriting"]:
            values = [r.get(key) for r in runs if r.get(key) is not None]
            if values:
                scores_by_task[task_id][key] = sum(values) / len(values)

    # Extract data for each task
    all_tasks = []
    metadata_files = sorted(benchmark_dir.glob("_run_metadata_v21_*.json"))

    for metadata_path in metadata_files:
        # Extract task_id from filename
        match = re.search(r"_run_metadata_v21_(.+?)\.json$", metadata_path.name)
        if not match:
            continue

        task_id = match.group(1)
        scores = scores_by_task.get(task_id, {})

        print(f"Processing: {task_id}")
        try:
            task_data = extract_task_data(
                task_id, metadata_path, goldens_dir, benchmark_dir, scores
            )
            all_tasks.append(task_data)
        except Exception as e:
            print(f"  Error: {e}")
            all_tasks.append(
                {
                    "task_id": task_id,
                    "error": str(e),
                }
            )

    # Sort by accuracy (lowest first)
    all_tasks.sort(key=lambda x: x.get("accuracy") or 999)

    # Write output
    output = {
        "description": "Complete benchmark task data for agent improvement analysis",
        "generated_from": str(benchmark_dir),
        "total_tasks": len(all_tasks),
        "tasks": all_tasks,
    }

    output_path.write_text(json.dumps(output, indent=2, default=str))
    print(f"\nWrote {len(all_tasks)} tasks to {output_path}")

    # Also generate markdown summary
    md_path = output_path.with_suffix(".md")
    generate_markdown(all_tasks, md_path)
    print(f"Wrote markdown to {md_path}")


def generate_markdown(tasks: list[dict], output_path: Path):
    """Generate markdown version of task data."""
    lines = [
        "# Benchmark Task Data for Agent Improvement",
        "",
        "**Purpose**: Complete task-by-task data for debugging and hillclimbing agent performance.",
        "",
        "**Contents per task**:",
        "- Task prompt and scores",
        "- Session share link (click to view agent execution)",
        "- Agent reasoning steps (tool calls, decisions)",
        "- Cell-by-cell diffs (expected vs actual values)",
        "- Path to colored xlsx file",
        "",
        "---",
        "",
    ]

    for task in tasks:
        task_id = task.get("task_id", "unknown")
        accuracy = task.get("accuracy")
        placement = task.get("placement")

        lines.append(f"## {task_id}")
        lines.append("")

        # Scores
        score_parts = []
        if accuracy is not None:
            score_parts.append(f"**Accuracy**: {accuracy * 100:.1f}%")
        if placement is not None:
            score_parts.append(f"**Placement**: {placement * 100:.0f}%")
        if score_parts:
            lines.append(" | ".join(score_parts))
            lines.append("")

        # Share link
        if share_link := task.get("share_link"):
            lines.append(f"**Session**: [{share_link}]({share_link})")
            lines.append("")

        # Prompt
        if prompt := task.get("prompt"):
            lines.append("**Prompt**:")
            lines.append(f"> {prompt[:500]}{'...' if len(prompt) > 500 else ''}")
            lines.append("")

        # Colored xlsx
        if colored_path := task.get("colored_xlsx_path"):
            lines.append(f"**Colored Output**: `{colored_path}`")
            lines.append("")

        # Agent reasoning (abbreviated)
        if reasoning := task.get("agent_reasoning"):
            lines.append("**Agent Reasoning** (key steps):")
            lines.append("```")
            step_count = 0
            for step in reasoning:
                if step.get("type") == "tool_call":
                    desc = step.get("description", "")
                    lines.append(f"→ {step.get('tool')}: {desc[:100]}")
                    step_count += 1
                elif step.get("type") == "tool_result" and step.get("status") == "error":
                    lines.append(f"✗ ERROR: {step.get('error', '')[:100]}")
                    step_count += 1
                if step_count >= 10:
                    lines.append(f"... ({len(reasoning) - 10} more steps)")
                    break
            lines.append("```")
            lines.append("")

        # Cell diffs (abbreviated)
        if diffs := task.get("cell_diffs"):
            errors = [d for d in diffs if "error" not in d and "note" not in d]
            if errors:
                lines.append(f"**Cell Diffs** ({len(errors)} mismatches):")
                lines.append("```")
                for diff in errors[:15]:
                    exp = diff.get("expected")
                    act = diff.get("actual")
                    # Format values
                    exp_str = f"{exp:.4f}" if isinstance(exp, float) else str(exp)
                    act_str = f"{act:.4f}" if isinstance(act, float) else str(act)
                    lines.append(
                        f"{diff.get('sheet')}!{diff.get('cell')}: expected={exp_str}, got={act_str}"
                    )
                if len(errors) > 15:
                    lines.append(f"... ({len(errors) - 15} more)")
                lines.append("```")
                lines.append("")

        lines.append("---")
        lines.append("")

    output_path.write_text("\n".join(lines))


if __name__ == "__main__":
    main()
