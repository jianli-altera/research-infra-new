import base64
from typing import Optional

import requests

BASE_URL = (
    "https://fairies-benchmark--spreadsheet-eval-api-evaluate-spreadsheet.modal.run"
)


def run_spreadsheet_benchmark_verifier(
    task_id: str, output_file: str, idx: Optional[int] = 0
) -> tuple[bool, float, dict]:
    # Read and encode the file as base64
    with open(output_file, "rb") as f:
        file_bytes = f.read()
        file_blob = base64.b64encode(file_bytes).decode("utf-8")

    # Prepare request data
    request_data = {
        "id": task_id.replace("spreadsheet_bench_", "").replace(r"^\d+x_", ""),
        "outputs": {str(idx): file_blob},
    }

    # Call the API endpoint
    response = requests.post(BASE_URL, json=request_data, timeout=60)

    if response.status_code != 200:
        return False, -1, response.text
    if not response.json()["success"]:
        return False, -1, response.json()["message"]
    test_case_results = response.json()["test_case_results"]
    return True, 1 if any(test_case_results) else 0, response.json()


if __name__ == "__main__":
    print(run_spreadsheet_benchmark_verifier("17-35", "tests/empty_file.xlsx"))
