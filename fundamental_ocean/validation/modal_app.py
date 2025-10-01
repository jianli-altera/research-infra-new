from modal import App, Image, Secret  # type: ignore
import modal  # type: ignore
import os
from datetime import datetime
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

# Create the main Modal app
app = App("fundamental-ocean-validation-cron", image=base_image)

# Define secret reference
POSTGRES_SECRET = Secret.from_name("postgres")


@app.function(
    schedule=modal.Cron("0 * * * *"),  # Run every hour at minute 0
    secrets=[POSTGRES_SECRET],
    timeout=1800,  # 30 minutes timeout
    retries=modal.Retries(
        max_retries=2,  # Total of 3 attempts (1 initial + 2 retries)
        backoff_coefficient=2.0,
        initial_delay=60,  # Wait 1 minute before first retry
    ),
)
def run_validation_cron():
    """
    Run all data validators hourly.
    """
    # Log start time
    start_time = datetime.now()
    print(f"🚀 Starting validation run at {start_time}")
    print(f"📁 Working directory: {os.getcwd()}")
    print(
        f"🔑 Environment variables set: DATABASE_URL={'set' if 'DATABASE_URL' in os.environ else 'not set'}"
    )

    try:
        # Run all validators
        # - delete_invalid=False: We don't want the cron job to delete data automatically
        # - print_results=True: We want to see the results in the logs
        # - connection_string=None: Will use DATABASE_URL from environment
        results = run_all_validators(
            delete_invalid=False, print_results=True, connection_string=None
        )

        # Log summary statistics
        print("\n" + "=" * 60)
        print("📊 VALIDATION SUMMARY")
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

        # Check for high error rates
        langgraph_total = results["langgraph"]["total_traces"]
        if langgraph_total > 0:
            error_rate = (langgraph_stats["invalid_traces"] / langgraph_total) * 100
            if error_rate > 10:
                print(f"\n⚠️  WARNING: High LangGraph error rate: {error_rate:.1f}%")

        excel_total = excel_results["total_excel_traces"]
        if excel_total > 0:
            error_rate = (excel_results["invalid_traces"] / excel_total) * 100
            if error_rate > 10:
                print(f"\n⚠️  WARNING: High Excel error rate: {error_rate:.1f}%")

        print("\n✅ Validation completed successfully")

    except Exception as e:
        print(f"\n❌ Validation failed with error: {type(e).__name__}: {e}")
        raise

    # Log completion time
    end_time = datetime.now()
    duration = end_time - start_time
    print(f"\n⏱️ Validation completed in {duration.total_seconds():.2f} seconds")


@app.local_entrypoint()
def main():
    """
    Local entrypoint for testing.
    Run with: modal run fundamental_ocean/validation/modal_app.py
    """
    print("🏃 Running validation cron locally...")
    run_validation_cron.remote()
