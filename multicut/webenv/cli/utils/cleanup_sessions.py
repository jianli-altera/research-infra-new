#!/usr/bin/env python3
"""
Cleanup old sessions from Modal Volume using metadata files.

Usage:
    # List sessions older than 7 days
    modal run cleanup_sessions.py --days 7 --dry-run

    # Delete sessions older than 30 days
    modal run cleanup_sessions.py --days 30

    # Delete specific date
    modal run cleanup_sessions.py --date 2025/10/23
"""

import modal
from datetime import datetime, timedelta

# Volume mount path (kept independent for CLI utility)
VOLUME_MOUNT_PATH = "/data"

# Modal app and volume configuration
app = modal.App("cleanup-sessions")
webenv_volume = modal.Volume.from_name("spreadjs_webenv_volume", create_if_missing=True)


@app.function(volumes={VOLUME_MOUNT_PATH: webenv_volume})
def cleanup_old_sessions_on_volume(cutoff_timestamp: str, date_path: str = None, dry_run: bool = True) -> dict:
    """
    Single Modal function that does all the cleanup work on the volume.

    Args:
        cutoff_timestamp: ISO format timestamp for cutoff date
        date_path: Optional date path in YYYY/MM/DD format
        dry_run: If True, only report what would be deleted

    Returns:
        Dict with cleanup results
    """
    from pathlib import Path
    import json
    import shutil

    cutoff_date = datetime.fromisoformat(cutoff_timestamp)

    # Helper function to list metadata files (runs on Modal, not a separate function)
    def list_metadata_files():
        metadata_files = []
        if date_path:
            search_dir = Path(f"{VOLUME_MOUNT_PATH}/{date_path}")
            if search_dir.exists():
                for file in search_dir.glob("*.txt"):
                    metadata_files.append((date_path, file.name))
        else:
            root = Path(VOLUME_MOUNT_PATH)
            for year_dir in root.glob("[0-9][0-9][0-9][0-9]"):
                for month_dir in year_dir.glob("[0-9][0-9]"):
                    for day_dir in month_dir.glob("[0-9][0-9]"):
                        date_str = f"{year_dir.name}/{month_dir.name}/{day_dir.name}"
                        for file in day_dir.glob("*.txt"):
                            metadata_files.append((date_str, file.name))
        return metadata_files

    # Helper to parse metadata (runs on Modal, not a separate function)
    def parse_metadata(date_path, filename):
        metadata_file = Path(f"{VOLUME_MOUNT_PATH}/{date_path}/{filename}")
        with open(metadata_file, "r") as f:
            return json.load(f)

    # Helper to delete session data (runs on Modal, not a separate function)
    def delete_session(session_id):
        session_dir = Path(f"{VOLUME_MOUNT_PATH}/{session_id}")
        if not session_dir.exists():
            return {"status": "not_found", "deleted_files": 0, "freed_bytes": 0}

        # Calculate size
        total_size = 0
        file_count = 0
        for file_path in session_dir.iterdir():
            if file_path.is_file():
                total_size += file_path.stat().st_size
                file_count += 1

        if dry_run:
            return {"status": "dry_run", "deleted_files": file_count, "freed_bytes": total_size}

        # Actually delete
        shutil.rmtree(session_dir)
        return {"status": "deleted", "deleted_files": file_count, "freed_bytes": total_size}

    # Helper to delete metadata file (runs on Modal, not a separate function)
    def delete_metadata(date_path, filename):
        metadata_file = Path(f"{VOLUME_MOUNT_PATH}/{date_path}/{filename}")
        if metadata_file.exists() and not dry_run:
            metadata_file.unlink()
            return True
        return False

    # Main workflow - all runs in this single Modal function
    metadata_files = list_metadata_files()

    sessions_to_delete = []
    for date_p, filename in metadata_files:
        session_id = filename.replace(".txt", "")

        try:
            metadata = parse_metadata(date_p, filename)

            # Get created_at from metadata, fallback to date_path
            created_at_str = metadata.get("created_at")
            if created_at_str:
                created_at = datetime.fromisoformat(created_at_str)
            else:
                year, month, day = date_p.split("/")
                created_at = datetime(int(year), int(month), int(day))

            if created_at < cutoff_date:
                sessions_to_delete.append({
                    "session_id": session_id,
                    "date_path": date_p,
                    "filename": filename,
                    "created_at": created_at.isoformat(),
                    "metadata": metadata
                })
        except Exception as e:
            print(f"Error processing {date_p}/{filename}: {e}")

    # Delete sessions
    results = []
    for session_info in sessions_to_delete:
        delete_result = delete_session(session_info["session_id"])
        delete_metadata(session_info["date_path"], session_info["filename"])
        results.append({
            **session_info,
            "delete_result": delete_result
        })

    return {
        "total_metadata_files": len(metadata_files),
        "sessions_to_delete": len(sessions_to_delete),
        "results": results
    }


@app.local_entrypoint()
def main(
    days: int = 30,
    date: str = None,
    dry_run: bool = True,
):
    """
    Cleanup old sessions from Modal Volume.

    Args:
        days: Delete sessions older than this many days (default: 30)
        date: Specific date to clean in YYYY/MM/DD format
        dry_run: Preview what would be deleted without actually deleting (default: True)
    """
    cutoff_date = datetime.now() - timedelta(days=days)

    print(f"🧹 Cleanup sessions (cutoff: {cutoff_date.strftime('%Y-%m-%d %H:%M:%S')})")
    print(f"   Settings: days={days}, date={date}, dry_run={dry_run}")
    if dry_run:
        print("   🔍 DRY RUN MODE - No files will be deleted")
    else:
        print("   ⚠️  LIVE MODE - Files will be permanently deleted!")
    print()

    # Call the single Modal function that does all the work
    print("🚀 Running cleanup on Modal...")
    result = cleanup_old_sessions_on_volume.remote(
        cutoff_timestamp=cutoff_date.isoformat(),
        date_path=date,
        dry_run=dry_run
    )

    print(f"\n📋 Found {result['total_metadata_files']} metadata file(s)")
    print(f"🗑️  Found {result['sessions_to_delete']} session(s) to delete\n")

    if result['sessions_to_delete'] == 0:
        print("✨ No sessions to delete")
        return

    # Print results
    total_freed = 0
    total_files = 0

    for session_result in result['results']:
        session_id = session_result["session_id"]
        created_at = datetime.fromisoformat(session_result["created_at"])
        delete_result = session_result["delete_result"]

        print(f"   {session_id} (created {created_at.date()})")

        if delete_result["status"] != "not_found":
            freed_mb = delete_result["freed_bytes"] / 1024 / 1024
            print(f"      - {delete_result['deleted_files']} files, {freed_mb:.2f} MB")
            total_freed += delete_result["freed_bytes"]
            total_files += delete_result["deleted_files"]

        print(f"      - Metadata file: {session_result['date_path']}/{session_result['filename']}")
        print()

    total_freed_mb = total_freed / 1024 / 1024
    print(f"{'📊 Would free' if dry_run else '✅ Freed'}: {total_freed_mb:.2f} MB ({total_files} files)")

    if dry_run:
        print("\n💡 Run without --dry-run to actually delete files")
