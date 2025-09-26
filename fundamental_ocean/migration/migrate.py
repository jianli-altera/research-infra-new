#!/usr/bin/env python3
"""
Migration script to convert downloaded benchmark data into structured model format.
"""

import json
from pathlib import Path
from typing import Dict, List, Optional, Any

# Remove dataclasses import since models.py uses regular classes
from datetime import datetime

# Import the models we've already defined
from fundamental_ocean.models.models import VerificationResult, Task, AgentTrace, BenchmarkExecution


def model_to_dict(obj) -> Dict[str, Any]:
    """Convert model object to dictionary."""
    result = {}
    for key in dir(obj):
        if not key.startswith("_") and not callable(getattr(obj, key)):
            value = getattr(obj, key)
            if hasattr(value, "__dict__") and not isinstance(
                value, (str, int, float, bool, list, dict, type(None))
            ):
                # Recursively convert nested model objects
                result[key] = model_to_dict(value)
            elif isinstance(value, list) and value and hasattr(value[0], "__dict__"):
                # Handle lists of model objects
                result[key] = [model_to_dict(item) for item in value]
            else:
                result[key] = value
    return result


def load_json_file(file_path: str) -> Optional[Dict]:
    """Load JSON file safely."""
    try:
        with open(file_path, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"Error loading {file_path}: {e}")
        return None


def extract_verification_results(
    task_dir: Path, task_def: Dict
) -> List[VerificationResult]:
    """Extract verification results from task directory."""
    verification_results = []
    verifications_dir = task_dir / "verifications"

    if not verifications_dir.exists():
        return verification_results

    # Load verification summary for scores
    summary_file = verifications_dir / "summary.json"
    summary_data = load_json_file(str(summary_file)) if summary_file.exists() else {}

    # Process each verification directory
    verification_dirs = [
        d
        for d in verifications_dir.iterdir()
        if d.is_dir() and d.name.startswith("verification_")
    ]

    if not verification_dirs:
        print(f"No verification directories found in {verifications_dir}")
        return verification_results

    print(f"Found {len(verification_dirs)} verification directories")

    for i, ver_dir in enumerate(sorted(verification_dirs)):
        print(f"Processing {ver_dir.name}")
        result_file = ver_dir / "result.json"
        if not result_file.exists():
            print("  No result.json found")
            continue

        result_data = load_json_file(str(result_file))
        if not result_data:
            print("  Failed to load result.json")
            continue

        # Skip failed verifications
        if not result_data.get("success", True) or result_data.get("error"):
            print(
                f"  Skipping failed verification: success={result_data.get('success')}, error={result_data.get('error')}"
            )
            continue

        # Get output files for this verification
        output_files = []
        outputs_dir = ver_dir / "outputs"
        if outputs_dir.exists():
            output_files = [str(f) for f in outputs_dir.glob("*") if f.is_file()]
        print(f"  Found {len(output_files)} output files")

        # Extract score and reason from summary if available
        score = None
        reason = None
        if "results" in summary_data and i < len(summary_data["results"]):
            result_entry = summary_data["results"][i]
            score = result_entry.get("score")
            reason = result_entry.get("reason")
        elif "scores" in summary_data and i < len(summary_data["scores"]):
            score = summary_data["scores"][i]

        print(f"  Score: {score}, Reason: {reason[:50] if reason else None}...")

        # Create verifier AgentTrace
        verifier_trace = AgentTrace()
        verifier_trace.agent_name = "verifier"
        verifier_trace.trace_id = f"{task_def.get('request_id', '')}_{ver_dir.name}"
        verifier_trace.message_history = result_data.get("conversation_parts", [])
        verifier_trace.model = "claude-sonnet-4-20250514"  # Verifiers use this model

        # Generate unique verification ID using UUID and index
        import uuid

        verification_index = ver_dir.name.split("_")[
            -1
        ]  # Extract "0" from "verification_0"
        unique_verification_id = f"ver_{uuid.uuid4().hex[:12]}_{verification_index}"
        task_id = task_def.get("original_task_id", "")

        verification_result = VerificationResult()
        verification_result.verification_id = unique_verification_id
        verification_result.trace_id = ""  # Will be set when we know the trace UUID
        verification_result.task_id = task_id
        verification_result.benchmark_run_id = task_def.get("request_id", "")
        verification_result.type = "agent"  # All current verifications are agent-based
        verification_result.score = score
        verification_result.reason = reason
        verification_result.output_files = output_files
        verification_result.verifier_trace = verifier_trace
        verification_result.duration_ms = result_data.get("total_time_ms")
        verification_result.metadata = {}
        verification_results.append(verification_result)

    print(f"Extracted {len(verification_results)} verification results")
    return verification_results


def migrate_task(task_definition_file: str, data_dir: Path) -> Optional[Dict]:
    """Migrate a single task to the new format."""
    # Load task definition
    task_def = load_json_file(task_definition_file)
    if not task_def:
        return None

    # Skip if success=false or error exists
    task_result_file = task_definition_file.replace(".json", "_result.json")
    task_result = load_json_file(task_result_file)
    if not task_result:
        return None

    if not task_result.get("success", True) or task_result.get("error"):
        print(f"Skipping failed task: {task_def.get('task_id', 'unknown')}")
        return None

    # Extract task directory name from filename
    # e.g., task_Task_35_run_1.json -> task_Task_35_run_1
    task_dir_name = Path(task_definition_file).stem
    task_dir = data_dir / task_dir_name

    # Create Task object
    task = Task()
    task.task_id = task_def.get(
        "original_task_id"
    )  # Use original_task_id as per requirement
    task.description = task_def.get("task_description")
    task.tags = task_def.get("tags", [])
    task.initial_files = (
        [task_def.get("spreadsheet_template_file")]
        if task_def.get("spreadsheet_template_file")
        else None
    )
    task.reference_data_files = task_def.get("reference_data_files", [])
    task.golden_files = (
        [task_def.get("golden_file")] if task_def.get("golden_file") else None
    )
    task.golden_query = task_def.get("golden_query")
    task.golden_diff = task_def.get("golden_diff")
    task.source = "benchmark"

    # Create AgentTrace
    agent_trace = AgentTrace()
    agent_trace.agent_name = "shortcut"
    agent_trace.trace_id = task_def.get("request_id", "")
    agent_trace.message_history = task_result.get("conversation_parts", [])
    agent_trace.model = task_def.get("model", "")

    # Extract verification results
    verification_results = (
        extract_verification_results(task_dir, task_def) if task_dir.exists() else []
    )

    # Create BenchmarkExecution
    trace = BenchmarkExecution()
    trace.benchmark_run_id = task_def.get("request_id", "")
    trace.task_id = task_def.get("original_task_id", "")  # Use original_task_id
    trace.agent_trace = agent_trace
    trace.output_files = (
        [task_result.get("output_file")] if task_result.get("output_file") else None
    )
    trace.code_execution_environment = "spreadjs"  # All tasks run in spreadjs
    trace.duration_ms = task_result.get("total_time_ms")
    trace.metadata = {
        "share_link": task_result.get("share_link"),
        "video_file": task_result.get("video_file"),
        "network_trace": task_result.get("network_trace"),
    }
    # Store just the verification IDs
    trace.verification_ids = (
        [vr.verification_id for vr in verification_results]
        if verification_results
        else None
    )
    trace.source = "benchmark"

    return {
        "task": model_to_dict(task),
        "trace": model_to_dict(trace),
        "verification_results": [
            model_to_dict(vr) for vr in verification_results
        ],  # Return separately for DB insertion
    }


def migrate_all_tasks(data_dir: str, output_file: str) -> None:
    """Migrate all tasks in the data directory."""
    data_path = Path(data_dir)

    # Find all task definition files
    task_files = list(data_path.glob("task_*_run_*.json"))
    task_files = [f for f in task_files if not f.name.endswith("_result.json")]

    print(f"Found {len(task_files)} task files to process")

    migrated_data = {
        "tasks": [],
        "traces": [],
        "migration_info": {
            "timestamp": datetime.now().isoformat(),
            "total_tasks_found": len(task_files),
            "successful_migrations": 0,
            "failed_migrations": 0,
        },
    }

    for task_file in task_files:
        print(f"Processing: {task_file.name}")

        try:
            result = migrate_task(str(task_file), data_path)
            if result:
                migrated_data["tasks"].append(result["task"])
                migrated_data["traces"].append(result["trace"])
                migrated_data["migration_info"]["successful_migrations"] += 1
            else:
                migrated_data["migration_info"]["failed_migrations"] += 1
        except Exception as e:
            print(f"Error processing {task_file.name}: {e}")
            migrated_data["migration_info"]["failed_migrations"] += 1

    # Save migrated data
    with open(output_file, "w") as f:
        json.dump(migrated_data, f, indent=2, default=str)

    print("\nMigration complete!")
    print(f"Successful: {migrated_data['migration_info']['successful_migrations']}")
    print(f"Failed: {migrated_data['migration_info']['failed_migrations']}")
    print(f"Output saved to: {output_file}")


def test_single_task(data_dir: str, task_name: str = "task_Task_35_run_1") -> None:
    """Test migration on a single task."""
    data_path = Path(data_dir)
    task_file = data_path / f"{task_name}.json"

    if not task_file.exists():
        print(f"Task file not found: {task_file}")
        return

    print(f"Testing migration for: {task_name}")

    result = migrate_task(str(task_file), data_path)
    if result:
        # Pretty print the result
        print("\n=== MIGRATED TASK ===")
        print(json.dumps(result["task"], indent=2, default=str))

        print("\n=== MIGRATED TRACE ===")
        # Don't print full conversation_parts to keep output readable
        trace_copy = result["trace"].copy()
        if trace_copy.get("agent_trace", {}).get("message_history"):
            trace_copy["agent_trace"]["message_history"] = (
                f"[{len(trace_copy['agent_trace']['message_history'])} messages]"
            )
        if trace_copy.get("verification_results"):
            for vr in trace_copy["verification_results"]:
                if vr.get("verifier_trace"):
                    vr["verifier_trace"] = "[Full verifier trace data]"

        print(json.dumps(trace_copy, indent=2, default=str))

        print("\n=== SUMMARY ===")
        print(f"Task ID: {result['task']['task_id']}")
        print(
            f"Description: {result['task']['description'][:100]}..."
            if result["task"]["description"]
            else "No description"
        )
        print(f"Tags: {result['task']['tags']}")
        print(f"Agent Model: {result['trace']['agent_trace']['model']}")
        print(f"Duration: {result['trace']['duration_ms']}ms")
        print(
            f"Verification Results: {len(result['trace']['verification_results']) if result['trace']['verification_results'] else 0}"
        )

        if result["trace"]["verification_results"]:
            for i, vr in enumerate(result["trace"]["verification_results"]):
                print(
                    f"  - Verification {i}: Score {vr['score']}, {len(vr['output_files']) if vr['output_files'] else 0} output files"
                )

    else:
        print("Migration failed!")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "--full":
        # Run full migration
        migrate_all_tasks(
            "/Users/melissadu/altera/datalake/downloaded_data",
            "/Users/melissadu/altera/datalake/migrated_data.json",
        )
    elif len(sys.argv) > 1 and sys.argv[1] == "--save-test":
        # Test single task and save result
        result = migrate_task(
            "/Users/melissadu/altera/datalake/downloaded_data/task_Task_35_run_1.json",
            Path("/Users/melissadu/altera/datalake/downloaded_data"),
        )
        if result:
            with open("/Users/melissadu/altera/datalake/test_migration.json", "w") as f:
                json.dump(result, f, indent=2, default=str)
            print(
                "Test migration saved to: /Users/melissadu/altera/datalake/test_migration.json"
            )
        else:
            print("Test migration failed!")
    else:
        # Test with a single task first
        test_single_task("/Users/melissadu/altera/datalake/downloaded_data")
