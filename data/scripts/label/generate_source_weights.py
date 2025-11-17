#!/usr/bin/env python3
"""Generate source weights configuration by scanning sources directory."""

import json
from pathlib import Path


def generate_source_weights(sources_dir: Path, include_sources: set[str]) -> dict:
    """Generate source weights structure from sources directory.

    Args:
        sources_dir: Path to sources directory
        include_sources: Set of source names to include

    Returns:
        Dict mapping sources to weights or nested dicts for subdirectories
    """
    weights = {}

    for source_path in sorted(sources_dir.iterdir()):
        # Skip non-directories and non-included sources
        if not source_path.is_dir():
            continue
        if source_path.name not in include_sources:
            continue

        source_name = source_path.name

        # Check if this source has subdirectories
        subdirs = [p for p in source_path.iterdir() if p.is_dir()]

        if subdirs:
            # Nested structure: map each subdirectory to weight
            weights[source_name] = {subdir.name: 1.0 for subdir in sorted(subdirs)}
        else:
            # Flat structure: assign weight directly
            weights[source_name] = 1.0

    return weights


def main():
    """Generate and save source weights configuration."""
    sources_dir = Path("/Users/pwang/Desktop/WORK/shortcut-data/data/sources")
    output_path = Path(__file__).parent / "input" / "source_weights_template.json"

    # Sources to include
    include_sources = {
        "ACRE",
        "big_models",
        "tts_drills",
        "tts_tasks",
        "wsp_accounting",
    }

    print(f"Scanning sources directory: {sources_dir}")
    print(f"Including: {', '.join(sorted(include_sources))}")

    weights = generate_source_weights(sources_dir, include_sources)

    # Save to JSON
    with open(output_path, "w") as f:
        json.dump(weights, f, indent=2)

    print(f"\n✓ Generated source weights: {output_path}")
    print(f"  Total sources: {len(weights)}")

    # Show summary
    nested_sources = [k for k, v in weights.items() if isinstance(v, dict)]
    flat_sources = [k for k, v in weights.items() if not isinstance(v, dict)]

    if nested_sources:
        print(f"\n  Nested sources ({len(nested_sources)}):")
        for source in nested_sources:
            print(f"    - {source}: {len(weights[source])} subdirectories")

    if flat_sources:
        print(f"\n  Flat sources ({len(flat_sources)}):")
        for source in flat_sources:
            print(f"    - {source}")


if __name__ == "__main__":
    main()
