from __future__ import annotations

import os
import traceback

import modal
from langsmith import traceable

from fundamental_ocean.analyze.kraken_agent import KrakenAgent
from fundamental_ocean.analyze.models import KrakenAnalysisRequest, KrakenAnalysisResponse
from fundamental_ocean.modal_utils.app_names import get_app_name
from fundamental_ocean.modal_utils.constants import OCEAN_KRAKEN
from fundamental_ocean.utils.modal_utils import (
    ANTHROPIC_SECRET,
    LANGSMITH_SECRET,
    base_image,
)

# Modal app configuration with environment-aware naming
APP_NAME = get_app_name(OCEAN_KRAKEN)
app = modal.App(APP_NAME)

# Modal volume for persistent storage
vol = modal.Volume.from_name("kraken-data", create_if_missing=True)


@app.function(
    image=base_image,
    timeout=1800,  # 30 minutes
    volumes={"/data": vol},
    secrets=[
        ANTHROPIC_SECRET,
        LANGSMITH_SECRET,
    ],
)
@modal.fastapi_endpoint(method="POST")
@traceable(name="LangGraph", run_type="chain")
def run_analysis(request: dict):
    """
    FastAPI POST endpoint and Model functionfor Kraken Agent analysis that accepts JSON request body.

    Args:
        request: Dictionary containing analysis parameters from JSON body

    Returns:
        KrakenAnalysisResponse with analysis results
    """
    try:
        # Convert dict to KrakenAnalysisRequest for validation
        try:
            analysis_request = KrakenAnalysisRequest(**request)
        except Exception as validation_error:
            return {
                "success": False,
                "result": "",
                "error": f"Invalid request parameters: {str(validation_error)}"
            }

        # Run the analysis logic
        try:
            # Debug: Log all environment variables to help diagnose the issue
            if not os.getenv("ANTHROPIC_API_KEY") or not os.getenv("LANGSMITH_API_KEY"):
                raise ValueError(
                    "Error: Anthropic API key or LangSmith API key not found on Modal secrets."
                )

            # Initialize Modal volume directory structure
            os.makedirs(f"/data/benchmarks/{analysis_request.benchmark_run_id}", exist_ok=True)
            print(
                f"Initialized Modal volume directory: /data/benchmarks/{analysis_request.benchmark_run_id}"
            )

            # Initialize the agent with tracing enabled
            print(f"Initializing KrakenAgent with model: {analysis_request.model_name}")
            agent = KrakenAgent(analysis_request.model_name)

            # Run the analysis with command routing
            print(
                f"Running analysis for benchmark: {analysis_request.benchmark_run_id} with command: {analysis_request.command}"
            )
            print(f"Instruction: {analysis_request.instruction[:100]}...")  # Show first 100 chars
            result = agent.process_with_command(
                instruction=analysis_request.instruction,
                command=analysis_request.command,
                benchmark_run_id=analysis_request.benchmark_run_id,
                task_id=analysis_request.task_id,
            )

            print("Kraken Agent analysis completed successfully on Modal")

        except Exception as analysis_error:
            print(f"ERROR in Kraken Agent: {str(analysis_error)}")
            print(f"Traceback: {traceback.format_exc()}")
            result = f"Error: {str(analysis_error)}"

        return KrakenAnalysisResponse(
            success=True,
            result=result,
            error=None
        )

    except Exception as e:
        error_msg = f"Error: {str(e)}"
        print(f"ERROR in Kraken Agent endpoint: {error_msg}")
        print(f"Traceback: {traceback.format_exc()}")

        return KrakenAnalysisResponse(
            success=False,
            result="",
            error=error_msg
        )
