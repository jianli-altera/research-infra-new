#!/usr/bin/env python3
"""
Standalone script to consolidate and upload FSDP checkpoints to GCS.
"""
import sys
import os
import subprocess
import threading
import re
from pathlib import Path
from google.cloud import storage
def consolidate_fsdp_checkpoint(checkpoint_path: str, target_consolidated_dir: str = None) -> str:
    """Consolidate FSDP checkpoint to HuggingFace format."""
    checkpoint_path = Path(checkpoint_path).absolute()
    # Use specified target directory or create default one
    if target_consolidated_dir:
        consolidated_dir = Path(target_consolidated_dir).absolute()
    else:
        consolidated_dir = checkpoint_path.parent / f"{checkpoint_path.name}_consolidated"
    # Check if already consolidated
    if consolidated_dir.exists():
        # Check if it has actual model files
        model_files = list(consolidated_dir.glob("*.safetensors")) + list(consolidated_dir.glob("*.bin"))
        if model_files:
            print(f"✓ Checkpoint already consolidated (found model files in {consolidated_dir})")
            return str(consolidated_dir)
    print("Detected FSDP checkpoint format. Starting consolidation...")
    # Create the consolidated directory
    consolidated_dir.mkdir(exist_ok=True)
    # Run the FSDP model merger
    cmd = [
        sys.executable, "-m", "verl.model_merger", "merge",
        "--backend", "fsdp",
        "--local_dir", str(checkpoint_path),
        "--target_dir", str(consolidated_dir)
    ]
    print("Consolidating FSDP checkpoint to HuggingFace format...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"✗ FSDP consolidation failed: {result.stderr}")
        raise Exception(f"FSDP consolidation failed: {result.stderr}")
    print(f"✓ FSDP checkpoint consolidated to: {consolidated_dir}")
    return str(consolidated_dir)
def upload_consolidated_checkpoint_to_gcs(consolidated_dir: Path, gcs_bucket: str, gcs_path: str, checkpoint_name: str) -> bool:
    """Upload consolidated checkpoint directly to GCS."""
    try:
        # Initialize the GCS client
        client = storage.Client()
        bucket = client.bucket(gcs_bucket)
        # Get all files in the consolidated directory recursively
        files_to_upload = list(consolidated_dir.rglob("*"))
        files_to_upload = [f for f in files_to_upload if f.is_file()]
        print(f"[GCS_UPLOAD] Uploading {len(files_to_upload)} files from {consolidated_dir} to gs://{gcs_bucket}/{gcs_path}/{checkpoint_name}/")
        uploaded_count = 0
        for file_path in files_to_upload:
            # Calculate relative path from consolidated_dir
            relative_path = file_path.relative_to(consolidated_dir)
            # Create the GCS blob path
            blob_path = f"{gcs_path}/{checkpoint_name}/{relative_path}".replace("\\", "/")
            # Upload the file
            blob = bucket.blob(blob_path)
            try:
                blob.upload_from_filename(str(file_path))
                uploaded_count += 1
                if uploaded_count % 10 == 0:  # Progress update every 10 files
                    print(f"[GCS_UPLOAD] Uploaded {uploaded_count}/{len(files_to_upload)} files...")
            except Exception as e:
                print(f"[GCS_UPLOAD] Failed to upload {file_path}: {str(e)}")
                return False
        print(f"[GCS_UPLOAD] ✓ Successfully uploaded {uploaded_count} files to gs://{gcs_bucket}/{gcs_path}/{checkpoint_name}/")
        return True
    except Exception as e:
        print(f"[GCS_UPLOAD] ✗ GCS upload failed: {str(e)}")
        return False
def consolidate_and_upload_checkpoint_thread(checkpoint_path: str, gcs_bucket: str, gcs_path: str, target_consolidated_dir: str = None, cleanup_temp: bool = True):
    """
    Thread function to consolidate FSDP checkpoint and upload to GCS.
    This runs in a separate thread to avoid blocking the main training process.
    """
    thread_name = threading.current_thread().name
    checkpoint_name = Path(checkpoint_path).name
    try:
        print(f"[{thread_name}] Starting consolidation and upload for checkpoint: {checkpoint_name}")
        # Consolidate the checkpoint
        print(f"[{thread_name}] Consolidating FSDP checkpoint: {checkpoint_path}")
        if target_consolidated_dir:
            print(f"[{thread_name}] Target consolidated directory: {target_consolidated_dir}")
        consolidated_path = consolidate_fsdp_checkpoint(checkpoint_path, target_consolidated_dir)
        consolidated_dir = Path(consolidated_path)
        print(f"[{thread_name}] ✓ Consolidation completed: {consolidated_path}")
        # Upload to GCS
        print(f"[{thread_name}] Starting GCS upload for: {checkpoint_name}")
        success = upload_consolidated_checkpoint_to_gcs(
            consolidated_dir,
            gcs_bucket,
            gcs_path,
            checkpoint_name
        )
        if success:
            print(f"[{thread_name}] ✓ Successfully uploaded checkpoint: {checkpoint_name}")
        else:
            print(f"[{thread_name}] ✗ Failed to upload checkpoint: {checkpoint_name}")
        # Clean up temporary consolidated directory if requested
        if cleanup_temp and consolidated_dir.name.endswith("_consolidated"):
            print(f"[{thread_name}] Cleaning up temporary directory: {consolidated_dir}")
            import shutil
            shutil.rmtree(consolidated_dir)
            print(f"[{thread_name}] ✓ Temporary directory cleaned up")
        print(f"[{thread_name}] ✓ Thread completed successfully for checkpoint: {checkpoint_name}")
    except Exception as e:
        print(f"[{thread_name}] ✗ Thread failed for checkpoint {checkpoint_name}: {str(e)}")
        import traceback
        print(f"[{thread_name}] Traceback:\n{traceback.format_exc()}")
def main():
    """Main function to run the checkpoint consolidation and upload."""
    # Configuration for your specific checkpoint
    checkpoint_path = "/home/tianhangzhu/output_new/leadermodellongcut05b_sft22k-lr-2e-4-trainbatch-128-firstuserpriorityv1/global_step_32"
    target_consolidated_dir = "/home/tianhangzhu/output_new/leadermodellongcut05b_sft22k-lr-2e-4-trainbatch-128-firstuserpriorityv1/global_step_32_consolidated"
    gcs_bucket = "training-tianhang"
    gcs_path = "home/tianhangzhu/output_new/leadermodellongcut05b_sft22k-lr-2e-4-trainbatch-128-firstuserpriorityv1"
    print(f"[CHECKPOINT] Starting consolidation and GCS upload")
    print(f"[CHECKPOINT] Source: {checkpoint_path}")
    print(f"[CHECKPOINT] Target consolidated: {target_consolidated_dir}")
    print(f"[CHECKPOINT] GCS path: gs://{gcs_bucket}/{gcs_path}/global_step_32")
    # Run the consolidation and upload directly (not in a thread for this standalone script)
    consolidate_and_upload_checkpoint_thread(
        checkpoint_path=checkpoint_path,
        gcs_bucket=gcs_bucket,
        gcs_path=gcs_path,
        target_consolidated_dir=target_consolidated_dir,
        cleanup_temp=False  # Don't clean up since we want to keep it in the specified location
    )
if __name__ == "__main__":
    main()