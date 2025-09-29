#!/usr/bin/env python3
"""
Data validation runner for fundamental-ocean database.
"""

import argparse
import json
from fundamental_ocean.validation.langgraph_validators import (
    validate_all_longcut_traces,
    print_validation_summary,
    validate_single_trace,
)
from fundamental_ocean.cli.config import get_database_url
import psycopg2


def main():
    """Main validation runner."""
    parser = argparse.ArgumentParser(description="Validate database data")
    parser.add_argument("--trace-id", help="Validate a specific trace ID")
    parser.add_argument(
        "--agent", default="longcut", help="Agent name to validate (default: longcut)"
    )
    parser.add_argument("--output", help="Save validation results to JSON file")
    parser.add_argument(
        "--delete-invalid",
        action="store_true",
        help="Delete invalid traces from database (DESTRUCTIVE - use with caution)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be deleted without actually deleting",
    )
    args = parser.parse_args()

    print("🔍 Starting data validation...")

    if args.trace_id:
        # Validate single trace
        print(f"🎯 Validating single trace: {args.trace_id}")

        conn = psycopg2.connect(get_database_url())
        try:
            validations = validate_single_trace(conn, args.trace_id, args.agent)

            print(f"\n📋 Validation Results for {args.trace_id}:")
            all_valid = True
            for validation in validations:
                print(f"  {validation}")
                if not validation.is_valid:
                    all_valid = False

            print(f"\n🎯 Overall: {'✅ VALID' if all_valid else '❌ INVALID'}")

        finally:
            conn.close()

    else:
        # Validate all longcut traces
        print(f"🎯 Validating all {args.agent} traces...")

        if args.delete_invalid and not args.dry_run:
            print(
                "⚠️  WARNING: --delete-invalid will permanently remove invalid traces!"
            )
            response = input("Are you sure you want to continue? (yes/no): ")
            if response.lower() != "yes":
                print("❌ Aborted by user")
                return

        delete_mode = args.delete_invalid and not args.dry_run
        summary = validate_all_longcut_traces(delete_invalid=delete_mode)
        print_validation_summary(summary)

        if args.dry_run and summary["overall_stats"]["invalid_traces"] > 0:
            print(
                f"\n🔍 DRY RUN: Would delete {summary['overall_stats']['invalid_traces']} invalid traces"
            )
            print("Use --delete-invalid to actually delete them")

        # Save results if requested
        if args.output:
            with open(args.output, "w") as f:
                json.dump(summary, f, indent=2, default=str)
            print(f"\n💾 Results saved to {args.output}")


if __name__ == "__main__":
    main()
