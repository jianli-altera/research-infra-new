#!/usr/bin/env python3
"""
Test script for the Ocean CLI commands.

uv run python fundamental_ocean/tests/test_cli.py
"""

import subprocess
import json
import sys


def run_command(cmd: str) -> tuple[int, str, str]:
    """Run a CLI command and return exit code, stdout, stderr."""
    result = subprocess.run(
        cmd,
        shell=True,
        capture_output=True,
        text=True,
    )
    return result.returncode, result.stdout, result.stderr


def test_cli():
    """Test the CLI interface."""

    print("=" * 60)
    print("Testing Ocean CLI")
    print("=" * 60)

    tests_passed = 0
    tests_failed = 0

    # Test 1: Help commands
    print("\n1. Testing help commands...")
    tests = [
        "ocean --help",
        "ocean db --help",
        "ocean db executions --help",
        "ocean select --help",
        "ocean list --help",
        "ocean process --help",
    ]
    for test in tests:
        code, stdout, stderr = run_command(test)
        if code == 0 and "Usage:" in stdout:
            print(f"✓ {test}")
            tests_passed += 1
        else:
            print(f"❌ {test} failed")
            tests_failed += 1

    # Test 2: Query commands (basic syntax check)
    print("\n2. Testing query commands...")

    # Query benchmark runs (fast alternative to executions query)
    code, stdout, stderr = run_command(
        "ocean db benchmark-runs --limit 1 --format json"
    )
    if code == 0:
        try:
            data = json.loads(stdout)
            if isinstance(data, list):
                print(
                    f"✓ ocean db benchmark-runs --format json works: {len(data)} results"
                )
                tests_passed += 1
            else:
                print("❌ ocean db benchmark-runs returned non-list JSON")
                tests_failed += 1
        except json.JSONDecodeError:
            print("❌ ocean db benchmark-runs returned invalid JSON")
            tests_failed += 1
    else:
        print(f"❌ ocean db benchmark-runs failed (code={code})")
        tests_failed += 1

    # Query tasks
    code, stdout, stderr = run_command("ocean db tasks --limit 1 --format json")
    if code == 0:
        try:
            data = json.loads(stdout)
            if isinstance(data, list):
                print(f"✓ ocean tasks --format json works: {len(data)} results")
                tests_passed += 1
            else:
                print("❌ ocean tasks returned non-list JSON")
                tests_failed += 1
        except json.JSONDecodeError:
            print("❌ ocean tasks returned invalid JSON")
            tests_failed += 1
    else:
        print(f"❌ ocean tasks failed (code={code})")
        tests_failed += 1

    # Query verifications
    code, stdout, stderr = run_command("ocean db verifications --limit 1 --format json")
    if code == 0:
        try:
            data = json.loads(stdout)
            if isinstance(data, list):
                print(f"✓ ocean verifications --format json works: {len(data)} results")
                tests_passed += 1
            else:
                print("❌ ocean verifications returned non-list JSON")
                tests_failed += 1
        except json.JSONDecodeError:
            print("❌ ocean verifications returned invalid JSON")
            tests_failed += 1
    else:
        print(f"❌ ocean verifications failed (code={code})")
        tests_failed += 1

    # Test 3: Raw SQL
    print("\n3. Testing raw SQL...")
    code, stdout, stderr = run_command(
        'ocean db raw "SELECT COUNT(*) as count FROM executions LIMIT 1" --format json'
    )
    if code == 0:
        try:
            data = json.loads(stdout)
            if isinstance(data, list) and len(data) > 0:
                print(f"✓ ocean raw works: {data}")
                tests_passed += 1
            else:
                print("❌ ocean raw returned unexpected data")
                tests_failed += 1
        except json.JSONDecodeError:
            print("❌ ocean raw returned invalid JSON")
            tests_failed += 1
    else:
        print(f"❌ ocean raw failed (code={code})")
        tests_failed += 1

    # Test 4: List commands
    print("\n4. Testing list commands...")

    # List datasets
    code, stdout, stderr = run_command("ocean list datasets --format json")
    if code == 0:
        try:
            # Extract JSON from output (may have error messages before it)
            lines = stdout.strip().split("\n")
            json_line = lines[-1] if lines else "[]"
            data = json.loads(json_line)
            if isinstance(data, list):
                print(f"✓ ocean list datasets works: {len(data)} datasets")
                tests_passed += 1
            else:
                print("❌ ocean list datasets returned non-list JSON")
                tests_failed += 1
        except json.JSONDecodeError:
            # If we can't parse JSON, check if it's due to missing credentials
            if "credentials" in stdout.lower() or "authentication" in stdout.lower():
                print("⚠️  ocean list datasets skipped - GCS credentials not configured")
            else:
                print("❌ ocean list datasets returned invalid JSON")
                tests_failed += 1
    else:
        print(f"❌ ocean list datasets failed (code={code})")
        tests_failed += 1

    # List manifests
    code, stdout, stderr = run_command("ocean list manifests --format json")
    if code == 0:
        try:
            # Extract JSON from output (may have error messages before it)
            lines = stdout.strip().split("\n")
            json_line = lines[-1] if lines else "[]"
            data = json.loads(json_line)
            if isinstance(data, list):
                print(f"✓ ocean list manifests works: {len(data)} manifests")
                tests_passed += 1
            else:
                print("❌ ocean list manifests returned non-list JSON")
                tests_failed += 1
        except json.JSONDecodeError:
            # If we can't parse JSON, check if it's due to missing credentials
            if "credentials" in stdout.lower() or "authentication" in stdout.lower():
                print(
                    "⚠️  ocean list manifests skipped - GCS credentials not configured"
                )
            else:
                print("❌ ocean list manifests returned invalid JSON")
                tests_failed += 1
    else:
        print(f"❌ ocean list manifests failed (code={code})")
        tests_failed += 1

    # Test 5: Output formats
    print("\n5. Testing output formats...")

    # Table format using fast benchmark-runs command
    code, stdout, stderr = run_command(
        "ocean db benchmark-runs --limit 1 --format table"
    )
    if code == 0 and len(stdout) > 0:
        print("✓ ocean db benchmark-runs --format table works")
        tests_passed += 1
    else:
        print("❌ ocean db benchmark-runs --format table failed")
        tests_failed += 1

    # CSV format for tasks (doesn't have performance issues)
    code, stdout, stderr = run_command("ocean db tasks --limit 1 --format csv")
    if code == 0 and len(stdout) > 0:
        print("✓ ocean db tasks --format csv works")
        tests_passed += 1
    else:
        print("❌ ocean db tasks --format csv failed")
        tests_failed += 1

    # Test 6: Filters
    print("\n6. Testing filters...")

    # Test benchmark-runs with limit flag
    code, stdout, stderr = run_command(
        "ocean db benchmark-runs --limit 1 --format json"
    )
    if code == 0:
        print("✓ ocean db benchmark-runs with flags works")
        tests_passed += 1
    else:
        print("❌ ocean db benchmark-runs with flags failed")
        tests_failed += 1

    # Filter parameter on tasks (doesn't have performance issues)
    code, stdout, stderr = run_command(
        'ocean db tasks --filter "1=1" --limit 1 --format json'
    )
    if code == 0:
        print("✓ ocean db tasks --filter works")
        tests_passed += 1
    else:
        print("❌ ocean db tasks --filter failed")
        tests_failed += 1

    # Test 7: Error handling
    print("\n7. Testing error handling...")

    # Invalid SQL
    code, stdout, stderr = run_command('ocean db raw "INVALID SQL"')
    if code != 0:
        print("✓ Invalid SQL correctly fails")
        tests_passed += 1
    else:
        print("❌ Invalid SQL should have failed")
        tests_failed += 1

    # Invalid command
    code, stdout, stderr = run_command("ocean nonexistent-command")
    if code != 0:
        print("✓ Invalid command correctly fails")
        tests_passed += 1
    else:
        print("❌ Invalid command should have failed")
        tests_failed += 1

    # Summary
    print("\n" + "=" * 60)
    print(f"Tests passed: {tests_passed}")
    print(f"Tests failed: {tests_failed}")

    if tests_failed == 0:
        print("\n✓ All CLI tests passed!")
        print("=" * 60)
    else:
        print(f"\n❌ {tests_failed} CLI tests failed")
        print("=" * 60)
        assert False, f"{tests_failed} CLI tests failed"


if __name__ == "__main__":
    try:
        test_cli()
        print("\n✅ All tests completed successfully")
        sys.exit(0)
    except AssertionError as e:
        print(f"\n❌ Test assertion failed: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback

        traceback.print_exc()
        sys.exit(1)
