"""
Test script for the Spreadsheet Benchmark Proxy API

Usage:
    # Test endpoint 1 (submit job):
    python benchmarking/test_proxy_api.py submit

    # Test endpoint 2 (check status):
    python benchmarking/test_proxy_api.py status <job_id>

    # Test endpoint 3 (download results):
    python benchmarking/test_proxy_api.py download <job_id>

    # Test all endpoints (submit, then poll status, then download):
    python benchmarking/test_proxy_api.py all
"""

import io
import json
import sys
import time
import zipfile

import requests

# API Configuration
API_BASE_URL = "https://shortcut-longdev--external-benchmark-api-main.modal.run"
TEST_FILE_PATH = "/Users/shuyingluo/GitHub/fundamental-ocean/benchmarking/service/routes/1_37-23_answer.xlsx"


def test_submit_job():
    """Test endpoint 1: POST /v1/benchmark/jobs"""
    print("\n" + "=" * 60)
    print("TEST 1: Submit Benchmark Job")
    print("=" * 60)

    # Create tasks.json
    tasks = [
        {
            "task_id": "test_task_001",
            "query": "Analyze the data in this spreadsheet and create a summary",
            "input_file": "1_37-23_answer.xlsx",
        }
    ]

    tasks_json_content = json.dumps(tasks, indent=2)
    print(f"\n📄 Tasks JSON:\n{tasks_json_content}")

    # Prepare multipart form data
    files = {
        "tasks_json": (
            "tasks.json",
            io.BytesIO(tasks_json_content.encode()),
            "application/json",
        ),
        "files": (
            "1_37-23_answer.xlsx",
            open(TEST_FILE_PATH, "rb"),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
    }

    print(f"\n📤 Submitting to: {API_BASE_URL}/v1/benchmark/jobs")
    print(f"📎 Uploading file: {TEST_FILE_PATH}")

    try:
        response = requests.post(
            f"{API_BASE_URL}/v1/benchmark/jobs/start",
            files=files,
        )

        print(f"\n✅ Response Status: {response.status_code}")

        if response.status_code == 202:
            print("📦 Response Body:")
            data = response.json()
            print(json.dumps(data, indent=2))

            job_id = data["job_id"]
            print(f"\n🎉 SUCCESS! Job submitted with ID: {job_id}")
            return job_id
        else:
            print(f"\n❌ FAILED! Status code: {response.status_code}")
            try:
                error_data = response.json()
                print("📦 Error Response:")
                print(json.dumps(error_data, indent=2))
            except Exception:
                print("📦 Error Response (raw):")
                print(response.text)
            return None

    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        return None


def test_check_status(job_id: str):
    """Test endpoint 2: GET /v1/benchmark/jobs/{job_id}"""
    print("\n" + "=" * 60)
    print(f"TEST 2: Check Job Status (Job ID: {job_id})")
    print("=" * 60)

    url = f"{API_BASE_URL}/v1/benchmark/jobs/{job_id}"
    print(f"\n📤 GET: {url}")

    try:
        response = requests.get(url)

        print(f"\n✅ Response Status: {response.status_code}")

        if response.status_code == 200:
            print("📦 Response Body:")
            data = response.json()
            print(json.dumps(data, indent=2))

            status = data.get("status")
            completed = data.get("completed_tasks", 0)
            total = data.get("total_tasks", 0)
            print(f"\n📊 Status: {status}")
            print(f"📈 Progress: {completed}/{total} tasks completed")
            return data
        else:
            print(f"\n❌ FAILED! Status code: {response.status_code}")
            try:
                error_data = response.json()
                print("📦 Error Response:")
                print(json.dumps(error_data, indent=2))
            except Exception:
                print("📦 Error Response (raw):")
                print(response.text)
            return None

    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        return None


def test_download_results(job_id: str, save_path: str = None):
    """Test endpoint 3: GET /v1/benchmark/jobs/{job_id}/results"""
    print("\n" + "=" * 60)
    print(f"TEST 3: Download Job Results (Job ID: {job_id})")
    print("=" * 60)

    url = f"{API_BASE_URL}/v1/benchmark/jobs/{job_id}/results"
    print(f"\n📤 GET: {url}")

    try:
        response = requests.get(url, stream=True)

        print(f"\n✅ Response Status: {response.status_code}")

        if response.status_code == 200:
            # Save to file
            if save_path is None:
                save_path = f"{job_id}_results.zip"

            total_size = 0
            with open(save_path, "wb") as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        total_size += len(chunk)

            print(f"\n💾 Downloaded {total_size:,} bytes to: {save_path}")

            # Try to list contents of the zip
            try:
                with zipfile.ZipFile(save_path, "r") as zf:
                    files_in_zip = zf.namelist()
                    print(f"\n📂 ZIP Contents ({len(files_in_zip)} files):")
                    for file_name in files_in_zip:
                        file_info = zf.getinfo(file_name)
                        print(f"   - {file_name} ({file_info.file_size:,} bytes)")
            except Exception as e:
                print(f"\n⚠️  Could not read ZIP contents: {e}")

            print(f"\n🎉 SUCCESS! Results downloaded to: {save_path}")
            return save_path

        else:
            print(f"\n❌ FAILED! Status code: {response.status_code}")
            print(f"Response: {response.text}")
            return None

    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        return None


def test_all():
    """Test all endpoints in sequence"""
    print("\n" + "=" * 60)
    print("TESTING ALL ENDPOINTS")
    print("=" * 60)

    # Step 1: Submit job
    job_id = test_submit_job()
    if not job_id:
        print("\n❌ Failed to submit job. Stopping tests.")
        return

    # Step 2: Poll status until completed
    print("\n" + "=" * 60)
    print("POLLING STATUS")
    print("=" * 60)

    max_polls = 60  # Poll for up to 10 minutes (60 * 10 seconds)
    poll_interval = 10  # seconds

    for i in range(max_polls):
        print(f"\n📊 Poll {i + 1}/{max_polls}...")
        status_data = test_check_status(job_id)

        if not status_data:
            print("\n⚠️  Failed to get status")
            time.sleep(poll_interval)
            continue

        status = status_data.get("status")
        completed_tasks = status_data.get("completed_tasks", 0)
        total_tasks = status_data.get("total_tasks", 0)

        if status == "completed":
            print(f"\n✅ Job completed! ({completed_tasks}/{total_tasks} tasks)")
            break
        elif status == "failed":
            print("\n❌ Job failed!")
            return
        else:
            print(f"⏳ Status: {status}, Progress: {completed_tasks}/{total_tasks}")
            if i < max_polls - 1:
                print(f"   Waiting {poll_interval} seconds before next poll...")
                time.sleep(poll_interval)
    else:
        print(
            f"\n⏱️  Timeout: Job did not complete within {max_polls * poll_interval} seconds"
        )
        print("   You can manually check status and download results later:")
        print(f"   python {__file__} status {job_id}")
        print(f"   python {__file__} download {job_id}")
        return

    # Step 3: Download results
    test_download_results(job_id)

    print("\n" + "=" * 60)
    print("✅ ALL TESTS COMPLETED!")
    print("=" * 60)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    command = sys.argv[1].lower()

    if command == "submit":
        test_submit_job()

    elif command == "status":
        if len(sys.argv) < 3:
            print("Usage: python test_proxy_api.py status <job_id>")
            sys.exit(1)
        job_id = sys.argv[2]
        test_check_status(job_id)

    elif command == "download":
        if len(sys.argv) < 3:
            print("Usage: python test_proxy_api.py download <job_id>")
            sys.exit(1)
        job_id = sys.argv[2]
        save_path = sys.argv[3] if len(sys.argv) > 3 else None
        test_download_results(job_id, save_path)

    elif command == "all":
        test_all()

    else:
        print(f"Unknown command: {command}")
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
