#!/usr/bin/env python3
"""
Integration test for Modal processing pipeline.

This test verifies:
1. Creating a test manifest
2. Submitting a job to Modal
3. Verifying the job was launched
4. Retrieving logs

Usage:
    uv run python fundamental_ocean/tests/test_modal_integration.py
"""

from pathlib import Path
import sys

from fundamental_ocean.processing.manifest import Manifest, ManifestEntry
from fundamental_ocean.processing.modal_processor import ModalProcessor
from fundamental_ocean.ocean.core.config import OceanConfig


def create_test_manifest():
    """Create a minimal test manifest."""
    print("📝 Creating test manifest...")

    entries = [
        ManifestEntry(
            uri="test://trace/001",
            sha256="a" * 64,
            bytes=100,
            meta={"trace_id": "test_001", "source": "test"},
        ),
        ManifestEntry(
            uri="test://trace/002",
            sha256="b" * 64,
            bytes=200,
            meta={"trace_id": "test_002", "source": "test"},
        ),
    ]

    manifest = Manifest.create(
        entries=entries,
        run_id="test_run_001",
        dataset="test_dataset",
        split="train",
        query="test query",
    )

    # Save to temp file
    temp_dir = Path("/tmp/ocean_test")
    temp_dir.mkdir(exist_ok=True, parents=True)
    manifest_path = temp_dir / "test_manifest.jsonl"
    manifest.save(manifest_path)

    print(f"✅ Created manifest at {manifest_path}")
    print(f"   Entries: {len(entries)}")

    return manifest, str(manifest_path)


def create_test_script():
    """Create a minimal test processing script."""
    print("\n📝 Creating test script...")

    script_content = '''"""
Minimal test processing script for Ocean Modal integration.
"""

def process():
    """Test processing function."""
    import time
    
    print("🚀 Test script started!")
    print(f"   Manifest entries: {len(manifest['entries'])}")
    print(f"   Output URI: {output_uri}")
    
    # Process each entry
    for i, entry in enumerate(manifest["entries"]):
        print(f"   Processing entry {i+1}: {entry['meta']['trace_id']}")
        time.sleep(0.5)  # Simulate work
    
    print("✅ Test script completed!")
    
    return {
        "status": "success",
        "processed_count": len(manifest["entries"]),
        "test": "modal_integration",
    }
'''

    # Save to temp file
    temp_dir = Path("/tmp/ocean_test")
    script_path = temp_dir / "test_script.py"

    with open(script_path, "w") as f:
        f.write(script_content)

    print(f"✅ Created script at {script_path}")

    return str(script_path)


def test_modal_submission():
    """Test submitting a job to Modal."""
    print("\n" + "=" * 70)
    print("🧪 OCEAN MODAL INTEGRATION TEST")
    print("=" * 70)

    # Step 1: Create test data
    manifest, manifest_path = create_test_manifest()
    script_path = create_test_script()

    # Step 2: Initialize processor
    print("\n📝 Initializing Modal processor...")

    # Create minimal config (skip profile for testing)
    config = OceanConfig()
    processor = ModalProcessor(config, profile=None)

    print("✅ Processor initialized")

    # Step 3: Submit job
    print("\n🚀 Submitting job to Modal...")
    print("-" * 70)

    try:
        result = processor.submit(
            manifest=manifest,
            script=script_path,
            output_path="test://output/test_run_001/",
            packages=None,
            resources={"cpu": 1, "mem": "1g", "gpu": 0},
        )

        print("-" * 70)
        print("\n✅ Job submitted!")
        print(f"   Run ID: {result['run_id']}")
        print(f"   Status: {result['status']}")
        print(f"   Function ID: {result.get('function_id', 'N/A')}")

        # Step 4: Check if it's a real submission or mock
        if result["status"] == "mock" or result["status"] == "not_deployed":
            print("\n⚠️  WARNING: Job was NOT actually launched on Modal!")
            print("   This is a mock submission.")
            print("\n📋 To deploy the Modal app:")
            print("   modal deploy fundamental_ocean/processing/modal_app.py")
            print("\n📋 To check deployed apps:")
            print("   modal app list")
            return False
        else:
            print("\n✅ SUCCESS: Job was launched on Modal!")

            # Step 5: Try to get logs
            print("\n📋 Attempting to fetch logs...")
            logs = processor.logs(result["run_id"])
            print(logs)

            return True

    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback

        traceback.print_exc()
        return False


def check_modal_setup():
    """Check if Modal is properly set up."""
    print("\n" + "=" * 70)
    print("🔍 CHECKING MODAL SETUP")
    print("=" * 70)

    # Check 1: Modal SDK installed
    print("\n1️⃣  Checking Modal SDK...")
    try:
        import modal

        print(
            f"   ✅ Modal SDK installed (version: {modal.__version__ if hasattr(modal, '__version__') else 'unknown'})"
        )
    except ImportError:
        print("   ❌ Modal SDK not installed")
        print("   Install with: pip install modal")
        return False

    # Check 2: Modal CLI available
    print("\n2️⃣  Checking Modal CLI...")
    import subprocess

    try:
        result = subprocess.run(
            ["modal", "--version"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            print("   ✅ Modal CLI available")
        else:
            print("   ❌ Modal CLI not working")
            return False
    except FileNotFoundError:
        print("   ❌ Modal CLI not found")
        return False
    except Exception as e:
        print(f"   ❌ Error checking Modal CLI: {e}")
        return False

    # Check 3: List deployed apps
    print("\n3️⃣  Checking deployed Modal apps...")
    try:
        result = subprocess.run(
            ["modal", "app", "list"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0:
            apps = result.stdout
            print("   📋 Deployed apps:")
            if "ocean-data-processor" in apps:
                print("   ✅ ocean-data-processor is deployed!")
                return True
            else:
                print("   ⚠️  ocean-data-processor NOT found")
                print("\n   Deployed apps:")
                for line in apps.split("\n")[:10]:  # Show first 10 lines
                    if line.strip():
                        print(f"      {line}")
                return False
        else:
            print(f"   ❌ Error listing apps: {result.stderr}")
            return False
    except Exception as e:
        print(f"   ❌ Error: {e}")
        return False


if __name__ == "__main__":
    print("\n🧪 Ocean Modal Integration Test Suite\n")

    # First check Modal setup
    setup_ok = check_modal_setup()

    # Then run submission test
    test_ok = test_modal_submission()

    # Summary
    print("\n" + "=" * 70)
    print("📊 TEST SUMMARY")
    print("=" * 70)

    if setup_ok and test_ok:
        print("✅ All tests passed - Modal integration working!")
        sys.exit(0)
    elif setup_ok and not test_ok:
        print("⚠️  Modal is set up but job submission failed")
        print("   Check the error messages above")
        sys.exit(1)
    else:
        print("❌ Modal app is not deployed")
        print("\n📋 Next steps:")
        print(
            "   1. Deploy the app: modal deploy fundamental_ocean/processing/modal_app.py"
        )
        print("   2. Run this test again: python tests/test_modal_integration.py")
        sys.exit(1)
