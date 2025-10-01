from modal import App, Image, Secret  # type: ignore
import modal  # type: ignore
import os
from datetime import datetime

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
from fundamental_ocean.validation.validate_data import run_all_validators

# Create base image with all common dependencies
base_image = (
    Image.debian_slim(python_version="3.11")
    # Install all required dependencies
    .pip_install_from_pyproject("pyproject.toml")
    # Install additional dependencies for cron jobs
    .pip_install(
        "google-cloud-storage>=2.10.0",  # For GCS operations
    )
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


# Main validation cron job - runs everything together every hour at minute 45
@app.function(
    schedule=modal.Cron("45 * * * *"),
    secrets=[POSTGRES_SECRET],
    timeout=1800,  # 30 minutes timeout
    retries=modal.Retries(
        max_retries=2,
        backoff_coefficient=2.0,
        initial_delay=60,
    ),
)
def all_validations_cron():
    """
    Run all data validators hourly.
    This is the main validation job that runs everything together.
    """
    # Log start time
    start_time = datetime.now()
    print(f"🚀 Starting all validations at {start_time}")
    print(f"📁 Working directory: {os.getcwd()}")
    print(
        f"🔑 Environment variables set: DATABASE_URL={'set' if 'DATABASE_URL' in os.environ else 'not set'}"
    )

    try:
        # Run all validators
        results = run_all_validators(
            delete_invalid=True, print_results=True, connection_string=None
        )

        # Log summary statistics
        print("\n" + "=" * 60)
        print("📊 COMBINED VALIDATION SUMMARY")
        print("=" * 60)

        # LangGraph summary
        langgraph_stats = results["langgraph"]["overall_stats"]
        print(
            f"LangGraph: {langgraph_stats['valid_traces']} valid, {langgraph_stats['invalid_traces']} invalid"
        )

        # Excel summary
        excel_results = results["excel"]
        print(
            f"Excel: {excel_results['valid_traces']} valid, {excel_results['invalid_traces']} invalid"
        )

        print("\n✅ All validations completed successfully")

    except Exception as e:
        print(f"\n❌ Validation failed with error: {type(e).__name__}: {e}")
        raise

    # Log completion time
    end_time = datetime.now()
    duration = end_time - start_time
    print(f"\n⏱️ All validations completed in {duration.total_seconds():.2f} seconds")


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
    else:
        all_validations_cron.remote()
