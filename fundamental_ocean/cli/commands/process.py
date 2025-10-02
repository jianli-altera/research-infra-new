"""Process command handlers for Ocean CLI."""

import os
import sys
from typing import Tuple
from urllib.parse import urlparse

from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.processing.manifest import Manifest
from fundamental_ocean.processing.modal_processor import ModalProcessor
from fundamental_ocean.migration.utils.gcs_utils import create_gcs_client
from fundamental_ocean.migration.local.gcs import download_folder_from_gcs
from fundamental_ocean.cli.utils import console, create_table


def parse_gcs_uri(uri: str) -> Tuple[str, str]:
    """Parse a GCS URI into bucket and path components.

    Args:
        uri: GCS URI like gs://bucket/path/to/file

    Returns:
        Tuple of (bucket_name, blob_path)
    """
    parsed = urlparse(uri)
    if parsed.scheme != "gs":
        raise ValueError(f"Not a GCS URI: {uri}")

    bucket = parsed.netloc
    path = parsed.path.lstrip("/")
    return bucket, path


def list_gcs_files(gcs_uri: str) -> Tuple[list, int, int]:
    """List files in a GCS directory with sizes.

    Args:
        gcs_uri: GCS URI like gs://bucket/path/to/dir/

    Returns:
        Tuple of (file_list, file_count, total_size_bytes)
    """
    try:
        client = create_gcs_client()
        bucket_name, prefix = parse_gcs_uri(gcs_uri)
        bucket = client.bucket(bucket_name)

        file_list = []
        file_count = 0
        total_size = 0

        # List all blobs with the prefix
        blobs = bucket.list_blobs(prefix=prefix)

        for blob in blobs:
            # Skip directory markers
            if not blob.name.endswith("/"):
                file_list.append(
                    {
                        "name": blob.name,
                        "size": blob.size,
                        "updated": blob.updated,
                        "uri": f"gs://{bucket_name}/{blob.name}",
                    }
                )
                file_count += 1
                total_size += blob.size or 0

        return file_list, file_count, total_size

    except Exception as e:
        raise Exception(f"Failed to list files: {e}")


def add_process_commands(subparsers):
    """Add 'ocean process' subcommands."""
    process_parser = subparsers.add_parser("process", help="Process data on Modal")
    process_subparsers = process_parser.add_subparsers(
        dest="process_command", help="Processing commands"
    )

    # ocean process submit
    submit_parser = process_subparsers.add_parser(
        "submit", help="Submit processing job"
    )
    submit_parser.add_argument("--manifest", required=True, help="Input manifest path")
    submit_parser.add_argument(
        "--script",
        required=True,
        help="Processing script path (must define a process() function)",
    )
    submit_parser.add_argument(
        "--out",
        help="Output path (ocean:// URI or cloud storage URI). "
        "Defaults to ocean://staging/{dataset}/{split}/processed/{run_id}/",
    )
    submit_parser.add_argument(
        "--packages",
        action="append",
        help="Additional pip packages (e.g., --packages torch==2.0.0 --packages transformers)",
    )
    submit_parser.add_argument(
        "--resources", help="Resources as key=value pairs (cpu=4,mem=8g,gpu=0)"
    )
    submit_parser.add_argument(
        "--env", action="append", help="Environment variable KEY=VALUE"
    )
    submit_parser.add_argument(
        "--env-from", help="File to load environment variables from (.env file)"
    )

    # ocean process list
    list_parser = process_subparsers.add_parser("list", help="List processing runs")
    list_parser.add_argument(
        "--limit", type=int, default=20, help="Maximum runs to show"
    )

    # ocean process status
    status_parser = process_subparsers.add_parser("status", help="Check job status")
    status_parser.add_argument("run_id", help="Processing run ID")

    # ocean process retrieve
    retrieve_parser = process_subparsers.add_parser(
        "retrieve", help="List or download processed data"
    )
    retrieve_parser.add_argument("run_id", help="Processing run ID")
    retrieve_parser.add_argument(
        "--output-dir",
        help="Local directory to download to (defaults to current directory)",
    )
    retrieve_parser.add_argument(
        "--list-only",
        "-l",
        action="store_true",
        help="Only list files without downloading",
    )

    # ocean process logs
    logs_parser = process_subparsers.add_parser(
        "logs", help="View logs for a processing run"
    )
    logs_parser.add_argument("run_id", help="Processing run ID")
    logs_parser.add_argument(
        "--follow",
        "-f",
        action="store_true",
        help="Follow logs in real-time (not implemented yet)",
    )


def handle_process_command(ocean: Ocean, args):
    """Handle 'ocean process' commands."""
    if not args.process_command:
        print("❌ No process command specified", file=sys.stderr)
        sys.exit(1)

    # Import processor
    processor = ModalProcessor(ocean.config, ocean.profile)

    if args.process_command == "submit":
        # Load manifest
        manifest = Manifest.load(args.manifest)

        # Parse resources
        resources = {}
        if args.resources:
            for r in args.resources.split(","):
                k, v = r.split("=")
                resources[k] = v

        # Parse environment
        env_vars = {}
        if args.env:
            for e in args.env:
                k, v = e.split("=", 1)
                env_vars[k] = v

        if args.env_from:
            with open(args.env_from) as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        k, v = line.split("=", 1)
                        env_vars[k] = v

        # Submit job
        result = processor.submit(
            manifest=manifest,
            manifest_path=args.manifest,
            script=args.script,
            output_path=args.out,
            env_vars=env_vars,
        )

        run_id = result["run_id"]

        print(f"✅ Submitted processing job: {run_id}")
        print(f"   Input: {args.manifest} ({len(manifest)} entries)")
        print(f"   Output: {args.out}")
        print(f"   Script: {args.script}")
        print(f"\nMonitor progress with: ocean process status {run_id}")

    elif args.process_command == "list":
        # List runs
        runs = processor.list_runs(limit=args.limit)
        if not runs:
            print("No processing runs found")
            print(
                "\nTip: Submit a job with: ocean process submit --manifest <path> --script <script>"
            )
            return

        table = create_table("📋 Recent Processing Runs")

        # Add columns
        table.add_column("Run ID", style="yellow", overflow="ellipsis", no_wrap=True)
        table.add_column("Status", justify="center")
        table.add_column("Submitted", style="dim")
        table.add_column("Output", style="blue", overflow="fold")

        # Add rows
        for run in runs:
            run_id = run.get("run_id", "")
            status = run.get("status", "unknown")
            submitted = run.get("submitted_at", "")[:19]  # Trim microseconds
            output = run.get("output_path", "")

            # Color code status
            if status == "completed":
                status_display = f"[green]{status}[/green]"
            elif status == "running":
                status_display = f"[yellow]{status}[/yellow]"
            elif status == "failed":
                status_display = f"[red]{status}[/red]"
            else:
                status_display = status

            table.add_row(run_id, status_display, submitted, output)

        console.print(table)
        console.print(f"\n📊 Showing {len(runs)} most recent runs")
        console.print("\n[dim]To check status:[/dim] ocean process status <run_id>")

    elif args.process_command == "status":
        # Check job status
        status = processor.get_job_status(args.run_id)

        if "error" in status:
            print(f"❌ {status['error']}")
            return

        print(f"\n📊 Job Status: {args.run_id}\n")
        print(f"Status:       {status.get('status', 'unknown')}")
        print(f"Submitted:    {status.get('submitted_at', 'N/A')}")
        print(f"Script:       {status.get('script', 'N/A')}")
        print(f"Dataset Size: {status.get('dataset_size', 'N/A')} entries")
        print(f"Output Path:  {status.get('output_path', 'N/A')}")

        if status.get("status") == "completed":
            print("\n✅ Job completed successfully!")
            print(
                f"Use 'ocean process retrieve {args.run_id}' to download processed data"
            )
        elif status.get("status") == "failed":
            print(f"\n❌ Job failed: {status.get('error', 'Unknown error')}")
        elif status.get("status") == "running":
            print("\n⏳ Job is still running...")
            print("Check logs on the modal dashboard under ocean-data-processor")

    elif args.process_command == "retrieve":
        # Retrieve/download processed data

        jobs = processor._load_jobs()

        if args.run_id not in jobs:
            print(f"❌ Job {args.run_id} not found")
            sys.exit(1)

        job = jobs[args.run_id]
        status = job.get("status", "unknown")

        if status != "completed":
            print(f"⚠️  Job status is '{status}'. Output may not be ready yet.")
            print(f"Check status with: ocean process status {args.run_id}")
            sys.exit(1)

        output_uri = job.get("output_uri")
        if not output_uri:
            print("❌ No output URI found for this job")
            sys.exit(1)

        # Ensure output_uri ends with a slash for proper directory copying
        if not output_uri.endswith("/"):
            output_uri += "/"

        # Determine output directory
        output_dir = args.output_dir or f"./{args.run_id}"

        # If list-only, just list files and exit
        if args.list_only:
            print(f"📋 Listing files for {args.run_id}")
            print(f"   Source: {output_uri}")
            print("\n" + "=" * 80 + "\n")

            try:
                file_list, file_count, total_size = list_gcs_files(output_uri)

                # Display files with formatting similar to gcloud output
                if file_list:
                    print(f"{'Size (bytes)':<15} {'Last Modified':<25} {'Path'}")
                    print("-" * 80)
                    for file_info in file_list:
                        # Format the path to show relative to the output directory
                        bucket_name, prefix = parse_gcs_uri(output_uri)
                        relative_path = file_info["name"][len(prefix) :].lstrip("/")
                        modified = (
                            file_info["updated"].strftime("%Y-%m-%d %H:%M:%S")
                            if file_info["updated"]
                            else "Unknown"
                        )
                        print(f"{file_info['size']:<15} {modified:<25} {relative_path}")

                # Show summary
                size_mb = total_size / (1024 * 1024)
                print(f"\n📊 Summary: {file_count} files, total size: {size_mb:.2f} MB")
                print("\n💡 To download these files, run:")
                print(f"   ocean process retrieve {args.run_id}")

            except Exception as e:
                print(f"❌ Error listing files: {e}")
                sys.exit(1)

            # Exit after listing
            sys.exit(0)

        # For download operations
        print(f"📥 Processing data from {args.run_id}")
        print(f"   Source: {output_uri}")
        print(f"   Destination: {output_dir}")

        # List files first
        print("\n📋 Listing files...")
        try:
            file_list, file_count, total_size = list_gcs_files(output_uri)

            # Display first few files as preview
            if file_list:
                print(f"{'Size (bytes)':<15} {'Last Modified':<25} {'Path'}")
                print("-" * 80)

                # Show up to 10 files
                for i, file_info in enumerate(file_list[:10]):
                    bucket_name, prefix = parse_gcs_uri(output_uri)
                    relative_path = file_info["name"][len(prefix) :].lstrip("/")
                    modified = (
                        file_info["updated"].strftime("%Y-%m-%d %H:%M:%S")
                        if file_info["updated"]
                        else "Unknown"
                    )
                    print(f"{file_info['size']:<15} {modified:<25} {relative_path}")

                if len(file_list) > 10:
                    print(f"... and {len(file_list) - 10} more files")

            # Show summary
            size_mb = total_size / (1024 * 1024)
            print(f"\n📊 Found {file_count} files, total size: {size_mb:.2f} MB")

        except Exception as e:
            print(f"❌ Error listing files: {e}")
            sys.exit(1)

        # Confirm download
        response = input("\n🤔 Proceed with download? [y/N]: ")
        if response.lower() != "y":
            print("❌ Download cancelled")
            sys.exit(0)

        # Create output directory if it doesn't exist
        os.makedirs(output_dir, exist_ok=True)

        # Download the files
        print(f"\n⏳ Downloading files to {output_dir}...")
        try:
            # Parse the GCS URI to get bucket and prefix
            bucket_name, prefix = parse_gcs_uri(output_uri)

            # Use the existing download_folder_from_gcs function
            download_folder_from_gcs(
                bucket_name=bucket_name,
                folder_prefix=prefix,
                local_destination=output_dir,
            )

            print(f"\n✅ Successfully downloaded processed data to {output_dir}")
            print("\n📁 Contents:")
            print(f"   Run: ls -la {output_dir}")

        except Exception as e:
            print(f"❌ Error during download: {e}")
            sys.exit(1)

    elif args.process_command == "logs":
        # View logs for a processing run
        print(f"📋 Fetching logs for run: {args.run_id}\n")

        # Get logs using the processor
        logs = processor.logs(args.run_id, follow=args.follow)

        # Print the logs
        print(logs)

        if args.follow:
            print("\n⚠️  Note: Real-time log following is not implemented yet")
