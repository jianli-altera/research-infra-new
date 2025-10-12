from __future__ import annotations

import os
import traceback

import modal
from langsmith import traceable

from fundamental_ocean.analyze.kraken_agent import KrakenAgent
from fundamental_ocean.utils.modal_utils import base_image

# Modal app configuration
app = modal.App("ocean-kraken")

# Modal volume for persistent storage
vol = modal.Volume.from_name("kraken-data", create_if_missing=True)


@app.function(
    image=base_image,
    timeout=1800,  # 30 minutes
    volumes={"/data": vol},
    secrets=[
        modal.Secret.from_name("anthropic-api-key"),
        modal.Secret.from_name("langsmith-secret"),
    ],
)
@traceable(name="LangGraph", run_type="chain")
def run_analysis(
    instruction: str,
    command: str,
    benchmark_run_id: str,
    task_id: str = None,
    model_name: str = "claude-sonnet-4-5-20250929",
) -> str:
    """
    Run the Kraken Agent analysis with command routing on Modal.

    Args:
        instruction: The analysis instruction
        command: The command type (analyze, benchmark-task, research)
        benchmark_run_id: The benchmark run ID
        task_id: The task ID for task-specific analysis (optional)
        model_name: The model name to use

    Returns:
        The analysis results
    """
    try:
        # Debug: Log all environment variables to help diagnose the issue
        if not os.getenv("ANTHROPIC_API_KEY") or not os.getenv("LANGSMITH_API_KEY"):
            raise ValueError(
                "Error: Anthropic API key or LangSmith API key not found on Modal secrets."
            )

        # Initialize Modal volume directory structure
        os.makedirs(f"/data/benchmarks/{benchmark_run_id}", exist_ok=True)
        print(
            f"Initialized Modal volume directory: /data/benchmarks/{benchmark_run_id}"
        )

        # Initialize the agent with tracing enabled
        print(f"Initializing KrakenAgent with model: {model_name}")
        agent = KrakenAgent(model_name)

        # Run the analysis with command routing
        print(
            f"Running analysis for benchmark: {benchmark_run_id} with command: {command}"
        )
        print(f"Instruction: {instruction[:100]}...")  # Show first 100 chars
        result = agent.process_with_command(
            instruction=instruction,
            command=command,
            benchmark_run_id=benchmark_run_id,
            task_id=task_id,
        )

        print("Kraken Agent analysis completed successfully on Modal")
        return result

    except Exception as e:
        print(f"ERROR in Kraken Agent: {str(e)}")
        print(f"Traceback: {traceback.format_exc()}")
        return f"Error: {str(e)}"
