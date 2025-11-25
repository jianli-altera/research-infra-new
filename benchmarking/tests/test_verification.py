"""
Test verification endpoint.

This test verifies that the verification API can:
1. Accept verification requests with task output files
2. Run programmatic verification on the outputs
3. Return structured verification results with scores
"""

import os

import pytest
import requests

from benchmarking.deployment.modal_constants import VERIFICATION_API
from benchmarking.deployment.modal_utils import get_modal_url


@pytest.fixture(scope="session")
def verification_base_url():
    """Base URL for the verification API."""
    # Default to longdev verification API
    default_url = get_modal_url(VERIFICATION_API, "verification-api")
    return os.environ.get("TEST_VERIFICATION_URL", default_url)


def test_verify_accuracy(verification_base_url, auth_headers):
    """Test the /learning/verify endpoint with type_1."""

    endpoint = f"{verification_base_url}/learning/verify"

    # Test parameters - using type_1 which should have test data on the server
    payload = {
        "output_file": "/data/task/benchmark_20251023_050952_2acf80a7/task_type_1_run_1/outputs/output_20251023_051040.xlsx",
        "task_id": "type_1",
        "summarize": False,  # Don't generate AI summary for speed
        "verification_type": "accuracy_verification",
    }

    print(f"\n🔵 Testing verification endpoint: {endpoint}")
    print(f"   Task: {payload['task_id']}")
    print(f"   Verification type: {payload['verification_type']}")

    # Merge auth headers with Content-Type
    headers = {**auth_headers, "Content-Type": "application/json"}

    # Make POST request
    response = requests.post(
        endpoint,
        json=payload,
        headers=headers,
        timeout=900,  # 5 minute timeout for verification
    )

    # Assert successful response
    assert response.status_code == 200, f"Request failed: {response.text}"

    result = response.json()

    # Assert response structure
    assert "success" in result, "Response missing 'success' field"
    assert "score" in result, "Response missing 'score' field"
    assert "verification_type" in result, "Response missing 'verification_type' field"

    # Assert verification succeeded
    assert result["success"] is True, f"Verification failed: {result.get('error')}"

    # Assert verification type matches
    assert result["verification_type"] == "accuracy_verification", (
        f"Expected accuracy_verification, got {result['verification_type']}"
    )

    # Assert score is reasonable (between 0 and 10)
    score = result["score"]
    assert isinstance(score, (int, float)), (
        f"Score should be numeric, got {type(score)}"
    )
    assert 0 <= score <= 10, f"Score {score} should be between 0 and 10"

    # For type_1 with this specific output, we expect a high score (~9.73)
    assert score > 9.5, f"Expected score > 9.5 for type_1, got {score}"

    print("✅ Verification successful!")
    print(f"   Score: {score:.2f}/10.0")
    print(f"   Type: {result['verification_type']}")
