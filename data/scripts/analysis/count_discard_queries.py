#!/usr/bin/env python3
"""Count folders with query.txt files containing DISCARD."""

from pathlib import Path


def count_discard_queries(base_path: str) -> tuple[int, list[str]]:
    """
    Count folders containing query.txt files with 'DISCARD' (case-insensitive).

    Args:
        base_path: Path to the directory containing folders with query.txt files

    Returns:
        Tuple of (count, list of folder names with DISCARD)
    """
    base = Path(base_path)
    discard_folders = []

    for folder in base.iterdir():
        if not folder.is_dir():
            continue

        query_file = folder / "query.txt"
        if query_file.exists():
            content = query_file.read_text().strip()
            if "discard" in content.lower():
                discard_folders.append(folder.name)

    return len(discard_folders), discard_folders


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python count_discard_queries.py <base_path>")
        print("Example: python count_discard_queries.py data/good_runs/run_name/step2_refinement")
        sys.exit(1)

    base_path = sys.argv[1]

    count, folders = count_discard_queries(base_path)

    print(f"Total folders with DISCARD in query.txt: {count}")
    print("\nFolders:")
    for folder in sorted(folders):
        print(f"  - {folder}")
