"""Utilities for file operations, verification, and benchmarking."""

import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import requests


def download_file(url: str, dest_path: str | None = None, api_key: str | None = None) -> str:
    """
    Download a file from a URL.

    Args:
        url: URL to download from
        dest_path: Optional destination path. If not provided, uses a temp file.
        api_key: Optional API key for authentication (supports both JWT tokens and API keys)

    Returns:
        Path to the downloaded file

    Raises:
        requests.RequestException: If the download fails
    """
    if dest_path is None:
        # Create temp file
        fd, dest_path = tempfile.mkstemp(suffix=Path(url).suffix)
        import os

        os.close(fd)

    headers = {}
    if api_key:
        # Support both JWT tokens (Bearer) and API keys (ApiKey)
        if api_key.startswith("ey"):  # JWT tokens typically start with "ey"
            headers["Authorization"] = f"Bearer {api_key}"
        else:
            headers["Authorization"] = f"ApiKey {api_key}"

    response = requests.get(url, timeout=60, stream=True, headers=headers)
    response.raise_for_status()

    with open(dest_path, "wb") as f:
        for chunk in response.iter_content(chunk_size=8192):
            f.write(chunk)

    return dest_path


def verify_result(verification_api_url: str, task_id: str, output_file_path: str) -> dict[str, Any]:
    """
    Verify result with external verification API.

    Args:
        verification_api_url: Base URL for verification API
        task_id: Task ID for verification
        output_file_path: Path to output file to verify

    Returns:
        Verification result data with 'success' and 'score' fields

    Raises:
        requests.RequestException: If the verification request fails
    """
    url = urljoin(verification_api_url, "/learning/verify-with-file")

    with open(output_file_path, "rb") as f:
        files = {"output_file": (Path(output_file_path).name, f)}
        data = {"task_id": task_id}

        response = requests.post(url, files=files, data=data, timeout=120)
        response.raise_for_status()

        return response.json()


def fetch_task_config(
    benchmark_api_url: str, task_id: str, api_key: str | None = None
) -> dict[str, Any]:
    """
    Fetch task configuration from benchmark service API.

    Args:
        benchmark_api_url: Base URL for benchmark API
        task_id: Task ID to fetch
        api_key: Optional API key for authentication (supports both JWT tokens and API keys)

    Returns:
        Task configuration with 'id', 'query', and 'benchmarkFileUrl' fields

    Raises:
        requests.RequestException: If the request fails
        ValueError: If the response is invalid
    """
    url = urljoin(benchmark_api_url, f"/tests/{task_id}")

    headers = {}
    if api_key:
        # Support both JWT tokens (Bearer) and API keys (ApiKey)
        if api_key.startswith("ey"):  # JWT tokens typically start with "ey"
            headers["Authorization"] = f"Bearer {api_key}"
        else:
            headers["Authorization"] = f"ApiKey {api_key}"

    response = requests.get(url, timeout=30, headers=headers)
    response.raise_for_status()

    data = response.json()

    # Extract required fields
    task_id_from_api = data.get("task_id", task_id)
    query = data.get("user_query")
    initial_file = data.get("initial_file")

    if not query:
        raise ValueError(f"Missing user_query in response for {task_id}")

    if not initial_file:
        raise ValueError(f"Missing initial_file in response for {task_id}")

    # Construct the full benchmark file URL
    # initial_file is like "/benchmarks/ten_tests/type_1/empty.xlsx"
    # We need: ${BENCHMARK_API_URL}/files/data/benchmarks/ten_tests/type_1/empty.xlsx
    benchmark_file_url = urljoin(benchmark_api_url, f"/files/data{initial_file}")

    return {
        "id": task_id_from_api,
        "query": query,
        "benchmarkFileUrl": benchmark_file_url,
    }


# Available task IDs with their approximate scores and benchmark times
AVAILABLE_TASK_IDS = [
    "type_1",  # score 10.
    "Agios_FY22_FY29_Cash_Burn",  # score 9.45, benchmark 789s
    "Agios_Trading_Analysis",  # score 8 - 10, benchmark 200s
    "bs_only_30min_3_statements_model",  # score 7.84 - 8.58, benchmark 360s - 435s
    "Bond_Refi",  # score 7.12 - 7.28, benchmark 300 - 400s
    "Basic_Returns_Calc",  # score 3.45, benchmark ~400s
    "Bonds_CallsPuts_simple",  # score 1.69, benchmark ~300s
    # 'CRE_Credit_Line', # score 10, benchmark 166s. NOTE: needs extra PDF file upload
    "ATCF_Sale_Ratio1_Real_Estate_Investment_Analysis",  # score 5.6 - 7.6, benchmark 450s
]
