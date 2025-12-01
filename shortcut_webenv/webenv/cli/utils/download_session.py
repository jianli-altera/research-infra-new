#!/usr/bin/env python3
"""
Download session files from Modal Volume to local machine.

Usage:
    modal run download_session.py --session-id <session_id> [--output-dir ./downloads]
    modal run download_session.py --session-id debug-session-abc123 --output-dir ./my-sessions
"""

from pathlib import Path

import modal

# Volume mount path (kept independent for CLI utility)
VOLUME_MOUNT_PATH = "/tmp/data"

# Modal app and volume configuration
app = modal.App("download-session")
webenv_volume = modal.Volume.from_name("spreadjs_webenv_volume", create_if_missing=True)


@app.function(volumes={VOLUME_MOUNT_PATH: webenv_volume})
def download_session_files(session_id: str) -> dict:
    """
    Single Modal function that lists and downloads all files from a session.

    Args:
        session_id: Session identifier

    Returns:
        Dict with file data: {filename: bytes}
    """
    from pathlib import Path

    session_dir = Path(f"{VOLUME_MOUNT_PATH}/{session_id}")

    if not session_dir.exists():
        raise FileNotFoundError(f"Session directory not found: {session_id}")

    files_data = {}
    for file_path in session_dir.iterdir():
        if file_path.is_file():
            with open(file_path, "rb") as f:
                files_data[file_path.name] = f.read()

    return files_data


@app.local_entrypoint()
def main(
    session_id: str,
    output_dir: str = "./downloads",
):
    """
    Download session files from Modal Volume.

    Args:
        session_id: Session ID to download
        output_dir: Output directory for downloaded files (default: ./downloads)
    """
    output_path = Path(output_dir) / session_id
    output_path.mkdir(parents=True, exist_ok=True)

    print(f"📦 Downloading session: {session_id}")
    print(f"📁 Output directory: {output_path}")

    try:
        # Call the single Modal function that does all the work
        print("\n🚀 Downloading files from Modal...")
        files_data = download_session_files.remote(session_id)

        if not files_data:
            print("⚠️  No files found in session directory")
            return 1

        print(f"📄 Found {len(files_data)} file(s)\n")

        # Save files locally
        success_count = 0
        for filename, file_data in files_data.items():
            try:
                local_file = output_path / filename

                with open(local_file, "wb") as f:
                    f.write(file_data)

                file_size = len(file_data) / 1024 / 1024  # MB
                print(f"   {filename}: ✓ ({file_size:.2f} MB)")
                success_count += 1

            except Exception as e:
                print(f"   {filename}: ✗ Error: {e}")

        print(f"\n✅ Downloaded {success_count}/{len(files_data)} files successfully")
        print(f"📂 Files saved to: {output_path.absolute()}")

        return 0 if success_count == len(files_data) else 1

    except Exception as e:
        print(f"❌ Error: {e}")
        return 1
