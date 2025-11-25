from __future__ import annotations

import traceback

import modal
import os

from fundamental_ocean.analyze.kraken_agent import KrakenAgent
from fundamental_ocean.analyze.models import (
    KrakenAnalysisRequest,
    KrakenAnalysisResponse,
)
from fundamental_ocean.analyze.constants import KRAKEN_ERROR_PREFIX
from fundamental_ocean.modal_utils.app_names import get_app_name, create_env_secret
from fundamental_ocean.modal_utils.constants import OCEAN_KRAKEN
from fundamental_ocean.utils.modal_utils import base_image

# Secrets - environment_name omitted so Modal uses deployment environment
ANTHROPIC_SECRET = modal.Secret.from_name(
    "anthropic-secret", required_keys=["ANTHROPIC_API_KEY"]
)
KRAKEN_LANGSMITH_SECRET = modal.Secret.from_name(
    "kraken-langsmith-secret", required_keys=["LANGSMITH_API_KEY", "LANGSMITH_PROJECT"]
)
GCS_KRAKEN_SECRET = modal.Secret.from_name("kraken-googlecloud-secret")
POSTGRES_KRAKEN_SECRET = modal.Secret.from_name(
    "googlecloud-secret",
    required_keys=[
        "GOOGLE_ACCESS_KEY_ID",
        "GOOGLE_ACCESS_KEY_SECRET",
        "POSTGRES_PASSWORD",
    ],
)

# Modal app configuration
app = modal.App(get_app_name(OCEAN_KRAKEN))

# Modal volume for persistent storage
vol = modal.Volume.from_name("kraken-data", create_if_missing=True)


@app.function(
    image=base_image,
    timeout=1800,  # 30 minutes
    volumes={"/data/kraken-data": vol},
    secrets=create_env_secret(
        ANTHROPIC_SECRET,
        KRAKEN_LANGSMITH_SECRET,
        GCS_KRAKEN_SECRET,
        POSTGRES_KRAKEN_SECRET,
    ),
)
@modal.fastapi_endpoint(method="POST")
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
                "error": f"Invalid request parameters: {str(validation_error)}",
            }

        # Run the analysis logic
        try:
            # Debug: Log all environment variables to help diagnose the issue
            if not os.getenv("ANTHROPIC_API_KEY") or not os.getenv("LANGSMITH_API_KEY"):
                raise ValueError(
                    "Error: Anthropic API key or LangSmith API key not found on Modal secrets."
                )

            # Initialize the agent with tracing enabled
            print(f"Initializing KrakenAgent with model: {analysis_request.model_name}")
            agent = KrakenAgent(analysis_request.model_name)

            # Run the analysis with command routing
            if analysis_request.command == "trace" and analysis_request.trace_id:
                print(f"Running trace analysis for trace: {analysis_request.trace_id}")
                result = agent.analyze(
                    f"Analyze trace {analysis_request.trace_id}. Get all trace data, golden file, output file, and diff file for trace_id '{analysis_request.trace_id}'. Then use query_excel to examine the Excel files and tell me what went wrong in this execution."
                )
            else:
                raise ValueError(
                    f"Invalid request: command={analysis_request.command}, trace_id={analysis_request.trace_id}"
                )

            print("Kraken Agent analysis completed successfully on Modal")

        except Exception as analysis_error:
            print(f"ERROR in Kraken Agent: {str(analysis_error)}")
            print(f"Traceback: {traceback.format_exc()}")
            result = f"{KRAKEN_ERROR_PREFIX} {str(analysis_error)}"

        # Check if the result contains a Kraken error
        is_error = result.startswith(KRAKEN_ERROR_PREFIX)

        return KrakenAnalysisResponse(
            success=not is_error,
            result=result if not is_error else "",
            error=result if is_error else None,
        )

    except Exception as e:
        error_msg = f"{KRAKEN_ERROR_PREFIX} {str(e)}"
        print(f"ERROR in Kraken Agent endpoint: {error_msg}")
        print(f"Traceback: {traceback.format_exc()}")

        return KrakenAnalysisResponse(success=False, result="", error=error_msg)
