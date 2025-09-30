#!/usr/bin/env python3
"""
Deploy Modal cron jobs for fundamental-ocean.

This is a convenience wrapper around Modal commands that provides:
- Easy deployment of the combined cron job app
- Parallel testing capabilities
- Nice progress output and summaries

Usage:
    uv run fundamental_ocean/migration/modal_cron_jobs/deploy.py --test       # Test run all cron jobs
    uv run fundamental_ocean/migration/modal_cron_jobs/deploy.py --list       # List all available cron jobs
"""

import argparse
import subprocess
import sys
from pathlib import Path


def get_cron_files():
    """Get all *_cron.py files in the current directory."""
    cron_dir = Path(__file__).parent
    return sorted(cron_dir.glob("*_cron.py"))


def test_combined_app(job_name: str = "all"):
    """Test run the combined app with optional job selection."""
    cmd = ["modal", "run", "-m", "fundamental_ocean.migration.modal_cron_jobs"]

    if job_name != "all":
        cmd.extend(["--", "--job", job_name])

    print(
        f"🧪 Testing {'all cron jobs' if job_name == 'all' else f'{job_name} cron job'}...\n"
    )

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        print("✅ Test completed successfully")
        if result.stdout:
            print(result.stdout)
        return True
    except subprocess.CalledProcessError as e:
        print("❌ Test failed")
        print(f"Error: {e.stderr}")
        return False


def list_cron_jobs():
    """List available cron jobs."""
    cron_files = get_cron_files()

    print("Available cron jobs:")
    print("  - langsmith (LangSmith to CloudSQL migration)")
    print("  - shortcut (Shortcut GCS to CloudSQL migration)")
    print("\nActual files:")
    for f in cron_files:
        print(f"  - {f.name}")


def main():
    parser = argparse.ArgumentParser(
        description="Deploy Modal cron jobs for fundamental-ocean",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:  
  # Test all cron jobs
  uv run %(prog)s --test
  
  # Test specific cron job
  uv run %(prog)s --test --job langsmith
  
  # List available jobs
  uv run %(prog)s --list
        """,
    )
    parser.add_argument("--list", action="store_true", help="List available cron jobs")
    parser.add_argument(
        "--test",
        action="store_true",
        help="Test run cron jobs instead of deploying",
    )
    parser.add_argument(
        "--job",
        type=str,
        choices=["langsmith", "shortcut"],
        help="Specific job to test (only used with --test)",
    )
    args = parser.parse_args()

    if args.list:
        list_cron_jobs()
        return

    if args.test:
        # Test mode
        job_to_test = args.job if args.job else "all"
        success = test_combined_app(job_to_test)
        sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
