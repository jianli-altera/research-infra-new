import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from benchmarking.service.routes.helper_routes import helper_router, safe_join
from benchmarking.service.database import BenchmarkDatabase

# Create a test client
from fastapi import FastAPI

app = FastAPI()
app.include_router(helper_router)
client = TestClient(app)


class TestSafeJoin:
    """Test the safe_join helper function"""

    def test_safe_join_valid_path(self):
        """Test that safe_join allows valid paths"""
        result = safe_join("/data", "test.json")
        assert result == str(Path("/data/test.json").resolve())

    def test_safe_join_nested_path(self):
        """Test that safe_join allows nested paths"""
        result = safe_join("/data", "subdir/test.json")
        assert result == str(Path("/data/subdir/test.json").resolve())

    def test_safe_join_path_traversal_attempt(self):
        """Test that safe_join rejects path traversal attempts"""
        result = safe_join("/data", "../etc/passwd")
        assert result is None

    def test_safe_join_absolute_path_attempt(self):
        """Test that safe_join handles absolute paths safely"""
        result = safe_join("/data", "/etc/passwd")
        # This should resolve to /etc/passwd which is not under /data
        assert result is None


class TestFilesEndpoint:
    """Test the /files endpoint"""

    def test_serve_file_with_data_prefix(self):
        """Test that files with /data/ prefix have it stripped"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a test file
            test_file = Path(tmpdir) / "test.json"
            test_file.write_text('{"test": "data"}')

            with (
                patch(
                    "benchmarking.service.routes.helper_routes.safe_join"
                ) as mock_safe_join,
                patch("os.path.exists") as mock_exists,
            ):
                mock_safe_join.return_value = str(test_file)
                mock_exists.return_value = True

                # Test with /data/ prefix
                response = client.get("/files/data/test.json")

                # Verify safe_join was called with stripped path
                mock_safe_join.assert_called_once_with("/data", "test.json")
                assert response.status_code == 200

    def test_serve_file_with_data_prefix_no_slash(self):
        """Test that files with data/ prefix (no leading slash) have it stripped"""
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = Path(tmpdir) / "test.json"
            test_file.write_text('{"test": "data"}')

            with (
                patch(
                    "benchmarking.service.routes.helper_routes.safe_join"
                ) as mock_safe_join,
                patch("os.path.exists") as mock_exists,
            ):
                mock_safe_join.return_value = str(test_file)
                # mock_exists is needed because we're mocking safe_join to return a fake path
                # Without this, os.path.exists would try to check the mocked path
                mock_exists.return_value = True

                # Test with data/ prefix (no leading slash)
                response = client.get("/files/data/test.json")

                # Verify safe_join was called with stripped path
                mock_safe_join.assert_called_once_with("/data", "test.json")
                assert response.status_code == 200

    def test_serve_file_without_data_prefix(self):
        """Test that files without /data/ prefix work correctly"""
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = Path(tmpdir) / "test.json"
            test_file.write_text('{"test": "data"}')

            with (
                patch(
                    "benchmarking.service.routes.helper_routes.safe_join"
                ) as mock_safe_join,
                patch("os.path.exists") as mock_exists,
            ):
                mock_safe_join.return_value = str(test_file)
                mock_exists.return_value = True

                # Test without /data/ prefix
                response = client.get("/files/test.json")

                # Verify safe_join was called with the path as-is
                mock_safe_join.assert_called_once_with("/data", "test.json")
                assert response.status_code == 200

    def test_serve_file_nested_path_with_data_prefix(self):
        """Test nested paths with /data/ prefix"""
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = Path(tmpdir) / "subdir" / "test.json"
            test_file.parent.mkdir(parents=True, exist_ok=True)
            test_file.write_text('{"test": "data"}')

            with (
                patch(
                    "benchmarking.service.routes.helper_routes.safe_join"
                ) as mock_safe_join,
                patch("os.path.exists") as mock_exists,
            ):
                mock_safe_join.return_value = str(test_file)
                mock_exists.return_value = True

                # Test with /data/ prefix and nested path
                response = client.get("/files/data/subdir/test.json")

                # Verify safe_join was called with stripped path
                mock_safe_join.assert_called_once_with("/data", "subdir/test.json")
                assert response.status_code == 200

    def test_serve_file_invalid_extension(self):
        """Test that files with invalid extensions are rejected"""
        response = client.get("/files/test.txt")
        assert response.status_code == 400
        assert response.json()["error"] == "File type not allowed"

    def test_serve_file_valid_extensions(self):
        """Test that all valid file extensions are accepted"""
        valid_extensions = [".webm", ".json", ".xlsx", ".pdf"]

        with tempfile.TemporaryDirectory() as tmpdir:
            for ext in valid_extensions:
                test_file = Path(tmpdir) / f"test{ext}"
                test_file.write_text("test content")

                with (
                    patch(
                        "benchmarking.service.routes.helper_routes.safe_join"
                    ) as mock_safe_join,
                    patch("os.path.exists") as mock_exists,
                ):
                    mock_safe_join.return_value = str(test_file)
                    mock_exists.return_value = True

                    response = client.get(f"/files/test{ext}")
                    assert response.status_code == 200

    def test_serve_file_not_found(self):
        """Test that missing files return 404"""
        with (
            patch(
                "benchmarking.service.routes.helper_routes.safe_join"
            ) as mock_safe_join,
            patch("os.path.exists") as mock_exists,
        ):
            mock_safe_join.return_value = "/data/nonexistent.json"
            mock_exists.return_value = False

            response = client.get("/files/nonexistent.json")
            assert response.status_code == 404
            assert "not found" in response.json()["error"].lower()

    def test_serve_file_path_traversal_blocked(self):
        """Test that path traversal attempts are blocked by safe_join"""
        # Test that safe_join correctly rejects path traversal
        # These should all be rejected
        assert safe_join("/data", "../etc/passwd") is None
        assert safe_join("/data", "../../etc/passwd") is None
        assert safe_join("/data", "/etc/passwd") is None


class TestHealthEndpoint:
    """Test the /health endpoint"""

    def test_health_check(self):
        """Test that health check returns ok status"""
        # Mock the get_pool_stats function by patching where it's called
        with patch(
            "benchmarking.service.routes.helper_routes.BenchmarkDatabase"
        ) as mock_db:
            mock_db.get_pool_stats.return_value = {"size": 10, "available": 8}
            response = client.get("/health")
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "ok"
            assert "database_pool" in data
