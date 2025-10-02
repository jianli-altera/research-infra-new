from modal import App, Image, Secret  # type: ignore
import modal  # type: ignore
import os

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

# Create base image with all common dependencies
base_image = (
    Image.debian_slim(python_version="3.11")
    # Install all required dependencies
    .pip_install_from_pyproject("pyproject.toml")
    # Install additional dependencies for cron jobs
    # Add the fundamental_ocean package
    .add_local_python_source("fundamental_ocean")
    .add_local_file(
        local_path="fundamental_ocean/models/schema.sql",
        remote_path="/root/fundamental_ocean/models/schema.sql",
    )
)

# Create the main Modal app for validation
app = App("fundamental-ocean-validation-cron", image=base_image)

# Define secret reference
POSTGRES_SECRET = Secret.from_name("postgres")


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
