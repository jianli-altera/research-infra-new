"""Programmatic tasks evaluation - parallel execution of all task IDs."""

import asyncio
import logging
from typing import Dict, Any, List, Tuple
from .production_excel_agent import ProductionExcelAgent
from tools.orchestrator_replay.notebook import verify_run_async

TASK_IDS = [
    "Working_Capital_SN",
    "LonePeak_Medium2",
    "NikoriSimple",
    "Shares_Only_Merger_Model",
    "BIWS_ModelTabOnly_MergerModel",
    "BS_only_60min_3_statements_model",
    "LonePeak_Easy",
    "41238307_9b33_4629_9fc4_6daaa40dba33",
    "IS_Only_30_min_3_statements_model",
    "ContributionOnly_Merger_Model",
    "TEMPLATING_EASY_PETER",
    "Valuation_Dental2",
    "IPO_FollowOn",
    "Simple_AccDil_Classroom",
    "IS_only_60_min_3_statements",
    "Pivot_Table_Simulations",
    "0ce04239_058b_48df_babf_13ad56a113e7",
    "150fd917_e405_400b_9ef2_a709dad589a8",
    "34ad8006_69a9_4a6c_bf44_bf14d5a81dc2",
    "dimora_lake",
    "033868e5_2308_4365_b24e_06c5888826e5",
    "IPO_Valuation_Comps_Only",
    "BS_only_30min_3_Statements_Model",
    "CFS_only_30_min_3_statements_model",
    "CFS_only_60_min_3_statements_model",
]


async def run_single_eval(
    task_id: str, task_description: str = "Create a comprehensive financial analysis"
) -> Tuple[str, Dict[str, Any]]:
    """Run evaluation for a single task ID."""
    try:
        agent = ProductionExcelAgent(
            openai_base_url="https://fairies-training2--vllm-inference-serve.modal.run/v1",  # OpenAI-compatible endpoint
            sandbox_base_url="https://fairies-training2--sheet-leader-env",
            enable_logging=True,
            max_assistant_turns=50,
        )

        result = await agent.run_task(task_description, task_id)

        # We need to wait for the output file to save...
        await asyncio.sleep(30)

        if result.success:
            response = await verify_run_async(result.excel_file_path, task_id)
            return task_id, {"success": True, "response": response, "error": None}
        else:
            return task_id, {"success": False, "response": None, "error": result.error}

    except Exception as e:
        return task_id, {"success": False, "response": None, "error": str(e)}


async def run_parallel_eval(
    task_ids: List[str] = None,
    task_description: str = "Create a comprehensive financial analysis",
) -> Dict[str, Dict[str, Any]]:
    """Run evaluations for all task IDs in parallel."""
    if task_ids is None:
        task_ids = TASK_IDS

    logger = logging.getLogger(__name__)
    logger.info(f"Starting parallel evaluation for {len(task_ids)} tasks")

    # Create tasks for parallel execution
    tasks = [run_single_eval(task_id, task_description) for task_id in task_ids]

    # Run all tasks in parallel
    results = await asyncio.gather(*tasks, return_exceptions=True)

    # Process results
    eval_results = {}
    for result in results:
        if isinstance(result, Exception):
            logger.error(f"Task failed with exception: {result}")
            continue

        task_id, task_result = result
        eval_results[task_id] = task_result

        if task_result["success"]:
            logger.info(f"✅ Task {task_id} completed successfully")
        else:
            logger.error(f"❌ Task {task_id} failed: {task_result['error']}")

    return eval_results


async def main():
    """Run parallel evaluation for all task IDs."""
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    logger = logging.getLogger(__name__)
    logger.info(f"Starting parallel evaluation for {len(TASK_IDS)} task IDs")

    results = await run_parallel_eval()

    # Print summary
    successful = sum(1 for r in results.values() if r["success"])
    failed = len(results) - successful

    logger.info(f"Evaluation complete: {successful} successful, {failed} failed")

    # Print detailed results
    for task_id, result in results.items():
        status = "✅" if result["success"] else "❌"
        print(f"{status} {task_id}: {result}")


if __name__ == "__main__":
    asyncio.run(main())
