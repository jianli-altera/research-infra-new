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

    # Deploy the cron job (runs daily, deletes sessions older than 10 days)
    modal deploy --env longdev shortcut_webenv/webenv/cli/utils/cleanup_sessions.py
"""

from datetime import datetime, timedelta

import modal

# Volume mount path (kept independent for CLI utility)
VOLUME_MOUNT_PATH = "/tmp/data"

# Modal app and volume configuration
app = modal.App("webenv-cleanup-sessions")
webenv_volume = modal.Volume.from_name("spreadjs_webenv_volume", create_if_missing=True)


@app.function(
    volumes={VOLUME_MOUNT_PATH: webenv_volume},
    timeout=3600,  # 1 hour max for cleanup operations
)
def cleanup_old_sessions_on_volume(
    cutoff_timestamp: str, date_path: str = None, dry_run: bool = True
) -> dict:
    """
    Single Modal function that does all the cleanup work on the volume.

    Uses batch deletion for efficiency:
    1. Finds all date directories older than cutoff
    2. Collects all session IDs from metadata files
    3. Batch deletes session directories
    4. Batch deletes entire date directories (including metadata files)

    Args:
        cutoff_timestamp: ISO format timestamp for cutoff date
        date_path: Optional date path in YYYY/MM/DD format
        dry_run: If True, only report what would be deleted

    Returns:
        Dict with cleanup results
    """
    import shutil
    from pathlib import Path

    cutoff_date = datetime.fromisoformat(cutoff_timestamp)
    print(
        f"🗂️  Modal function started - cutoff_date: {cutoff_date.strftime('%Y-%m-%d %H:%M:%S')}"
    )
    print(f"   date_path: {date_path}, dry_run: {dry_run}")

    root = Path(VOLUME_MOUNT_PATH)
    cutoff_date_only = cutoff_date.date()

    # Collect date directories to delete and session IDs
    date_dirs_to_delete = []  # List of (date_path, day_dir_path)
    session_ids_to_delete = []
    total_metadata_files = 0

    if date_path:
        # Single date path specified
        search_dir = root / date_path
        print(f"🔍 Searching specific date path: {date_path}")
        if search_dir.exists():
            for file in search_dir.glob("*.txt"):
                session_id = file.stem
                session_ids_to_delete.append(session_id)
                total_metadata_files += 1
            if session_ids_to_delete:
                date_dirs_to_delete.append((date_path, search_dir))
            print(f"   ✓ Found {total_metadata_files} session(s)")
        else:
            print(f"   ⚠️  Date path does not exist: {search_dir}")
    else:
        # Scan all date directories
        print(f"🔍 Scanning all dates in: {root}")
        for year_dir in sorted(root.glob("[0-9][0-9][0-9][0-9]")):
            for month_dir in sorted(year_dir.glob("[0-9][0-9]")):
                for day_dir in sorted(month_dir.glob("[0-9][0-9]")):
                    try:
                        dir_date = datetime(
                            int(year_dir.name),
                            int(month_dir.name),
                            int(day_dir.name),
                        ).date()

                        if dir_date >= cutoff_date_only:
                            continue  # Skip recent directories

                        date_str = f"{year_dir.name}/{month_dir.name}/{day_dir.name}"
                        day_files = list(day_dir.glob("*.txt"))

                        if day_files:
                            for file in day_files:
                                session_ids_to_delete.append(file.stem)
                                total_metadata_files += 1
                            date_dirs_to_delete.append((date_str, day_dir))
                            print(f"   Found {len(day_files)} session(s) in {date_str}")

                    except ValueError:
                        print(
                            f"   ⚠️  Invalid date directory: {year_dir.name}/{month_dir.name}/{day_dir.name}"
                        )
                        continue

    print(f"\n📊 Summary:")
    print(f"   Date directories to delete: {len(date_dirs_to_delete)}")
    print(f"   Sessions to delete: {len(session_ids_to_delete)}")

    if not session_ids_to_delete:
        print("\n✨ Nothing to delete")
        return {
            "total_metadata_files": 0,
            "sessions_to_delete": 0,
            "results": [],
        }

    # Phase 1: Batch delete session directories
    print(f"\n🗑️  Phase 1: Deleting {len(session_ids_to_delete)} session directories...")
    total_freed_bytes = 0
    total_files_deleted = 0
    sessions_deleted = 0
    sessions_not_found = 0

    for i, session_id in enumerate(session_ids_to_delete, 1):
        session_dir = root / session_id
        if not session_dir.exists():
            sessions_not_found += 1
            continue

        # Calculate size
        session_size = 0
        file_count = 0
        for file_path in session_dir.iterdir():
            if file_path.is_file():
                session_size += file_path.stat().st_size
                file_count += 1

        if dry_run:
            total_freed_bytes += session_size
            total_files_deleted += file_count
            sessions_deleted += 1
        else:
            shutil.rmtree(session_dir)
            total_freed_bytes += session_size
            total_files_deleted += file_count
            sessions_deleted += 1

        # Progress update every 100 sessions
        if i % 100 == 0:
            print(f"   Progress: {i}/{len(session_ids_to_delete)} sessions processed")

    freed_mb = total_freed_bytes / 1024 / 1024
    print(
        f"   {'Would delete' if dry_run else 'Deleted'}: {sessions_deleted} sessions, "
        f"{total_files_deleted} files, {freed_mb:.2f} MB"
    )
    if sessions_not_found > 0:
        print(f"   Sessions not found (already deleted): {sessions_not_found}")

    # Phase 2: Batch delete date directories (includes metadata files)
    print(f"\n🗑️  Phase 2: Deleting {len(date_dirs_to_delete)} date directories...")
    for date_str, day_dir in date_dirs_to_delete:
        if dry_run:
            print(f"   Would delete: {date_str}/")
        else:
            shutil.rmtree(day_dir)
            print(f"   Deleted: {date_str}/")

            # Clean up empty parent directories (month, year)
            month_dir = day_dir.parent
            if month_dir.exists() and not any(month_dir.iterdir()):
                month_dir.rmdir()
                year_dir = month_dir.parent
                if year_dir.exists() and not any(year_dir.iterdir()):
                    year_dir.rmdir()

    print("\n✅ Modal function completed")
    return {
        "total_metadata_files": total_metadata_files,
        "sessions_to_delete": len(session_ids_to_delete),
        "sessions_deleted": sessions_deleted,
        "sessions_not_found": sessions_not_found,
        "date_dirs_deleted": len(date_dirs_to_delete),
        "total_files_deleted": total_files_deleted,
        "total_freed_bytes": total_freed_bytes,
        "results": [],  # Simplified - no per-session details for efficiency
    }


@app.function(
    volumes={VOLUME_MOUNT_PATH: webenv_volume},
    schedule=modal.Cron("0 3 * * *"),  # Run daily at 3:00 AM UTC
    timeout=3600,  # 1 hour max
)
def cleanup_sessions_cron() -> dict:
    """
    Scheduled cron job to cleanup old sessions.

    Runs daily at 3:00 AM UTC and deletes sessions older than 10 days.
    This is NOT a dry run - it will permanently delete session data.

    Returns:
        Dict with cleanup results
    """
    cutoff_date = datetime.now() - timedelta(days=7)
    print(
        f"🧹 Cron cleanup started (cutoff: {cutoff_date.strftime('%Y-%m-%d %H:%M:%S')})"
    )
    print(f"   Deleting sessions older than 10 days")
    print()

    # Call the cleanup function with dry_run=False
    result = cleanup_old_sessions_on_volume.local(
        cutoff_timestamp=cutoff_date.isoformat(),
        date_path=None,
        dry_run=False,
    )

    # Log summary
    print(f"\n📋 Cron cleanup complete:")
    print(f"   Found {result['total_metadata_files']} metadata file(s)")
    print(f"   Deleted {result.get('sessions_deleted', 0)} session(s)")

    return result


@app.local_entrypoint()
def main(
    days: int = 30,
    date: str = None,
    dry_run: bool = False,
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
        cutoff_timestamp=cutoff_date.isoformat(), date_path=date, dry_run=dry_run
    )

    print(f"\n📋 Results:")
    print(f"   Sessions to delete: {result['sessions_to_delete']}")
    print(f"   Sessions deleted: {result.get('sessions_deleted', 0)}")
    print(f"   Sessions not found: {result.get('sessions_not_found', 0)}")
    print(f"   Date directories deleted: {result.get('date_dirs_deleted', 0)}")

    if result["sessions_to_delete"] == 0:
        print("\n✨ No sessions to delete")
        return

    total_freed_mb = result.get("total_freed_bytes", 0) / 1024 / 1024
    total_files = result.get("total_files_deleted", 0)
    print(
        f"\n{'📊 Would free' if dry_run else '✅ Freed'}: {total_freed_mb:.2f} MB ({total_files} files)"
    )

    if dry_run:
        print("\n💡 Run without --dry-run to actually delete files")
