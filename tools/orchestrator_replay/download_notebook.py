#!/usr/bin/env python3
"""
Download notebooks from Modal volume to local directory

Usage: (assuming you are in the root directory)
    # Download to default ./downloads directory
    uv run rl_env/envs/utils/download_notebook.py Task_3 test_imports_1758820801

    # Download to custom directory
    uv run rl_env/envs/utils/download_notebook.py Task_3 test_imports_1758820801 --download-dir /path/to/custom/dir

    # Show help
    uv run rl_env/envs/utils/download_notebook.py --help

To find available task_id and run_id values, check:
https://modal.com/storage/fairies/main/spreadsheet_orchestrator_agent_volume
"""

import argparse
import os

from rl_env.envs.orchestrator_env.modal_volume import sandbox_volume


def download_notebook(
    task_id: str, run_id: str, local_dir: str = "./downloads"
) -> str:
    notebook_dir = f"{task_id}/{run_id}/notebooks"

    # Create local directory if it doesn't exist
    local_path = os.path.join(local_dir, task_id, run_id, "notebooks")
    os.makedirs(local_path, exist_ok=True)

    # List files in the directory and download each one
    try:
        files = sandbox_volume.listdir(notebook_dir)
        for file_entry in files:
            # Get the actual file path from FileEntry
            file_path = file_entry.path

            # Extract filename from path
            filename = os.path.basename(file_path)

            # Read file content using read_file
            file_data = b""
            for chunk in sandbox_volume.read_file(file_path):
                file_data += chunk

            # Write to local file
            local_file_path = os.path.join(local_path, filename)
            with open(local_file_path, "wb") as f:
                f.write(file_data)

        return local_path
    except Exception as e:
        print(f"Error downloading files: {e}")
        return ""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Download notebooks from Modal volume to local directory"
    )
    parser.add_argument("task_id", help="Task ID to download")
    parser.add_argument("run_id", help="Run ID to download")
    parser.add_argument(
        "--download-dir",
        default="./downloads",
        help="Local directory to download to (default: ./downloads)",
    )

    args = parser.parse_args()

    local_path = download_notebook(args.task_id, args.run_id, args.download_dir)
    print(f"Downloaded notebooks to {local_path}")
