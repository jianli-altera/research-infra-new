#!/usr/bin/env python3
"""
Convert Parquet files to DataFrame formats for easy exploration.

Loads Parquet files and provides options to:
- Save as CSV
- Save as pickle (preserves types)
- Start interactive IPython session with loaded DataFrame
- Export specific run types

Usage:
    ./parquet_to_df.py <parquet_file> [options]

Examples:
    # Interactive exploration
    ./parquet_to_df.py trace.parquet --interactive

    # Export to CSV
    ./parquet_to_df.py trace.parquet --csv output.csv

    # Export only LLM runs
    ./parquet_to_df.py trace.parquet --run-type llm --csv llm_runs.csv

    # Save as pickle (preserves all data types)
    ./parquet_to_df.py trace.parquet --pickle data.pkl

    # Load multiple files
    ./parquet_to_df.py /path/to/*.parquet --csv combined.csv
"""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd


def parse_json_columns(df, columns=["inputs", "outputs"]):
    """Parse JSON string columns to dictionaries."""
    print(f"Parsing JSON columns: {columns}")
    for col in columns:
        if col in df.columns:
            df[f"parsed_{col}"] = df[col].apply(
                lambda x: json.loads(x) if isinstance(x, str) else x
            )
    return df


def load_parquet_files(paths):
    """Load one or more Parquet files."""
    if isinstance(paths, str):
        paths = [paths]

    dfs = []
    for path in paths:
        path_obj = Path(path)
        if path_obj.is_dir():
            # Load all parquet files in directory
            parquet_files = list(path_obj.rglob("*.parquet"))
            print(f"Found {len(parquet_files)} Parquet files in {path}")
            for f in parquet_files:
                dfs.append(pd.read_parquet(f))
        else:
            # Single file
            print(f"Loading {path}")
            dfs.append(pd.read_parquet(path))

    if len(dfs) == 0:
        raise ValueError("No Parquet files found")

    if len(dfs) == 1:
        return dfs[0]
    else:
        print(f"Combining {len(dfs)} DataFrames...")
        return pd.concat(dfs, ignore_index=True)


def print_dataframe_info(df):
    """Print useful information about the DataFrame."""
    print("\n" + "=" * 80)
    print("DATAFRAME INFO")
    print("=" * 80)

    print(f"\nShape: {df.shape[0]} rows × {df.shape[1]} columns")

    print(f"\nRun types:")
    if "run_type" in df.columns:
        print(df["run_type"].value_counts().to_string())

    print(f"\nColumns:")
    for col in df.columns:
        dtype = df[col].dtype
        null_count = df[col].isna().sum()
        print(f"  {col:30s} {str(dtype):15s} ({null_count} nulls)")

    print(f"\nMemory usage: {df.memory_usage(deep=True).sum() / 1024**2:.2f} MB")


def start_interactive(df):
    """Start interactive IPython session with DataFrame."""
    print("\n" + "=" * 80)
    print("STARTING INTERACTIVE SESSION")
    print("=" * 80)
    print("\nDataFrame is loaded as 'df'")
    print("\nUseful commands:")
    print("  df.head()              - First few rows")
    print("  df.columns             - Column names")
    print("  df['run_type'].value_counts()  - Run type distribution")
    print("  df[df['run_type'] == 'llm']    - Filter to LLM runs")
    print("  df.to_csv('output.csv')        - Export to CSV")
    print("\nParsed columns available:")
    if "parsed_inputs" in df.columns:
        print("  df['parsed_inputs']    - Parsed JSON inputs")
    if "parsed_outputs" in df.columns:
        print("  df['parsed_outputs']   - Parsed JSON outputs")

    print("\nType 'exit()' to quit")
    print("=" * 80 + "\n")

    try:
        # Try IPython first (better experience)
        from IPython import embed

        embed(colors="neutral")
    except ImportError:
        # Fall back to standard Python REPL
        import code

        code.interact(local={"df": df, "pd": pd})


def main():
    parser = argparse.ArgumentParser(
        description="Convert Parquet files to DataFrame formats",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "parquet_files", nargs="+", help="Parquet file(s) or directory to load"
    )
    parser.add_argument(
        "-i",
        "--interactive",
        action="store_true",
        help="Start interactive session with DataFrame",
    )
    parser.add_argument("--csv", help="Export to CSV file")
    parser.add_argument("--pickle", help="Export to pickle file (preserves types)")
    parser.add_argument("--json", help="Export to JSON file")
    parser.add_argument(
        "--run-type", help="Filter to specific run type (llm, chain, tool)"
    )
    parser.add_argument(
        "--parse-json",
        action="store_true",
        default=True,
        help="Parse JSON columns (inputs, outputs) - default: True",
    )
    parser.add_argument(
        "--no-parse",
        action="store_true",
        help="Don't parse JSON columns (faster loading)",
    )
    parser.add_argument(
        "--info", action="store_true", help="Show DataFrame info and exit"
    )

    args = parser.parse_args()

    # Load data
    try:
        df = load_parquet_files(args.parquet_files)
        print(f"Loaded {len(df)} rows")
    except Exception as e:
        print(f"Error loading files: {e}", file=sys.stderr)
        return 1

    # Parse JSON columns
    if args.parse_json and not args.no_parse:
        df = parse_json_columns(df)

    # Filter by run type
    if args.run_type:
        original_len = len(df)
        df = df[df["run_type"] == args.run_type]
        print(f"Filtered to {args.run_type}: {len(df)}/{original_len} rows")

    # Show info
    if args.info:
        print_dataframe_info(df)
        return 0

    # Export to CSV
    if args.csv:
        print(f"\nExporting to CSV: {args.csv}")

        # For CSV, we need to handle nested data
        export_df = df.copy()

        # Convert parsed columns back to JSON strings for CSV
        for col in ["parsed_inputs", "parsed_outputs"]:
            if col in export_df.columns:
                export_df[col] = export_df[col].apply(
                    lambda x: json.dumps(x) if isinstance(x, (dict, list)) else x
                )

        export_df.to_csv(args.csv, index=False)
        print(f"✅ Exported {len(export_df)} rows to {args.csv}")

    # Export to pickle
    if args.pickle:
        print(f"\nExporting to pickle: {args.pickle}")
        df.to_pickle(args.pickle)
        print(f"✅ Exported to {args.pickle}")
        print("   Load with: df = pd.read_pickle('{}')".format(args.pickle))

    # Export to JSON
    if args.json:
        print(f"\nExporting to JSON: {args.json}")

        # Convert to records format
        records = df.to_dict("records")

        with open(args.json, "w") as f:
            json.dump(records, f, indent=2, default=str)

        print(f"✅ Exported {len(records)} rows to {args.json}")

    # Interactive mode
    if args.interactive:
        start_interactive(df)
    elif not any([args.csv, args.pickle, args.json, args.info]):
        # No output specified, show info and suggest interactive mode
        print_dataframe_info(df)
        print("\n" + "=" * 80)
        print("TIP: Use --interactive to explore the data interactively")
        print("     Or specify an output format: --csv, --pickle, or --json")
        print("=" * 80)

    return 0


if __name__ == "__main__":
    exit(main())
