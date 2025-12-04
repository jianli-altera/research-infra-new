"""
Modal function for running Alembic migrations.

This module provides a Modal function that can run database migrations
with proper network access through the proxy.

Usage:
    # Run prod migrations
    modal run --env longdev benchmarking/service/migrate.py --environment prod

    # Run dev migrations
    modal run --env longdev benchmarking/service/migrate.py --environment dev

    # Check migration status
    modal run --env longdev benchmarking/service/migrate.py --environment dev --check-only
"""

import modal

from benchmarking.deployment.image import build_base_image
from benchmarking.deployment.secret import gcs_secret
from benchmarking.service.constants import SHORTCUT_RUNNER_APP_NAME
from fundamental_ocean.modal_utils.app_names import create_env_secret

app = modal.App(name=f"{SHORTCUT_RUNNER_APP_NAME}-migrations")
proxy = modal.Proxy.from_name("shortcut-benchmark", environment_name="staging")

# Build image with alembic directory mounted
# The base image mounts Python packages to /root/, but we need alembic files
# in a proper directory structure for the alembic CLI to work
migration_image = (
    build_base_image()
    .add_local_dir(
        "fundamental-ocean/fundamental_ocean/alembic",
        remote_path="/app/alembic",
    )
    .add_local_file(
        "fundamental-ocean/fundamental_ocean/alembic.ini",
        remote_path="/app/alembic.ini",
    )
)


@app.function(
    image=migration_image,
    secrets=create_env_secret(gcs_secret),
    timeout=600,  # 10 minutes should be plenty for migrations
    proxy=proxy,
)
def run_migrations(environment: str = "dev") -> dict:
    """
    Run Alembic migrations within Modal with proper network access.

    Args:
        environment: Target environment ('dev' or 'prod'). Controls which schema is used.

    Returns:
        dict with migration status and details
    """
    import os
    import subprocess

    # Set ENV to control schema selection in alembic/env.py
    os.environ["ENV"] = environment

    # The alembic directory is mounted at /app
    alembic_dir = "/app"

    cmd = ["alembic", "upgrade", "head"]

    print(f"Running migrations for environment: {environment}")
    print(f"Command: {' '.join(cmd)}")
    print("-" * 50)

    try:
        result = subprocess.run(
            cmd,
            cwd=alembic_dir,
            capture_output=True,
            text=True,
            check=True,
        )

        print("STDOUT:")
        print(result.stdout)

        if result.stderr:
            print("STDERR:")
            print(result.stderr)

        return {
            "success": True,
            "environment": environment,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }

    except subprocess.CalledProcessError as e:
        print(f"Migration failed with exit code {e.returncode}")
        print("STDOUT:")
        print(e.stdout)
        print("STDERR:")
        print(e.stderr)

        return {
            "success": False,
            "environment": environment,
            "error": str(e),
            "stdout": e.stdout,
            "stderr": e.stderr,
            "returncode": e.returncode,
        }


@app.function(
    image=migration_image,
    secrets=create_env_secret(gcs_secret),
    timeout=300,
    proxy=proxy,
)
def check_migration_status(environment: str = "dev") -> dict:
    """
    Check current migration status without making changes.

    Args:
        environment: Target environment ('dev' or 'prod')

    Returns:
        dict with current revision and pending migrations
    """
    import os
    import subprocess

    os.environ["ENV"] = environment
    alembic_dir = "/app"

    results = {}

    # Get current revision
    try:
        current = subprocess.run(
            ["alembic", "current"],
            cwd=alembic_dir,
            capture_output=True,
            text=True,
            check=True,
        )
        results["current_revision"] = current.stdout.strip()
    except subprocess.CalledProcessError as e:
        results["current_revision_error"] = e.stderr

    # Get migration history
    try:
        history = subprocess.run(
            ["alembic", "history", "--verbose"],
            cwd=alembic_dir,
            capture_output=True,
            text=True,
            check=True,
        )
        results["history"] = history.stdout
    except subprocess.CalledProcessError as e:
        results["history_error"] = e.stderr

    # Check for pending migrations
    try:
        heads = subprocess.run(
            ["alembic", "heads"],
            cwd=alembic_dir,
            capture_output=True,
            text=True,
            check=True,
        )
        results["heads"] = heads.stdout.strip()
    except subprocess.CalledProcessError as e:
        results["heads_error"] = e.stderr

    results["environment"] = environment
    return results


@app.local_entrypoint()
def main(
    environment: str = "dev",
    check_only: bool = False,
):
    """
    CLI entrypoint for running migrations.

    Usage:
        # Run prod migrations
        modal run benchmarking/service/migrate.py --environment prod

        # Check status only
        modal run benchmarking/service/migrate.py --environment prod --check-only
    """
    if check_only:
        print(f"Checking migration status for {environment}...")
        result = check_migration_status.remote(environment=environment)
        print("\n=== Migration Status ===")
        print(f"Environment: {result.get('environment')}")
        print(f"Current: {result.get('current_revision', 'unknown')}")
        print(f"Heads: {result.get('heads', 'unknown')}")
        if "history" in result:
            print("\n=== Recent History ===")
            # Show last 10 lines of history
            history_lines = result["history"].strip().split("\n")
            for line in history_lines[:10]:
                print(line)
    else:
        print(f"Running migrations for {environment}...")
        result = run_migrations.remote(environment=environment)

        if result["success"]:
            print("\n✅ Migrations completed successfully!")
        else:
            print(f"\n❌ Migrations failed: {result.get('error')}")
            raise SystemExit(1)
