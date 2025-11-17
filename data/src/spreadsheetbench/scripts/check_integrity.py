"""Check integrity of SSB verified dataset.

Each directory should contain:
- Exactly 1 .txt file
- Exactly 1 file matching *init*.xlsx
- Exactly 1 file matching *golden*.xlsx
"""

import csv
from pathlib import Path


def check_directory_integrity(dir_path: Path) -> dict[str, any]:
    """Check if a directory meets the integrity requirements.

    Args:
        dir_path: Path to the directory to check

    Returns:
        Dict with 'valid' bool and 'issues' list
    """
    issues = []

    # Get all files (excluding hidden files like .DS_Store)
    all_files = [f for f in dir_path.iterdir() if f.is_file() and not f.name.startswith(".")]

    # Check for .txt files
    txt_files = [f for f in all_files if f.suffix == ".txt"]
    if len(txt_files) != 1:
        issues.append(
            f"Expected 1 .txt file, found {len(txt_files)}: {[f.name for f in txt_files]}"
        )

    # Check for *init*.xlsx files
    init_files = [f for f in all_files if "init" in f.name.lower() and f.suffix == ".xlsx"]
    if len(init_files) != 1:
        issues.append(
            f"Expected 1 *init*.xlsx file, found {len(init_files)}: {[f.name for f in init_files]}"
        )

    # Check for *golden*.xlsx files (excluding ooxml files)
    golden_files = [
        f
        for f in all_files
        if "golden" in f.name.lower() and "ooxml" not in f.name.lower() and f.suffix == ".xlsx"
    ]
    if len(golden_files) != 1:
        issues.append(
            f"Expected 1 *golden*.xlsx file, found {len(golden_files)}: {[f.name for f in golden_files]}"
        )

    return {
        "valid": len(issues) == 0,
        "issues": issues,
        "txt_count": len(txt_files),
        "init_count": len(init_files),
        "golden_count": len(golden_files),
        "txt_files": [f.name for f in txt_files],
        "init_files": [f.name for f in init_files],
        "golden_files": [f.name for f in golden_files],
    }


def cleanup_temp_files(base_path: Path) -> int:
    """Delete Excel temp files (~$*.xlsx) from all subdirectories.

    Args:
        base_path: Path to the ssb_verified directory

    Returns:
        Number of temp files deleted
    """
    subdirs = [d for d in base_path.iterdir() if d.is_dir()]
    deleted_count = 0

    for subdir in subdirs:
        # Find all Excel temp files (start with ~$)
        temp_files = [
            f
            for f in subdir.iterdir()
            if f.is_file() and f.name.startswith("~$") and f.suffix == ".xlsx"
        ]

        for temp_file in temp_files:
            print(f"Deleting: {subdir.name}/{temp_file.name}")
            temp_file.unlink()
            deleted_count += 1

    return deleted_count


def check_ssb_verified_integrity(base_path: Path, output_csv: Path) -> None:
    """Check integrity of all directories in ssb_verified.

    Args:
        base_path: Path to the ssb_verified directory
        output_csv: Path to output CSV file for violations
    """
    # Get all subdirectories
    subdirs = [d for d in base_path.iterdir() if d.is_dir()]

    print(f"Checking {len(subdirs)} directories...")

    violations = []
    valid_count = 0

    for subdir in sorted(subdirs):
        result = check_directory_integrity(subdir)

        if result["valid"]:
            valid_count += 1
        else:
            violations.append(
                {
                    "directory": subdir.name,
                    "txt_count": result["txt_count"],
                    "init_count": result["init_count"],
                    "golden_count": result["golden_count"],
                    "txt_files": "; ".join(result["txt_files"]),
                    "init_files": "; ".join(result["init_files"]),
                    "golden_files": "; ".join(result["golden_files"]),
                    "issues": " | ".join(result["issues"]),
                }
            )

    # Write violations to CSV
    if violations:
        with open(output_csv, "w", newline="") as csvfile:
            fieldnames = [
                "directory",
                "txt_count",
                "init_count",
                "golden_count",
                "txt_files",
                "init_files",
                "golden_files",
                "issues",
            ]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            writer.writeheader()
            for violation in violations:
                writer.writerow(violation)

        print(f"\n✗ Found {len(violations)} directories with integrity issues")
        print(f"✓ {valid_count} directories are valid")
        print(f"\nViolations written to: {output_csv}")
    else:
        print(f"\n✓ All {valid_count} directories are valid!")
        print("No violations found. CSV not created.")


if __name__ == "__main__":
    # Default paths
    base_path = Path(
        "//Users/alteratest/Desktop/REPOS/shortcut-data-pipeline/data/sources/ssb_verified_v2"
    )
    output_csv = Path(__file__).parent.parent.parent / "ssb_verified_integrity_violations.csv"

    if not base_path.exists():
        print(f"Error: Directory not found: {base_path}")
        exit(1)

    # Clean up Excel temp files first
    print("Cleaning up Excel temp files (~$*.xlsx)...")
    deleted_count = cleanup_temp_files(base_path)
    print(f"Deleted {deleted_count} temp files\n")

    # Run integrity check
    check_ssb_verified_integrity(base_path, output_csv)
