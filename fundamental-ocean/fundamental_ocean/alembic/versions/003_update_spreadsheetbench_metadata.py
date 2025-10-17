"""update spreadsheetbench metadata

Updates metadata field for all spreadsheetbench tasks in benchmark_test_cases
to include the full task metadata from spreadsheetbench_dataset.json.

Revision ID: 003
Revises: 002
Create Date: 2025-10-17 00:00:00.000000

"""

from typing import Sequence, Union
import json
from pathlib import Path

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text

# revision identifiers, used by Alembic.
revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def load_spreadsheetbench_dataset() -> dict[str, dict]:
    """
    Load SpreadsheetBench dataset from JSON file.
    
    Returns:
        Dict mapping task IDs to task metadata
    """
    # Navigate to the dataset file from the migration directory
    # migrations are in: fundamental-ocean/fundamental_ocean/alembic/versions/
    # dataset is in: benchmarking/programmatic_verification/verifier_definitions/spreadsheetbench_dataset.json
    migration_file = Path(__file__)
    repo_root = migration_file.parent.parent.parent.parent.parent
    dataset_path = (
        repo_root
        / "benchmarking"
        / "programmatic_verification"
        / "verifier_definitions"
        / "spreadsheetbench_dataset.json"
    )
    
    if not dataset_path.exists():
        raise FileNotFoundError(
            f"SpreadsheetBench dataset not found at {dataset_path}. "
            f"Migration cannot proceed without the dataset file."
        )
    
    with open(dataset_path) as f:
        dataset_list = json.load(f)
        # Create lookup dict by task ID
        return {str(task["id"]): task for task in dataset_list}


def upgrade() -> None:
    """
    Update metadata field for all spreadsheetbench tasks with full task metadata.
    """
    # Load the dataset
    try:
        dataset = load_spreadsheetbench_dataset()
        print(f"✅ Loaded {len(dataset)} tasks from spreadsheetbench_dataset.json")
    except FileNotFoundError as e:
        print(f"❌ {e}")
        print("⚠️  Skipping migration - no metadata will be updated")
        return
    
    # Get database connection
    conn = op.get_bind()
    
    # Query all spreadsheetbench tasks
    result = conn.execute(
        text("""
            SELECT task_id, metadata 
            FROM benchmark_test_cases 
            WHERE task_id LIKE 'spreadsheet_bench_%'
        """)
    )
    
    tasks_to_update = []
    for row in result:
        task_id = row[0]
        current_metadata = row[1] if row[1] else {}
        
        # Extract the dataset task ID from the full task ID
        # e.g., "spreadsheet_bench_13-1" -> "13-1"
        dataset_task_id = task_id.replace("spreadsheet_bench_", "")
        
        # Get the task metadata from the dataset
        if dataset_task_id in dataset:
            task_metadata = dataset[dataset_task_id]
            # Merge with existing metadata (preserve any existing fields)
            updated_metadata = {**current_metadata, **task_metadata}
            tasks_to_update.append((task_id, json.dumps(updated_metadata)))
        else:
            print(f"⚠️  No metadata found for task {task_id} (looking for {dataset_task_id})")
    
    # Update tasks in batches
    if tasks_to_update:
        print(f"📝 Updating metadata for {len(tasks_to_update)} spreadsheetbench tasks...")
        
        for task_id, metadata_json in tasks_to_update:
            conn.execute(
                text("""
                    UPDATE benchmark_test_cases 
                    SET metadata = CAST(:metadata AS jsonb),
                        updated_at = NOW()
                    WHERE task_id = :task_id
                """),
                {"task_id": task_id, "metadata": metadata_json}
            )
        
        print(f"✅ Successfully updated metadata for {len(tasks_to_update)} tasks")
    else:
        print("ℹ️  No spreadsheetbench tasks found to update")


def downgrade() -> None:
    """
    Downgrade is intentionally a no-op.
    
    We don't remove the metadata because:
    1. It's additive - we're adding/updating metadata, not destructive
    2. The metadata might have been manually updated
    3. It's safer to keep the data than to try to restore previous state
    """
    print("ℹ️  Downgrade is a no-op - metadata will not be removed")
    pass

