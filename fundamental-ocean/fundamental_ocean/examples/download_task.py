"""
Download task files for a given task ID.

uv run python fundamental_ocean/examples/download_task.py

You can do this through the CLI as well:

ocean db tasks --task-id BIWS_ModelTabOnly_MergerModel --download-files --output-dir ./task_files/
"""

from fundamental_ocean import Ocean

if __name__ == "__main__":
    with Ocean() as ocean:
        tasks = ocean.tasks.query(
            task_id="BIWS_ModelTabOnly_MergerModel",
            download_files=True,
            output_dir="./task_files/",
        )
