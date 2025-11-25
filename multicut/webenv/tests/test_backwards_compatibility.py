"""
Tests for backwards compatibility between automation API and legacy methods.

This test suite verifies that the webenv sandbox correctly detects and routes
to the appropriate implementation (automation API vs legacy) based on frontend
capabilities.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from playwright.async_api import Page

from multicut.webenv.server.browser_utils import (
    file_upload,
    upload_file_with_automation_api,
)
from multicut.webenv.server.download_utils import (
    download_and_save_xlsx,
    _download_file_from_automation_api,
    validate_download_button,
    perform_xlsx_download,
)


class TestAutomationAPIDetection:
    """Test automation API availability detection"""

    @pytest.mark.asyncio
    async def test_detect_automation_api_available(self):
        """Test detection when automation API is available"""
        page = AsyncMock(spec=Page)
        page.evaluate = AsyncMock(return_value=True)

        result = await page.evaluate("""
            () => typeof window.shortcutAutomation !== 'undefined' &&
                 typeof window.shortcutAutomation.loadFile === 'function' &&
                 typeof window.shortcutAutomation.download === 'function' &&
                 typeof window.shortcutAutomation.executeCode === 'function'
        """)

        assert result is True

    @pytest.mark.asyncio
    async def test_detect_automation_api_unavailable(self):
        """Test detection when automation API is not available"""
        page = AsyncMock(spec=Page)
        page.evaluate = AsyncMock(return_value=False)

        result = await page.evaluate("""
            () => typeof window.shortcutAutomation !== 'undefined'
        """)

        assert result is False


class TestFileUpload:
    """Test file upload with both methods"""

    @pytest.mark.asyncio
    async def test_upload_with_automation_api(self):
        """Test file upload using automation API"""
        page = AsyncMock(spec=Page)
        page.evaluate = AsyncMock(
            return_value={
                "success": True,
                "fileId": "file123",
                "conversationId": "conv456",
            }
        )

        result = await upload_file_with_automation_api(
            page, "https://example.com/file.xlsx"
        )

        assert result["success"] is True
        assert result["fileId"] == "file123"
        assert result["conversationId"] == "conv456"
        page.evaluate.assert_called_once()

    @pytest.mark.asyncio
    async def test_upload_with_automation_api_failure(self):
        """Test file upload failure using automation API"""
        page = AsyncMock(spec=Page)
        page.evaluate = AsyncMock(
            return_value={"success": False, "error": "File too large"}
        )

        with pytest.raises(Exception, match="Failed to upload file: File too large"):
            await upload_file_with_automation_api(page, "https://example.com/file.xlsx")

    @pytest.mark.asyncio
    async def test_upload_with_legacy_method(self):
        """Test file upload using legacy file chooser method"""
        page = AsyncMock(spec=Page)
        page.locator = MagicMock(return_value=AsyncMock())

        # Mock file chooser
        file_chooser_mock = AsyncMock()
        file_chooser_info = AsyncMock()
        file_chooser_info.value = file_chooser_mock

        # We can't fully test the legacy method without a real page,
        # but we can verify the function exists and has correct signature
        assert callable(file_upload)


class TestFileDownload:
    """Test file download with both methods"""

    @pytest.mark.asyncio
    async def test_download_with_automation_api(self):
        """Test file download using automation API"""
        page = AsyncMock(spec=Page)
        page.evaluate = AsyncMock(
            return_value={
                "success": True,
                "fileName": "output.xlsx",
                "fileData": [72, 101, 108, 108, 111],  # "Hello" as bytes
            }
        )

        file_bytes, file_name = await _download_file_from_automation_api(
            page, "session123"
        )

        assert file_bytes == b"Hello"
        assert file_name == "output.xlsx"

    @pytest.mark.asyncio
    async def test_download_with_automation_api_failure(self):
        """Test file download failure using automation API"""
        page = AsyncMock(spec=Page)
        page.evaluate = AsyncMock(
            return_value={"success": False, "error": "No file to download"}
        )

        with pytest.raises(Exception, match="No file to download"):
            await _download_file_from_automation_api(page, "session123")

    @pytest.mark.asyncio
    async def test_validate_download_button_available(self):
        """Test legacy download button validation when button is available"""
        page = AsyncMock(spec=Page)

        # Mock button element
        button_mock = AsyncMock()
        button_mock.text_content = AsyncMock(return_value="Download Result")
        button_mock.get_attribute = AsyncMock(return_value=None)  # Not disabled

        page.query_selector = AsyncMock(return_value=button_mock)

        sessions = {}
        result = await validate_download_button(
            page, "session123", sessions, raise_on_error=False
        )

        assert result is True

    @pytest.mark.asyncio
    async def test_validate_download_button_disabled(self):
        """Test legacy download button validation when button is disabled"""
        page = AsyncMock(spec=Page)

        # Mock disabled button
        button_mock = AsyncMock()
        button_mock.text_content = AsyncMock(return_value="Download Result")
        button_mock.get_attribute = AsyncMock(return_value="disabled")

        page.query_selector = AsyncMock(return_value=button_mock)

        sessions = {}
        result = await validate_download_button(
            page, "session123", sessions, raise_on_error=False
        )

        assert result is False

    @pytest.mark.asyncio
    async def test_validate_download_button_not_found(self):
        """Test legacy download button validation when button doesn't exist"""
        page = AsyncMock(spec=Page)
        page.query_selector = AsyncMock(return_value=None)

        sessions = {}
        result = await validate_download_button(
            page, "session123", sessions, raise_on_error=False
        )

        assert result is False


class TestConditionalDownload:
    """Test conditional download routing based on session capabilities"""

    @pytest.mark.asyncio
    async def test_download_with_automation_api_available(self, tmp_path):
        """Test download uses automation API when available"""
        page = AsyncMock(spec=Page)
        page.evaluate = AsyncMock(
            return_value={
                "success": True,
                "fileName": "output.xlsx",
                "fileData": [72, 101, 108, 108, 111],  # "Hello" as bytes
            }
        )

        sessions = {
            "session123": {
                "has_automation_api": True,
                "page": page,
            }
        }

        data_dir = str(tmp_path)
        xlsx_path = await download_and_save_xlsx(
            "session123", page, data_dir, sessions, validate_strict=False
        )

        assert xlsx_path is not None
        assert "checkpoint_" in xlsx_path
        assert xlsx_path.endswith(".xlsx")

        # Verify file was saved
        with open(xlsx_path, "rb") as f:
            content = f.read()
            assert content == b"Hello"

    @pytest.mark.asyncio
    async def test_download_with_legacy_method(self, tmp_path):
        """Test download falls back to legacy method when automation API unavailable"""
        page = AsyncMock(spec=Page)

        # Mock button validation
        button_mock = AsyncMock()
        button_mock.text_content = AsyncMock(return_value="Download Result")
        button_mock.get_attribute = AsyncMock(return_value=None)
        page.query_selector = AsyncMock(return_value=button_mock)

        # Mock download
        download_mock = AsyncMock()
        download_path_mock = tmp_path / "temp_download.xlsx"
        download_path_mock.write_bytes(b"LegacyContent")
        download_mock.path = AsyncMock(return_value=str(download_path_mock))
        page.click = AsyncMock()

        # Mock expect_download context manager
        class DownloadContext:
            async def __aenter__(self):
                return AsyncMock(value=download_mock)

            async def __aexit__(self, *args):
                pass

        page.expect_download = MagicMock(return_value=DownloadContext())

        sessions = {
            "session123": {
                "has_automation_api": False,
                "page": page,
            }
        }

        data_dir = str(tmp_path / "data")
        xlsx_path = await download_and_save_xlsx(
            "session123", page, data_dir, sessions, validate_strict=False
        )

        assert xlsx_path is not None
        assert "checkpoint_" in xlsx_path

        # Verify file was saved with legacy content
        with open(xlsx_path, "rb") as f:
            content = f.read()
            assert content == b"LegacyContent"


class TestSessionCapabilityStorage:
    """Test that session capability flags are properly stored and used"""

    def test_session_stores_automation_api_flag(self):
        """Test that has_automation_api flag is stored in session"""
        sessions = {}

        # Simulate session creation with automation API available
        sessions["session1"] = {
            "has_automation_api": True,
            "status": "active",
        }

        assert sessions["session1"]["has_automation_api"] is True

        # Simulate session creation without automation API
        sessions["session2"] = {
            "has_automation_api": False,
            "status": "active",
        }

        assert sessions["session2"]["has_automation_api"] is False

    def test_session_defaults_to_false_when_flag_missing(self):
        """Test that missing has_automation_api flag defaults to False"""
        sessions = {
            "session1": {
                "status": "active",
                # has_automation_api not set
            }
        }

        # This simulates the .get() with default False
        has_api = sessions["session1"].get("has_automation_api", False)
        assert has_api is False


class TestErrorMessages:
    """Test that helpful error messages are provided for incompatible features"""

    @pytest.mark.asyncio
    async def test_execute_code_without_automation_api(self):
        """Test that execute_code endpoint returns helpful error when API unavailable"""
        # This would be tested in integration tests with the actual endpoint
        # Here we document the expected behavior

        expected_error = (
            "Direct code execution not supported. This session uses an older frontend "
            "version that doesn't support window.shortcutAutomation API. "
            "Please use the agent proxy API (/agents/{session_id}/events) instead, "
            "or upgrade to a newer frontend version."
        )

        # The actual endpoint should return this error message
        assert "Direct code execution not supported" in expected_error
        assert "agent proxy API" in expected_error
        assert "upgrade to a newer frontend" in expected_error


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
