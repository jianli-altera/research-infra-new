import os

import modal

from fundamental_ocean.modal_utils.app_names import get_app_name
from fundamental_ocean.modal_utils.constants import OCEAN_VALIDATION_CRON
from fundamental_ocean.utils.modal_utils import POSTGRES_SECRET, base_image

# Import validator functions
from fundamental_ocean.validation.excel_trace_validators import (
    run_excel_validation_cron,
)
from fundamental_ocean.validation.langgraph_validators import (
    run_langgraph_validation_cron,
)
from fundamental_ocean.validation.remove_orphans_validator import (
    run_orphan_cleanup_cron,
)

# Create the main Modal app for validation with environment-aware naming
APP_NAME = get_app_name(OCEAN_VALIDATION_CRON)
app = modal.App(APP_NAME, image=base_image)

# Define secret reference


# Excel validation cron job - runs every hour at minute 15
@app.function(
    schedule=modal.Cron("15 * * * *"),
    secrets=[POSTGRES_SECRET],
    timeout=1800,  # 30 minutes timeout
    retries=modal.Retries(
        max_retries=2,
        backoff_coefficient=2.0,
        initial_delay=60,
    ),
)
def excel_validation_cron():
    """Run Excel trace validation hourly."""
    return run_excel_validation_cron(delete_invalid=True)


# LangGraph validation cron job - runs every hour at minute 30
@app.function(
    schedule=modal.Cron("30 * * * *"),
    secrets=[POSTGRES_SECRET],
    timeout=1800,  # 30 minutes timeout
    retries=modal.Retries(
        max_retries=2,
        backoff_coefficient=2.0,
        initial_delay=60,
    ),
)
def langgraph_validation_cron():
    """Run LangGraph trace validation hourly."""
    return run_langgraph_validation_cron(delete_invalid=True)


# Orphan cleanup cron job - runs daily at 2 AM
@app.function(
    schedule=modal.Cron("0 2 * * *"),
    secrets=[POSTGRES_SECRET],
    timeout=1800,  # 30 minutes timeout
    retries=modal.Retries(
        max_retries=2,
        backoff_coefficient=2.0,
        initial_delay=60,
    ),
)
def orphan_cleanup_cron():
    """Run orphaned records cleanup daily."""
    # Only delete orphans in production, dry run otherwise
    delete_orphans = os.environ.get("MODAL_ENVIRONMENT") == "production"
    return run_orphan_cleanup_cron(delete_orphans=delete_orphans)


@app.local_entrypoint()
def main(validator: str = "all"):
    """
    Local entrypoint for testing.

    Run with:
        # Run all validators
        modal run fundamental_ocean/validation/modal_app.py

        # Run specific validator
        modal run fundamental_ocean/validation/modal_app.py --validator excel
        modal run fundamental_ocean/validation/modal_app.py --validator langgraph
        modal run fundamental_ocean/validation/modal_app.py --validator orphans
    """
    print(f"🏃 Running {validator} validation locally...")

    if validator == "excel":
        excel_validation_cron.remote()
    elif validator == "langgraph":
        langgraph_validation_cron.remote()
    elif validator == "orphans":
        orphan_cleanup_cron.remote()
