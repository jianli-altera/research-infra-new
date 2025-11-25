#!/usr/bin/env python3
"""
Rename programmatically_verifiable_tasks folders to lowercase and suffix init files with folder names.
"""

import os
from pathlib import Path

BASE_DIR = Path(
    "/Users/pwang/Desktop/WORK/shortcut-data/data/sources/programmatically_verifiable_tasks"
)


def main():
    # Get all subdirectories
    folders = [d for d in BASE_DIR.iterdir() if d.is_dir()]

    print(f"Found {len(folders)} folders to process")

    # Step 1: Rename folders to lowercase
    renamed_folders = []
    for folder in folders:
        folder_name = folder.name
        new_name = folder_name.lower()

        if folder_name != new_name:
            new_path = folder.parent / new_name
            print(f"Renaming folder: {folder_name} -> {new_name}")
            folder.rename(new_path)
            renamed_folders.append(new_path)
        else:
            print(f"Folder already lowercase: {folder_name}")
            renamed_folders.append(folder)

    print(f"\nStep 1 complete: Renamed {len(renamed_folders)} folders\n")

    # Step 2: Rename init and golden files with folder suffix
    for folder in renamed_folders:
        folder_name = folder.name

        # Find init files
        init_file = folder / "init.xlsx"
        init_ooxml_file = folder / "init_ooxml.xlsx"

        # Find golden files
        golden_file = folder / "golden.xlsx"
        golden_ooxml_file = folder / "golden_ooxml.xlsx"

        if init_file.exists():
            new_name = f"init_{folder_name}.xlsx"
            new_path = folder / new_name
            print(f"Renaming: {init_file.relative_to(BASE_DIR)} -> {new_name}")
            init_file.rename(new_path)

        if init_ooxml_file.exists():
            new_name = f"init_ooxml_{folder_name}.xlsx"
            new_path = folder / new_name
            print(f"Renaming: {init_ooxml_file.relative_to(BASE_DIR)} -> {new_name}")
            init_ooxml_file.rename(new_path)

        if golden_file.exists():
            new_name = f"golden_{folder_name}.xlsx"
            new_path = folder / new_name
            print(f"Renaming: {golden_file.relative_to(BASE_DIR)} -> {new_name}")
            golden_file.rename(new_path)

        if golden_ooxml_file.exists():
            new_name = f"golden_ooxml_{folder_name}.xlsx"
            new_path = folder / new_name
            print(f"Renaming: {golden_ooxml_file.relative_to(BASE_DIR)} -> {new_name}")
            golden_ooxml_file.rename(new_path)

    print(f"\nStep 2 complete: Renamed init and golden files in {len(renamed_folders)} folders")
    print("All done!")


if __name__ == "__main__":
    main()
