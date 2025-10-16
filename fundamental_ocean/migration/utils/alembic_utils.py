"""
Utility functions for running Alembic migrations programmatically.
"""

import subprocess
import sys
from pathlib import Path
from typing import Optional


def get_alembic_directory() -> Path:
    """Get the path to the alembic directory."""
    # This file is in fundamental_ocean/migration/utils/
    # Alembic is in fundamental_ocean/alembic/
    return Path(__file__).parent.parent.parent / "alembic"


def run_alembic_command(command: str, *args, cwd: Optional[Path] = None) -> bool:
    """
    Run an Alembic command programmatically.

    Args:
        command: The alembic command (e.g., 'upgrade', 'downgrade', 'current')
        *args: Additional arguments for the command
        cwd: Working directory (defaults to fundamental_ocean directory)

    Returns:
        True if successful, False otherwise
    """
    if cwd is None:
        cwd = get_alembic_directory().parent

    cmd = ["alembic", command] + list(args)

    try:
        result = subprocess.run(
            cmd, cwd=str(cwd), capture_output=True, text=True, check=True
        )
        if result.stdout:
            print(result.stdout)
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Alembic command failed: {e.stderr}", file=sys.stderr)
        return False
    except FileNotFoundError:
        print(
            "❌ Alembic not found. Install with: pip install alembic", file=sys.stderr
        )
        return False


def upgrade_to_head() -> bool:
    """
    Upgrade database to the latest migration (head).

    Returns:
        True if successful, False otherwise
    """
    print("🔄 Upgrading database to latest version...")
    success = run_alembic_command("upgrade", "head")
    if success:
        print("✅ Database upgraded successfully")
    return success


def downgrade_by_one() -> bool:
    """
    Downgrade database by one migration.

    Returns:
        True if successful, False otherwise
    """
    print("🔄 Downgrading database by one version...")
    success = run_alembic_command("downgrade", "-1")
    if success:
        print("✅ Database downgraded successfully")
    return success


def get_current_revision() -> Optional[str]:
    """
    Get the current Alembic revision of the database.

    Returns:
        Current revision string or None if failed
    """
    cwd = get_alembic_directory().parent

    try:
        result = subprocess.run(
            ["alembic", "current"],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            check=True,
        )
        # Parse output to extract revision
        # Output format is like: "INFO  [alembic.runtime.migration] Context impl PostgresqlImpl."
        # followed by a line with the revision
        for line in result.stdout.split("\n"):
            if "(" in line and ")" in line:
                # Extract revision from format like "001 (head)"
                return line.split("(")[0].strip()
        return None
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def ensure_schema_migrated() -> bool:
    """
    Ensure the database schema is migrated to the latest version.
    This is the replacement for the old setup_schema() function.

    Returns:
        True if database is at latest version, False otherwise
    """
    print("🔍 Checking database migration status...")
    current = get_current_revision()

    if current is None:
        print("📝 Database not initialized. Running migrations...")
        return upgrade_to_head()
    else:
        print(f"📊 Current revision: {current}")
        print("🔄 Ensuring database is up to date...")
        return upgrade_to_head()


if __name__ == "__main__":
    # Simple CLI for testing
    import sys

    if len(sys.argv) < 2:
        print("Usage: python alembic_utils.py [upgrade|downgrade|current]")
        sys.exit(1)

    command = sys.argv[1]

    if command == "upgrade":
        upgrade_to_head()
    elif command == "downgrade":
        downgrade_by_one()
    elif command == "current":
        revision = get_current_revision()
        if revision:
            print(f"Current revision: {revision}")
        else:
            print("Could not determine current revision")
    else:
        print(f"Unknown command: {command}")
        sys.exit(1)
