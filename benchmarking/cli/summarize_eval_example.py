#!/usr/bin/env python3
"""
Example usage of the /learning/verify-with-file endpoint.

This endpoint accepts a task_id and output file upload, runs programmatic verification,
and returns the score, summary, and annotated file with visual indicators.
"""

import base64
import sys
from pathlib import Path

import requests

MODAL_API_URL = "https://shortcut-longdev--shortcut-runner-benchmark-api.modal.run"


def verify_with_file(task_id: str, output_file_path: str, save_annotated: bool = True):
    """
    Verify an output file against a task's golden file.

    Args:
        task_id: The task identifier (e.g., "type_1", "Simple_AccDil_Classroom")
        output_file_path: Path to the agent's output Excel file
        save_annotated: Whether to save the annotated file locally

    Returns:
        dict: Response containing score, summary, and annotated file
    """
    endpoint = f"{MODAL_API_URL}/learning/verify-with-file"

    # Check if output file exists
    output_path = Path(output_file_path)
    if not output_path.exists():
        print(f"❌ Error: Output file not found at {output_file_path}")
        return None

    print(f"🔵 Verifying task '{task_id}' with output file: {output_file_path}")

    # Prepare the request
    with open(output_file_path, "rb") as f:
        files = {
            "output_file": (
                output_path.name,
                f,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        }
        data = {"task_id": task_id}

        # Send the request
        response = requests.post(endpoint, files=files, data=data)

    # Check response status
    if response.status_code != 200:
        print(f"❌ Error: Request failed with status {response.status_code}")
        print(f"Response: {response.text}")
        return None

    # Parse response
    result = response.json()

    if not result.get("success"):
        print(f"❌ Verification failed: {result.get('error', 'Unknown error')}")
        return None

    # Display results
    print("\n✅ Verification completed successfully!")
    print(f"📊 Score: {result['score']:.2f}/10.0")
    print(f"🔍 Verification Type: {result['verification_type']}")
    print("\n📝 Summary:")
    print(result["score_summary"])

    # Save annotated file if requested
    if save_annotated and result.get("annotated_file"):
        annotated_data = result["annotated_file"]
        filename = annotated_data["filename"]
        content_base64 = annotated_data["content_base64"]
        size_bytes = annotated_data["size_bytes"]

        # Decode and save
        annotated_bytes = base64.b64decode(content_base64)
        output_dir = output_path.parent
        annotated_path = output_dir / filename

        with open(annotated_path, "wb") as f:
            f.write(annotated_bytes)

        print(f"\n💾 Annotated file saved to: {annotated_path}")
        print(f"   Size: {size_bytes:,} bytes")
        print("   Visual indicators:")
        print("   - Green borders = cells with expected changes")
        print("   - Yellow highlight = incorrect cells (mistakes)")

    # Display share link if available
    if result.get("metadata", {}).get("share_link"):
        print(f"\n🔗 Share link: {result['metadata']['share_link']}")

    return result


if __name__ == "__main__":
    # Example usage - update these defaults or pass as command line arguments
    task_id = "type_1"
    output_file = "/Users/flint/Desktop/shortcut/bg_agent/cli/benchmark_cli/empty_file.xlsx"  # Update this to your actual file path

    result = verify_with_file(task_id, output_file)

    if result:
        print(f"\n✨ Verification complete! Final score: {result['score']:.2f}/10.0")
    else:
        print("\n❌ Verification failed")
        sys.exit(1)
