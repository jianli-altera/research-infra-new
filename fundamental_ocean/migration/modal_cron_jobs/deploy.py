#!/usr/bin/env python3
"""
Deploy all Modal cron jobs for fundamental-ocean.

Usage:
    uv run fundamental_ocean/migration/modal_cron_jobs/deploy.py              # Deploy all cron jobs
    uv run fundamental_ocean/migration/modal_cron_jobs/deploy.py --test       # Test run all cron jobs in parallel
    uv run fundamental_ocean/migration/modal_cron_jobs/deploy.py --test --workers 8  # Test with 8 parallel workers
    uv run fundamental_ocean/migration/modal_cron_jobs/deploy.py --list       # List all available cron jobs
    uv run fundamental_ocean/migration/modal_cron_jobs/deploy.py --job <name> # Deploy specific job
    uv run fundamental_ocean/migration/modal_cron_jobs/deploy.py --job <name> --test  # Test specific job
"""

import argparse
import subprocess
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed


def get_cron_files():
    """Get all *_cron.py files in the current directory."""
    cron_dir = Path(__file__).parent
    return sorted(cron_dir.glob("*_cron.py"))


def deploy_cron_job(file_path: Path):
    """Deploy a single cron job."""
    cmd = ["modal", "deploy", str(file_path)]

    print(f"Deploying {file_path.name}...")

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


def test_cron_job(file_path: Path):
    """Test run a single cron job."""
    cmd = ["modal", "run", str(file_path)]

    print(f"Testing {file_path.name}...")

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        output = f"✅ Success: {file_path.name}"
        if result.stdout:
            output += f"\n{result.stdout}"
        return True, file_path.name, output
    except subprocess.CalledProcessError as e:
        output = f"❌ Failed: {file_path.name}\nError: {e.stderr}"
        return False, file_path.name, output


def test_cron_jobs_parallel(cron_files: list[Path], max_workers: int = 4):
    """Test run multiple cron jobs in parallel."""
    print(
        f"Testing {len(cron_files)} cron jobs in parallel (max {max_workers} workers)...\n"
    )

    successes = 0
    failures = 0
    results = []

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all jobs
        future_to_file = {
            executor.submit(test_cron_job, cron_file): cron_file
            for cron_file in cron_files
        }

        # Process results as they complete
        for future in as_completed(future_to_file):
            success, name, output = future.result()
            results.append((success, name, output))

            if success:
                successes += 1
            else:
                failures += 1

    # Print results in order
    print("\n" + "=" * 60 + "\n")
    for success, name, output in sorted(results, key=lambda x: x[1]):
        print(output)
        print()  # Blank line between jobs

    return successes, failures


def main():
    parser = argparse.ArgumentParser(description="Deploy Modal cron jobs")
    parser.add_argument("--list", action="store_true", help="List available cron jobs")
    parser.add_argument(
        "--job", type=str, help="Deploy only a specific job (filename without .py)"
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="Test run all cron jobs instead of deploying",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Number of parallel workers for testing (default: 4)",
    )
    args = parser.parse_args()

    cron_files = get_cron_files()

    if args.list:
        print("Available cron jobs:")
        for f in cron_files:
            print(f"  - {f.stem}")
        return

    if args.job:
        # Deploy or test specific job
        job_file = Path(__file__).parent / f"{args.job}.py"
        if not job_file.exists():
            print(f"❌ Job file not found: {args.job}.py")
            sys.exit(1)
        if args.test:
            success, _, output = test_cron_job(job_file)
            print(output)
        else:
            success = deploy_cron_job(job_file)
        sys.exit(0 if success else 1)

    # Deploy or test all jobs
    if args.test:
        # Run tests in parallel
        successes, failures = test_cron_jobs_parallel(
            cron_files, max_workers=args.workers
        )
    else:
        # Deploy sequentially (safer for production)
        print("Deploying all cron jobs...\n")
        successes = 0
        failures = 0

        for cron_file in cron_files:
            if deploy_cron_job(cron_file):
                successes += 1
            else:
                failures += 1
            print()  # Blank line between jobs

    print(f"\nSummary: {successes} succeeded, {failures} failed")
    sys.exit(0 if failures == 0 else 1)


if __name__ == "__main__":
    main()
