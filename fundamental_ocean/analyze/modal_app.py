from __future__ import annotations
import os

import logging
import traceback
from fundamental_ocean.utils.modal_utils import base_image
import modal
from fundamental_ocean.analyze.kraken import ModalOceanAgent

logger = logging.getLogger(__name__)

# Modal app configuration
app = modal.App("ocean-kraken")

# Modal volume for persistent storage
vol = modal.Volume.from_name("kraken-data", create_if_missing=True)


@app.function(
    image=base_image,
    timeout=1800,  # 30 minutes
    volumes={"/data": vol},
    secrets=[
        modal.Secret.from_name("anthropic"),
        modal.Secret.from_name("langsmith-secret"),
    ],
)
def run_analysis(
    instruction: str,
    benchmark_run_id: str,
    model_name: str = "claude-sonnet-4-5-20250929",
) -> str:
    """
    Run the Ocean Agent analysis on Modal.

    Args:
        instruction: The analysis instruction
        benchmark_run_id: The benchmark run ID
        model_name: The model name to use

    Returns:
        The analysis results
    """
    try:
        # Debug: Log all environment variables to help diagnose the issue
        logger.info("=== Environment Variables Debug ===")
        logger.info("Looking for API keys in environment...")

        # Check if Anthropic API key is available
        anthropic_key = os.getenv("ANTHROPIC_API_KEY")
        if not anthropic_key:
            logger.error("ANTHROPIC_API_KEY not found!")
            logger.info("Available environment variables:")
            for key in sorted(os.environ.keys()):
                if any(
                    term in key.upper() for term in ["LANG", "ANTHROPIC", "API", "KEY"]
                ):
                    value = os.environ[key]
                    logger.info(
                        f"  {key}: {'*' * min(len(value), 10) if value else 'None'}"
                    )
            return """Error: Anthropic API key not found on Modal secrets."""
        else:
            logger.info(f"ANTHROPIC_API_KEY found: {'*' * 10}")

        # Check if LangSmith API key is available
        langsmith_api_key = os.getenv("LANGCHAIN_API_KEY")
        if not langsmith_api_key:
            logger.warning(
                "LANGCHAIN_API_KEY not found - LangSmith tracing will be disabled"
            )
            logger.info("Available LANG* environment variables:")
            for key in sorted(os.environ.keys()):
                if "LANG" in key.upper():
                    value = os.environ[key]
                    logger.info(
                        f"  {key}: {value if 'TRACING' in key or 'PROJECT' in key else ('*' * min(len(value), 10) if value else 'None')}"
                    )
        else:
            logger.info(f"LANGCHAIN_API_KEY found: {'*' * 10}")
            logger.info("LangSmith tracing enabled")

        # Initialize Modal volume directory structure
        os.makedirs(f"/data/benchmarks/{benchmark_run_id}", exist_ok=True)
        logger.info(
            f"Initialized Modal volume directory: /data/benchmarks/{benchmark_run_id}"
        )

        # Initialize the agent with tracing enabled
        agent = ModalOceanAgent(model_name)

        # Run the analysis
        result = agent.process(
            instruction=instruction, benchmark_run_id=benchmark_run_id
        )

        logger.info("Ocean Agent analysis completed successfully on Modal")
        return result

    except Exception as e:
        logger.error(f"Error in Modal Ocean Agent: {traceback.format_exc()}")
        return f"Error: {str(e)}"
