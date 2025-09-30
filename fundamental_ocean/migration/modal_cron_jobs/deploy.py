#!/usr/bin/env python3
"""
Deploy all Modal cron jobs for fundamental-ocean.

Usage:
    uv run fundamental_ocean/migration/modal_cron_jobs/deploy.py              # Deploy all cron jobs
    uv run fundamental_ocean/migration/modal_cron_jobs/deploy.py --test       # Test all cron jobs locally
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


def deploy_cron_job(file_path: Path, test: bool = False):
    """Deploy or test a single cron job."""
    if test:
        # For testing, run the main entrypoint
        cmd = ["modal", "run", str(file_path)]
    else:
        # For deployment, just deploy the file
        cmd = ["modal", "deploy", str(file_path)]

    print(f"{'Testing' if test else 'Deploying'} {file_path.name}...")

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        print(f"✅ Success: {file_path.name}")
        if result.stdout:
            print(result.stdout)
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Failed: {file_path.name}")
        print(f"Error: {e.stderr}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Deploy Modal cron jobs")
    parser.add_argument(
        "--test", action="store_true", help="Test jobs locally instead of deploying"
    )
    parser.add_argument("--list", action="store_true", help="List available cron jobs")
    parser.add_argument(
        "--job", type=str, help="Deploy only a specific job (filename without .py)"
    )
    args = parser.parse_args()

    cron_files = get_cron_files()

    if args.list:
        print("Available cron jobs:")
        for f in cron_files:
            print(f"  - {f.stem}")
        return

    if args.job:
        # Deploy specific job
        job_file = Path(__file__).parent / f"{args.job}.py"
        if not job_file.exists():
            print(f"❌ Job file not found: {args.job}.py")
            sys.exit(1)
        success = deploy_cron_job(job_file, args.test)
        sys.exit(0 if success else 1)

    # Deploy all jobs
    print(f"{'Testing' if args.test else 'Deploying'} all cron jobs...\n")

    successes = 0
    failures = 0

    for cron_file in cron_files:
        if deploy_cron_job(cron_file, args.test):
            successes += 1
        else:
            failures += 1
        print()  # Blank line between jobs

    print(f"\nSummary: {successes} succeeded, {failures} failed")
    sys.exit(0 if failures == 0 else 1)


if __name__ == "__main__":
    main()
