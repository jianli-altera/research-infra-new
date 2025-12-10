#!/usr/bin/env python3
"""
Simple script to fetch and save programmatic scores for a benchmark run.
Usage:
    uv run data-pipeline/cli/benchmark/fetch_programmatic_scores.py benchmark_20251112_071952_6a1abc9b

    # With API key authentication:
    BENCHMARK_API_KEY=your_api_key uv run data-pipeline/cli/benchmark/fetch_programmatic_scores.py benchmark_20251112_071952_6a1abc9b
"""

import json
import os
import sys

import requests


def fetch_programmatic_scores(run_id: str, api_key: str | None = None) -> dict:
    """Fetch programmatic scores for a given benchmark run ID."""
    base_url = (
        "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
    )
    url = f"{base_url}/runs/{run_id}/programmatic-scores"

    headers = {}
    if api_key:
        # Support both JWT tokens (Bearer) and API keys (ApiKey)
        if api_key.startswith("ey"):  # JWT tokens typically start with "ey"
            headers["Authorization"] = f"Bearer {api_key}"
        else:
            headers["Authorization"] = f"ApiKey {api_key}"

    print(f"Fetching programmatic scores for run: {run_id}")
    response = requests.get(url, headers=headers)
    response.raise_for_status()

    return response.json()


def save_scores(run_id: str, data: dict) -> str:
    """Save scores to a JSON file in the benchmark run directory."""
    # Create benchmark_traces directory if it doesn't exist
    base_dir = "benchmark_traces"
    os.makedirs(base_dir, exist_ok=True)

    # Create benchmark-specific directory inside benchmark_traces
    benchmark_dir = os.path.join(base_dir, run_id)
    os.makedirs(benchmark_dir, exist_ok=True)

    # Save programmatic scores in the benchmark directory
    filename = f"programmatic_scores.json"
    filepath = os.path.join(benchmark_dir, filename)

    with open(filepath, "w") as f:
        json.dump(data, f, indent=2)

    return filepath


def main():
    if len(sys.argv) != 2:
        print("Usage: python fetch_programmatic_scores.py <run_id>")
        sys.exit(1)

    run_id = sys.argv[1]
    api_key = os.getenv("BENCHMARK_API_KEY")

    try:
        scores = fetch_programmatic_scores(run_id, api_key)
        filename = save_scores(run_id, scores)
        print(f"✓ Programmatic scores saved to: {filename}")

        # Print a quick summary
        if isinstance(scores, dict):
            print(f"\nSummary: {len(scores)} items in response")

    except requests.exceptions.HTTPError as e:
        print(f"✗ HTTP Error: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"✗ Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
