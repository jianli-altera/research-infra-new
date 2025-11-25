import requests

PROXY_API_URL = "https://shortcut-longdev--external-benchmark-api-main.modal.run"
FILE_PATH = "/Users/flint/Desktop/fundamental-ocean/benchmarking/cli/empty_file.xlsx"


def main():
    print("🚀 Simple Spreadsheet Benchmark Proxy Example\n")

    # Step 1: Create a task
    print("📝 Step 1: Creating a task...")
    create_task_response = requests.post(
        f"{PROXY_API_URL}/v1/benchmark/tasks",
        data={
            "task_id": "test_task_001",
            "query": "Say hi in sheet 1",
        },
        files={"input_file": open(FILE_PATH, "rb")},
    )
    create_task_data = create_task_response.json()
    print(create_task_data)
    print(f"✅ Created task: {create_task_data['task_id']}")

    # Step 2: Start a benchmark
    print("📝 Step 2: Starting a benchmark...")
    start_benchmark_response = requests.post(
        f"{PROXY_API_URL}/v1/benchmark/jobs/start",
        json={
            "task_ids": [create_task_data["task_id"]],
        },
    )
    start_benchmark_data = start_benchmark_response.json()
    print(f"✅ Started benchmark: {start_benchmark_data['job_id']}")


if __name__ == "__main__":
    main()
