#!/usr/bin/env python
"""Analyze agent vs golden: Run tasks multiple times, aggregate with golden, analyze differences.

Configure parameters at the top of main(), then run:
    uv run -m data.src.spreadsheetbench.spreadsheetbench_main
"""

import asyncio
import json
import shutil
from datetime import datetime
from pathlib import Path

from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.benchmark_api.helpers import cleanup_existing_tasks, start_benchmark_run
from data.src.core.config import (
    BENCHMARK_API_URL,
    DEFAULT_MODEL,
    SPREADSHEETBENCH_AGENT_MODE,
    SPREADSHEETBENCH_REPEAT_COUNT,
    SPREADSHEETBENCH_STALL_TIMEOUT,
    get_benchmark_api_key,
)
from data.src.core.download import download_batch_outputs
from data.src.core.utils.logger import setup_logger
from data.src.core.utils.monitor import wait_for_run_completion
from data.src.spreadsheetbench.aggregation import aggregate_runs
from data.src.spreadsheetbench.extraction import (
    extract_annotations_from_analysis,
    extract_modified_query_from_analysis,
)
from data.src.spreadsheetbench.prompts import build_analysis_query
from data.src.spreadsheetbench.verification import (
    cleanup_ooxml_files,
    load_ssb_dataset,
    verify_screening_outputs,
)

logger = setup_logger("L1_agent")

# Tag constants
TAG_BASE = "ssb_l1"
TAG_MULTIRUN = "multirun"
TAG_ANALYSIS = "analysis"
TAGS_MULTIRUN = [TAG_BASE, TAG_MULTIRUN]
TAGS_ANALYSIS = [TAG_BASE, TAG_ANALYSIS]
SSB_URL = "https://staging.tryshortcut.ai/?apiUrl=https://629.preview.fundamentalresearch.ai"
# SSB_URL = "https://staging.tryshortcut.ai"


async def main():
    # ========== CONFIGURATION ==========
    SOURCE_DIR = "/Users/pwang/Desktop/WORK/shortcut-data/data/sources/ssb/ssb_verified_final"
    STALL_TIMEOUT_SECONDS = SPREADSHEETBENCH_STALL_TIMEOUT  # From config

    # Use existing run output
    OUTPUT_DIR = "local_data/ssb_verified_1125"
    run_id = "benchmark_20251125_221217_da2524ea"

    SKIP_STEP1 = True  # Multi-run (testing upload/cleanup)
    SKIP_STEP2 = False  # Aggregate
    SKIP_STEP3 = True  # Analysis
    SKIP_STEP4 = True  # Organize analysis outputs
    REPEAT_COUNT = SPREADSHEETBENCH_REPEAT_COUNT  # From config
    MODEL = DEFAULT_MODEL
    AUTH = get_benchmark_api_key()
    # ===================================

    source_dir = Path(SOURCE_DIR).resolve()
    if not source_dir.exists():
        raise FileNotFoundError(f"Source directory not found: {source_dir}")

    # Setup output directory
    if OUTPUT_DIR:
        output_base = Path(OUTPUT_DIR).resolve()
    else:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_base = Path(f"data/generated/SSB_L1_{timestamp}").resolve()

    output_base.mkdir(parents=True, exist_ok=True)

    step1_dir = output_base / "step1_screening"
    step2_dir = output_base / "step2_aggregated"
    step3_dir = output_base / "step3_analysis"
    step4_dir = output_base / "step4_organized"

    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL, auth_token=AUTH) as client:
        # STEP 1: Multi-run with verification
        if not SKIP_STEP1:
            logger.info("=" * 80)
            logger.info("STEP 1: Running each task multiple times")
            logger.info("=" * 80)
            step1_dir.mkdir(parents=True, exist_ok=True)

            # Pre-cleanup: Delete existing tasks with same tags
            await cleanup_existing_tasks(client, TAGS_MULTIRUN)
            await cleanup_existing_tasks(client, TAGS_MULTIRUN)

            if not run_id:
                # Upload phase: Upload each task with init file + query from .txt
                logger.info("Upload phase: Collecting task directories...")

                task_dirs = [d for d in source_dir.iterdir() if d.is_dir()]
                logger.info(f"Found {len(task_dirs)} tasks in {SOURCE_DIR}")

                # Prepare upload parameters for each task
                upload_params = []
                for task_dir in task_dirs:
                    task_name = task_dir.name

                    # Find init file
                    init_files = list(task_dir.glob("*init*.xlsx"))
                    if not init_files:
                        logger.debug(f"Skipping {task_name} - no init file found")
                        continue
                    init_file = init_files[0]

                    # Find golden file (optional)
                    golden_files = list(task_dir.glob("*golden*.xlsx"))
                    golden_file_content = None
                    if golden_files:
                        with open(golden_files[0], "rb") as f:
                            golden_file_content = f.read()

                    # Read init file
                    with open(init_file, "rb") as f:
                        initial_file = f.read()

                    # Find query from .txt file
                    txt_files = list(task_dir.glob("*.txt"))
                    if len(txt_files) == 0:
                        logger.warning(f"[{task_name}] No .txt file found, skipping")
                        continue
                    elif len(txt_files) > 1:
                        logger.warning(
                            f"[{task_name}] Multiple .txt files found: {[f.name for f in txt_files]}, using first"
                        )

                    with open(txt_files[0], encoding="utf-8") as f:
                        user_query = f.read().strip()

                    # Add to upload params
                    params = {
                        "task_id": task_name,
                        "initial_file": initial_file,
                        "user_query": user_query,
                        "tags": TAGS_MULTIRUN,
                    }
                    if golden_file_content:
                        params["golden_file"] = golden_file_content

                    upload_params.append(params)

                logger.info(f"Found {len(upload_params)} valid tasks with init files")

                # Upload tasks batch
                result = await client.create_tasks_batch(upload_params)
                uploaded_task_ids = result["created_ids"]
                errors = result["errors"]

                if errors:
                    logger.warning(f"Failed to upload {len(errors)} tasks")

                if not uploaded_task_ids:
                    logger.error("No tasks uploaded successfully")
                    return

                logger.info(f"Uploaded {len(uploaded_task_ids)} tasks")

                # Start benchmark with uploaded task IDs
                run_id = await start_benchmark_run(
                    client,
                    tags=TAGS_MULTIRUN,
                    model=MODEL,
                    agent_mode=SPREADSHEETBENCH_AGENT_MODE,
                    target_url=SSB_URL,
                    repeat_count=REPEAT_COUNT,
                )

                # Save metadata
                metadata = {"run_id": run_id, "step": "multi_run"}
                with open(step1_dir / "_metadata.json", "w") as f:
                    json.dump(metadata, f, indent=2)

                logger.info(f"Started benchmark run: {run_id}")

                # Wait for completion
                await wait_for_run_completion(
                    api_client=client,
                    run_id=run_id,
                    stall_timeout_seconds=STALL_TIMEOUT_SECONDS,
                )

            # Download outputs
            await download_batch_outputs(
                run_id=run_id, output_path=str(step1_dir), api_client=client
            )

            # Cleanup: Delete uploaded tasks
            await cleanup_existing_tasks(client, TAGS_MULTIRUN)

            logger.info(f"Step 1 complete. Outputs: {step1_dir}")

        # STEP 2: Aggregate runs
        if not SKIP_STEP2:
            logger.info("=" * 80)
            logger.info("STEP 2: Aggregating runs with golden")
            logger.info("=" * 80)

            if not step1_dir.exists():
                raise FileNotFoundError(f"Step 1 output not found: {step1_dir}")

            # Cleanup ooxml files
            cleanup_ooxml_files(step1_dir)

            # Load dataset
            ssb_dataset = load_ssb_dataset()

            # Run verification
            logger.info("Running SpreadsheetBench verification...")
            scores_csv_path = output_base / "scores.csv"
            verified_count, total_count = verify_screening_outputs(
                step1_dir, source_dir, ssb_dataset, output_csv=scores_csv_path
            )
            logger.info(f"Verified {verified_count}/{total_count} tasks")
            logger.info(f"Scores saved to {scores_csv_path}")

            step2_dir.mkdir(parents=True, exist_ok=True)
            success, errors = aggregate_runs(step1_dir, source_dir, step2_dir)

            logger.info(f"Step 2 complete. Aggregated: {len(success)}, Failed: {len(errors)}")
            logger.info(f"Outputs: {step2_dir}")

        # STEP 3: Analysis run
        if not SKIP_STEP3:
            logger.info("=" * 80)
            logger.info("STEP 3: Running analysis agent")
            logger.info("=" * 80)

            if not step2_dir.exists():
                raise FileNotFoundError(f"Step 2 output not found: {step2_dir}")

            # Pre-cleanup: Delete existing tasks with same tags
            await cleanup_existing_tasks(client, TAGS_ANALYSIS)

            # Load SpreadsheetBench dataset for answer positions
            ssb_dataset = load_ssb_dataset()

            # Prepare upload parameters for each aggregated task
            task_dirs = [d for d in step2_dir.iterdir() if d.is_dir()]
            upload_params = []

            for task_dir in task_dirs:
                base_task_name = task_dir.name

                # Load source metadata
                source_task_dir = source_dir / base_task_name

                # Find query text file
                txt_files = list(source_task_dir.glob("*.txt"))
                original_query = ""

                if len(txt_files) == 0:
                    logger.warning(f"[{base_task_name}] No .txt file found")
                elif len(txt_files) > 1:
                    logger.warning(
                        f"[{base_task_name}] Multiple .txt files found: {[f.name for f in txt_files]}, using first"
                    )
                    with open(txt_files[0]) as f:
                        original_query = f.read().strip()
                else:
                    with open(txt_files[0]) as f:
                        original_query = f.read().strip()

                # Find matching SSB task metadata by checking if SSB task ID is in base_task_name
                matched_metadata = None
                for ssb_task_id in ssb_dataset.keys():
                    if ssb_task_id in base_task_name:
                        matched_metadata = ssb_dataset[ssb_task_id]
                        break

                if not matched_metadata:
                    logger.warning(f"[{base_task_name}] No matching SSB metadata found")
                    matched_metadata = {}

                # Build analysis query
                analysis_query = build_analysis_query(original_query, matched_metadata)

                # Find and read init file from aggregated task directory
                init_files = list(task_dir.glob("init_*.xlsx"))
                if not init_files:
                    logger.warning(f"[{base_task_name}] No init file found, skipping")
                    continue

                with open(init_files[0], "rb") as f:
                    initial_file = f.read()

                upload_params.append(
                    {
                        "task_id": f"analysis_{base_task_name}",
                        "initial_file": initial_file,
                        "user_query": analysis_query,
                        "tags": TAGS_ANALYSIS,
                    }
                )

            # Upload tasks batch
            result = await client.create_tasks_batch(upload_params)
            uploaded_task_ids = result["created_ids"]
            errors = result["errors"]

            if errors:
                logger.warning(f"Failed to upload {len(errors)} tasks")

            if not uploaded_task_ids:
                logger.error("No tasks uploaded successfully")
                return

            logger.info(f"Uploaded {len(uploaded_task_ids)} tasks for analysis")

            # Convert to dict for start_benchmark
            uploaded_tasks = dict.fromkeys(uploaded_task_ids, 1)

            # Start benchmark run
            run_id = await start_benchmark_run(
                client,
                uploaded_tasks,
                MODEL,
                agent_mode=SPREADSHEETBENCH_AGENT_MODE,
                programmatic_only=True,
            )
            logger.info(f"Started analysis run: {run_id}")

            # Save metadata
            step3_dir.mkdir(parents=True, exist_ok=True)
            metadata = {"run_id": run_id, "step": "analysis"}
            with open(step3_dir / "_metadata.json", "w") as f:
                json.dump(metadata, f, indent=2)

            await wait_for_run_completion(
                api_client=client,
                run_id=run_id,
                stall_timeout_seconds=STALL_TIMEOUT_SECONDS,
            )

            # Download outputs
            await download_batch_outputs(
                run_id=run_id, output_path=str(step3_dir), api_client=client
            )

            # Cleanup: Delete uploaded tasks
            await cleanup_existing_tasks(client, TAGS_ANALYSIS)

            logger.info(f"Step 3 complete. Outputs: {step3_dir}")

        # STEP 4: Organize analysis outputs
        if not SKIP_STEP4:
            logger.info("=" * 80)
            logger.info("STEP 4: Organizing analysis outputs")
            logger.info("=" * 80)

            if not step3_dir.exists():
                raise FileNotFoundError(f"Step 3 output not found: {step3_dir}")

            step4_dir.mkdir(parents=True, exist_ok=True)

            # Process each analysis directory
            task_dirs = [
                d for d in step3_dir.iterdir() if d.is_dir() and d.name.startswith("analysis_")
            ]

            for task_dir in task_dirs:
                # Extract base task name (remove analysis_ prefix and _run_X suffix)
                dir_name = task_dir.name.replace("analysis_", "", 1)
                # Remove _run_X suffix if present
                if "_run_" in dir_name:
                    base_task_name = dir_name.rsplit("_run_", 1)[0]
                else:
                    base_task_name = dir_name
                source_task_dir = source_dir / base_task_name

                if not source_task_dir.exists():
                    logger.warning(f"[{base_task_name}] Source directory not found, skipping")
                    continue

                # Create new directory in step4
                new_task_dir = step4_dir / base_task_name
                new_task_dir.mkdir(parents=True, exist_ok=True)

                # Find analysis output file (for annotation extraction)
                xlsx_files = [f for f in task_dir.glob("*.xlsx") if "ooxml" not in f.name.lower()]

                if not xlsx_files:
                    logger.warning(f"[{base_task_name}] No xlsx file found, skipping")
                    continue

                analysis_xlsx_file = xlsx_files[0]
                # Extract annotations from Analysis sheet
                annotations = extract_annotations_from_analysis(analysis_xlsx_file, base_task_name)
                if annotations:
                    annotations_file = new_task_dir / "annotations.txt"
                    with open(annotations_file, "w", encoding="utf-8") as f:
                        f.write(annotations)
                    logger.debug(f"[{base_task_name}] Saved annotations.txt")

                # Copy clean aggregated file from step2 (not the modified analysis file)
                step2_task_dir = step2_dir / base_task_name
                step2_aggregated_file = step2_task_dir / f"init_{base_task_name}.xlsx"
                if step2_aggregated_file.exists():
                    aggregated_target = new_task_dir / f"aggregated_{base_task_name}.xlsx"
                    shutil.copy2(step2_aggregated_file, aggregated_target)
                    logger.debug(f"[{base_task_name}] Copied aggregated file from step2")
                else:
                    logger.warning(f"[{base_task_name}] No annotations found, skipping")

                # Extract modified prompt from Analysis sheet
                if analysis_xlsx_file:
                    modified_query = extract_modified_query_from_analysis(
                        analysis_xlsx_file, base_task_name
                    )
                    if modified_query:
                        modified_prompt_file = new_task_dir / "modified_prompt.txt"
                        with open(modified_prompt_file, "w", encoding="utf-8") as f:
                            f.write(modified_query)
                        logger.debug(f"[{base_task_name}] Saved modified_prompt.txt")

                # Copy init file from source
                init_files = list(source_task_dir.glob("*init*.xlsx"))
                if init_files:
                    shutil.copy2(init_files[0], new_task_dir / init_files[0].name)
                    logger.debug(f"[{base_task_name}] Copied init file")

                # Copy golden file from source
                golden_files = list(source_task_dir.glob("*golden*.xlsx"))
                if golden_files:
                    shutil.copy2(golden_files[0], new_task_dir / golden_files[0].name)
                    logger.debug(f"[{base_task_name}] Copied golden file")

                # Copy prompt (.txt) file from source
                txt_files = list(source_task_dir.glob("*.txt"))
                if txt_files:
                    shutil.copy2(txt_files[0], new_task_dir / txt_files[0].name)
                    logger.debug(f"[{base_task_name}] Copied prompt file")

            logger.info(f"Step 4 complete. Organized {len(task_dirs)} tasks into {step4_dir}")

        logger.info("=" * 80)
        logger.info(f"Complete! Outputs in: {output_base}")
        logger.info("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())
