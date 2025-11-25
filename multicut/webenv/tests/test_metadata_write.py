"""
Tests for session metadata writing functionality (PR #282).

Focuses on critical functionality:
1. Date-based metadata organization (/data/YYYY/MM/DD/{session_id}.txt)
2. Flat session file structure (/data/{session_id}/)
3. Metadata endpoint behavior
4. Edge cases and error handling
"""

import json
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from multicut.webenv.constants import VOLUME_MOUNT_PATH
from multicut.webenv.server.spreadjs_env_app import (
    app,
    write_session_metadata,
)

# Test constants
TEST_STATUS_ACTIVE = "active"
TEST_STATUS_DELETED = "deleted"
TEST_VOLUME_MOUNT_PATH = VOLUME_MOUNT_PATH


class TestMetadataWriteFunction:
    """Tests for write_session_metadata function"""

    def test_creates_date_based_metadata_with_all_fields(self) -> None:
        """
        CRITICAL: Verify metadata file created at /YYYY/MM/DD/{session_id}.txt
        with all required fields populated correctly.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            session_id = str(uuid.uuid4())
            session_data = {
                "session_id": session_id,
                "created_at": "2025-10-23T14:30:00Z",
                "status": TEST_STATUS_ACTIVE,
                "vm_id": f"vm-{uuid.uuid4()}",
                "api_url": "https://example.com/api",
                "agent_url": "https://example.com/agent",
                "init_file_url": "https://example.com/file.xlsx",
            }

            with patch("multicut.webenv.server.spreadjs_env_app.datetime") as mock_dt:
                mock_dt.utcnow.return_value = datetime(2025, 10, 23, 14, 30, 0)

                metadata_file = write_session_metadata(
                    session_id, session_data, volume_mount_path=tmpdir
                )

                # Verify path structure: /YYYY/MM/DD/{session_id}.txt
                expected_path = (
                    Path(tmpdir) / "2025" / "10" / "23" / f"{session_id}.txt"
                )
                assert Path(metadata_file) == expected_path
                assert expected_path.exists()

                # Verify content completeness and correctness
                with open(metadata_file, "r") as f:
                    metadata = json.load(f)

                assert metadata["session_id"] == session_id
                assert metadata["status"] == TEST_STATUS_ACTIVE
                assert metadata["vm_id"] == session_data["vm_id"]
                assert metadata["api_url"] == session_data["api_url"]
                assert metadata["agent_url"] == session_data["agent_url"]
                assert metadata["init_file_url"] == session_data["init_file_url"]
                assert "metadata_written_at" in metadata
                assert "files" in metadata
                assert isinstance(metadata["files"], list)

    def test_collects_files_from_flat_session_directory(self) -> None:
        """
        CRITICAL: Verify function correctly lists files from flat /{session_id}/ structure.

        Tests:
        - Files collected from flat structure (no nested directories)
        - Filenames only (no path separators)
        - Correct count and names
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            session_id = str(uuid.uuid4())
            session_data = {"session_id": session_id, "status": TEST_STATUS_ACTIVE}

            # Create flat session directory with multiple file types
            session_dir = Path(tmpdir) / session_id
            session_dir.mkdir(parents=True, exist_ok=True)

            expected_files = [
                "session_recording.webm",
                "checkpoint_latest.xlsx",
                "checkpoint_20251023_143000.xlsx",
                "error_recording_20251023_143210.webm",
                "session.log",
            ]

            for filename in expected_files:
                (session_dir / filename).touch()

            metadata_file = write_session_metadata(
                session_id, session_data, volume_mount_path=tmpdir
            )

            with open(metadata_file, "r") as f:
                metadata = json.load(f)

            # Verify all files collected
            assert len(metadata["files"]) == len(expected_files)
            assert set(metadata["files"]) == set(expected_files)

            # CRITICAL: Verify files are just filenames (flat structure, no paths)
            for file in metadata["files"]:
                assert "/" not in file, f"File {file} contains path separator"
                assert "\\" not in file, f"File {file} contains path separator"

    def test_overwrites_metadata_on_status_change(self) -> None:
        """
        CRITICAL: Verify metadata updates correctly when status changes.

        Tests the active -> deleted transition used during session cleanup.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            session_id = str(uuid.uuid4())
            session_data = {"session_id": session_id, "status": TEST_STATUS_ACTIVE}

            with patch("multicut.webenv.server.spreadjs_env_app.datetime") as mock_dt:
                mock_dt.utcnow.return_value = datetime(2025, 10, 23, 14, 30, 0)

                # Write initial metadata
                metadata_file = write_session_metadata(
                    session_id, session_data, volume_mount_path=tmpdir
                )

                # Verify initial state
                with open(metadata_file, "r") as f:
                    initial_metadata = json.load(f)
                assert initial_metadata["status"] == TEST_STATUS_ACTIVE

                # Update status and rewrite (simulates deletion)
                session_data["status"] = TEST_STATUS_DELETED
                write_session_metadata(
                    session_id, session_data, volume_mount_path=tmpdir
                )

                # Verify status updated
                with open(metadata_file, "r") as f:
                    updated_metadata = json.load(f)
                assert updated_metadata["status"] == TEST_STATUS_DELETED
                assert updated_metadata["session_id"] == session_id

    def test_handles_malformed_session_data(self) -> None:
        """
        EDGE CASE: Verify function handles missing optional fields gracefully.

        This tests the default value logic for incomplete session data.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            session_id = str(uuid.uuid4())
            # Minimal session data - only required field
            session_data = {"session_id": session_id}

            metadata_file = write_session_metadata(
                session_id, session_data, volume_mount_path=tmpdir
            )

            with open(metadata_file, "r") as f:
                metadata = json.load(f)

            # Verify defaults are provided
            assert metadata["session_id"] == session_id
            assert metadata["status"] == "unknown"  # Default
            assert metadata["vm_id"] == "unknown"  # Default
            assert metadata["spreadsheet_type"] == "spreadjs"  # Default
            assert metadata["api_url"] == ""  # Default
            assert metadata["agent_url"] == ""  # Default
            assert metadata["init_file_url"] == ""  # Default
            assert metadata["files"] == []  # Empty list when no session dir

    def test_handles_nonexistent_session_directory(self) -> None:
        """
        EDGE CASE: Verify function handles sessions where directory doesn't exist yet.

        This can happen if metadata is written before any files are created.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            session_id = str(uuid.uuid4())
            session_data = {"session_id": session_id, "status": TEST_STATUS_ACTIVE}

            # Don't create session directory
            metadata_file = write_session_metadata(
                session_id, session_data, volume_mount_path=tmpdir
            )

            with open(metadata_file, "r") as f:
                metadata = json.load(f)

            # Should handle gracefully with empty file list
            assert metadata["files"] == []
            assert metadata["session_id"] == session_id


class TestMetadataEndpoint:
    """Tests for /write_metadata HTTP endpoint"""

    @pytest.fixture
    def client(self) -> TestClient:
        """Create FastAPI test client"""
        return TestClient(app, raise_server_exceptions=False)

    def test_endpoint_writes_metadata_successfully(self, client: TestClient) -> None:
        """
        CRITICAL: Verify /write_metadata endpoint writes metadata and returns success.

        Tests:
        - Endpoint accepts valid request
        - Function called with correct parameters
        - Returns 200 with success status
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            session_id = str(uuid.uuid4())
            session_data = {
                "session_id": session_id,
                "status": TEST_STATUS_ACTIVE,
                "vm_id": f"vm-{uuid.uuid4()}",
            }

            with patch(
                "multicut.webenv.server.spreadjs_env_app.write_session_metadata"
            ) as mock_write:
                mock_write.return_value = f"{tmpdir}/2025/10/23/{session_id}.txt"

                response = client.post(
                    "/write_metadata",
                    json={"session_id": session_id, "session_data": session_data},
                )

                assert response.status_code == 200
                data = response.json()
                assert data["status"] == "success"
                assert data["session_id"] == session_id
                assert session_id in data["metadata_file"]

                # Verify function called with correct parameters
                mock_write.assert_called_once_with(
                    session_id=session_id,
                    session_data=session_data,
                    volume_mount_path=TEST_VOLUME_MOUNT_PATH,
                )

    def test_endpoint_handles_write_failures(self, client: TestClient) -> None:
        """
        CRITICAL: Verify endpoint returns 500 on write failures.

        Tests error handling for filesystem errors, permission issues, etc.
        """
        session_id = str(uuid.uuid4())
        session_data = {"session_id": session_id, "status": TEST_STATUS_ACTIVE}

        with patch(
            "multicut.webenv.server.spreadjs_env_app.write_session_metadata"
        ) as mock_write:
            # Simulate filesystem error
            mock_write.side_effect = OSError("Disk full")

            response = client.post(
                "/write_metadata",
                json={"session_id": session_id, "session_data": session_data},
            )

            assert response.status_code == 500
            assert "Disk full" in response.json()["detail"]

    def test_endpoint_validates_required_fields(self, client: TestClient) -> None:
        """
        CRITICAL: Verify endpoint validates request schema.

        Tests:
        - Missing session_id returns 422
        - Missing session_data returns 422
        - Invalid JSON structure returns 422
        """
        # Missing session_data
        response = client.post(
            "/write_metadata",
            json={"session_id": "test-123"},
        )
        assert response.status_code == 422

        # Missing session_id
        response = client.post(
            "/write_metadata",
            json={"session_data": {"status": "active"}},
        )
        assert response.status_code == 422

        # Empty request
        response = client.post("/write_metadata", json={})
        assert response.status_code == 422

    def test_endpoint_handles_invalid_json(self, client: TestClient) -> None:
        """
        EDGE CASE: Verify endpoint handles malformed JSON payloads.
        """
        response = client.post(
            "/write_metadata",
            data="not valid json",
            headers={"Content-Type": "application/json"},
        )
        # FastAPI returns 422 for JSON decode errors
        assert response.status_code == 422
