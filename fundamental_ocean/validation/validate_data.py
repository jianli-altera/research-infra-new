#!/usr/bin/env python3
"""
Data validation runner for fundamental-ocean database.

uv run python fundamental_ocean/validation/validate_data.py
"""

import argparse
import json
from typing import Dict, Any, Optional
from fundamental_ocean.validation.langgraph_validators import (
    validate_all_longcut_traces,
    print_validation_summary,
    validate_single_trace,
)
from fundamental_ocean.validation.excel_trace_validators import (
    validate_excel_executions,
    print_excel_validation_summary,
    validate_single_excel_trace,
)
from fundamental_ocean.config import get_database_url
import psycopg2


def run_all_validators(
    delete_invalid: bool = False,
    print_results: bool = True,
    connection_string: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Run all validators and return combined results.

    Args:
        delete_invalid: Whether to delete invalid LangGraph traces
        print_results: Whether to print results to console
        connection_string: Database connection string (uses default if not provided)

    Returns:
        Dictionary containing all validation results
    """
    all_summaries = {}

    # Run LangGraph validation
    if print_results:
        print("\n🎯 Validating all longcut LangGraph traces...")

    langgraph_summary = validate_all_longcut_traces(
        connection_string=connection_string, delete_invalid=delete_invalid
    )

    if print_results:
        print_validation_summary(langgraph_summary)

    all_summaries["langgraph"] = langgraph_summary

    # Run Excel validation
    if print_results:
        print("\n🎯 Validating all Excel execution traces...")

    excel_summary = validate_excel_executions(
        connection_string=connection_string, delete_invalid=delete_invalid
    )

    if print_results:
        print_excel_validation_summary(excel_summary)

    all_summaries["excel"] = excel_summary

    return all_summaries


def main():
    """Main validation runner."""
    parser = argparse.ArgumentParser(description="Validate database data")

    # Validation type selection
    parser.add_argument(
        "--validation-type",
        choices=["langgraph", "excel", "all"],
        default="langgraph",
        help="Type of validation to run (default: langgraph)",
    )

    # Common options
    parser.add_argument("--trace-id", help="Validate a specific trace ID")
    parser.add_argument(
        "--agent", default="longcut", help="Agent name to validate (default: longcut)"
    )
    parser.add_argument("--output", help="Save validation results to JSON file")

    # LangGraph validation options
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
            if args.validation_type == "excel":
                validations = validate_single_excel_trace(conn, args.trace_id)
            else:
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
        # Run full validation based on type
        if args.validation_type == "all":
            # Check delete confirmation before running
            if args.delete_invalid and not args.dry_run:
                print(
                    "⚠️  WARNING: --delete-invalid will permanently remove invalid traces!"
                )
                response = input("Are you sure you want to continue? (yes/no): ")
                if response.lower() != "yes":
                    print("❌ Aborted by user")
                    return

            # Use the new function to run all validators
            delete_mode = args.delete_invalid and not args.dry_run
            all_summaries = run_all_validators(delete_invalid=delete_mode)

            if (
                args.dry_run
                and all_summaries["langgraph"]["overall_stats"]["invalid_traces"] > 0
            ):
                print(
                    f"\n🔍 DRY RUN: Would delete {all_summaries['langgraph']['overall_stats']['invalid_traces']} invalid traces"
                )
                print("Use --delete-invalid to actually delete them")

        else:
            # Run individual validators
            all_summaries = {}

            if args.validation_type == "langgraph":
                print(f"\n🎯 Validating all {args.agent} LangGraph traces...")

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
                all_summaries["langgraph"] = summary

                if args.dry_run and summary["overall_stats"]["invalid_traces"] > 0:
                    print(
                        f"\n🔍 DRY RUN: Would delete {summary['overall_stats']['invalid_traces']} invalid traces"
                    )
                    print("Use --delete-invalid to actually delete them")

            elif args.validation_type == "excel":
                print("\n🎯 Validating all Excel execution traces...")
                excel_summary = validate_excel_executions()
                print_excel_validation_summary(excel_summary)
                all_summaries["excel"] = excel_summary

        # Save results if requested
        if args.output:
            with open(args.output, "w") as f:
                json.dump(all_summaries, f, indent=2, default=str)
            print(f"\n💾 Results saved to {args.output}")


if __name__ == "__main__":
    main()
