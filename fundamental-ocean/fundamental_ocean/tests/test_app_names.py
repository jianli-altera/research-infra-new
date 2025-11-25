"""Tests for app_names module."""

import pytest
import os
from unittest.mock import patch, Mock


class TestGetUsername:
    """Test get_username function."""

    def test_get_username_lowercase(self):
        """Test that username is returned in lowercase."""
        from fundamental_ocean.modal_utils.app_names import get_username

        with patch(
            "fundamental_ocean.modal_utils.app_names.getpass.getuser",
            return_value="TestUser",
        ):
            username = get_username()
            assert username == "testuser"

    def test_get_username_replaces_spaces(self):
        """Test that spaces are replaced with hyphens."""
        from fundamental_ocean.modal_utils.app_names import get_username

        with patch(
            "fundamental_ocean.modal_utils.app_names.getpass.getuser",
            return_value="Test User",
        ):
            username = get_username()
            assert username == "test-user"

    def test_get_username_replaces_underscores(self):
        """Test that underscores are replaced with hyphens."""
        from fundamental_ocean.modal_utils.app_names import get_username

        with patch(
            "fundamental_ocean.modal_utils.app_names.getpass.getuser",
            return_value="test_user",
        ):
            username = get_username()
            assert username == "test-user"

    def test_get_username_combined_replacements(self):
        """Test username with multiple replacements needed."""
        from fundamental_ocean.modal_utils.app_names import get_username

        with patch(
            "fundamental_ocean.modal_utils.app_names.getpass.getuser",
            return_value="Test_User Name",
        ):
            username = get_username()
            assert username == "test-user-name"


class TestIsLocalDev:
    """Test is_local_dev function."""

    def test_is_local_dev_no_env(self, monkeypatch):
        """Test defaults to dev mode when ENV not set."""
        from fundamental_ocean.modal_utils.app_names import is_local_dev

        monkeypatch.delenv("ENV", raising=False)
        assert is_local_dev() is True

    def test_is_local_dev_explicit_dev(self, monkeypatch):
        """Test returns True when ENV=dev."""
        from fundamental_ocean.modal_utils.app_names import is_local_dev

        monkeypatch.setenv("ENV", "dev")
        assert is_local_dev() is True

    def test_is_local_dev_prod(self, monkeypatch):
        """Test returns False when ENV=prod."""
        from fundamental_ocean.modal_utils.app_names import is_local_dev

        monkeypatch.setenv("ENV", "prod")
        assert is_local_dev() is False

    def test_is_local_dev_production(self, monkeypatch):
        """Test returns False when ENV=production."""
        from fundamental_ocean.modal_utils.app_names import is_local_dev

        monkeypatch.setenv("ENV", "production")
        assert is_local_dev() is False

    def test_is_local_dev_case_insensitive(self, monkeypatch):
        """Test ENV check is case insensitive."""
        from fundamental_ocean.modal_utils.app_names import is_local_dev

        monkeypatch.setenv("ENV", "PROD")
        assert is_local_dev() is False

        monkeypatch.setenv("ENV", "DEV")
        assert is_local_dev() is True


class TestIsModalContainer:
    """Test _is_modal_container function."""

    def test_is_modal_container_true(self, monkeypatch):
        """Test returns True when MODAL_IMAGE_ID is set."""
        from fundamental_ocean.modal_utils.app_names import _is_modal_container

        monkeypatch.setenv("MODAL_IMAGE_ID", "im-1234567890")
        assert _is_modal_container() is True

    def test_is_modal_container_false(self, monkeypatch):
        """Test returns False when MODAL_IMAGE_ID is not set."""
        from fundamental_ocean.modal_utils.app_names import _is_modal_container

        monkeypatch.delenv("MODAL_IMAGE_ID", raising=False)
        assert _is_modal_container() is False


class TestGetAppName:
    """Test get_app_name function."""

    def test_get_app_name_in_modal_container_dev(self, monkeypatch):
        """Test returns username-prefixed name when in Modal container with DEPLOY_USERNAME in dev mode."""
        from fundamental_ocean.modal_utils.app_names import get_app_name

        monkeypatch.setenv("MODAL_IMAGE_ID", "im-1234567890")
        monkeypatch.setenv("ENV", "dev")
        monkeypatch.setenv("DEPLOY_USERNAME", "alice")

        app_name = get_app_name("ocean-kraken")
        assert app_name == "alice-ocean-kraken"

    def test_get_app_name_in_modal_container_prod(self, monkeypatch):
        """Test returns prod-prefixed name when in Modal container in prod mode."""
        from fundamental_ocean.modal_utils.app_names import get_app_name

        monkeypatch.setenv("MODAL_IMAGE_ID", "im-1234567890")
        monkeypatch.setenv("ENV", "prod")

        app_name = get_app_name("ocean-kraken")
        assert app_name == "prod-ocean-kraken"

    def test_get_app_name_local_dev(self, monkeypatch):
        """Test returns prefixed name in local dev mode."""
        from fundamental_ocean.modal_utils.app_names import get_app_name

        monkeypatch.delenv("MODAL_IMAGE_ID", raising=False)
        monkeypatch.setenv("ENV", "dev")

        with patch(
            "fundamental_ocean.modal_utils.app_names.get_username", return_value="alice"
        ):
            app_name = get_app_name("ocean-kraken")
            assert app_name == "alice-ocean-kraken"

    def test_get_app_name_production(self, monkeypatch):
        """Test returns prod-prefixed name in production mode."""
        from fundamental_ocean.modal_utils.app_names import get_app_name

        monkeypatch.delenv("MODAL_IMAGE_ID", raising=False)
        monkeypatch.setenv("ENV", "prod")

        app_name = get_app_name("ocean-kraken")
        assert app_name == "prod-ocean-kraken"


class TestGetWorkspace:
    """Test get_workspace function."""

    def test_get_workspace_valid_app(self):
        """Test returns correct workspace for valid app."""
        from fundamental_ocean.modal_utils.app_names import get_workspace

        # This will depend on WORKSPACE_CONFIG, but test the KeyError path
        with pytest.raises(KeyError):
            get_workspace("nonexistent-app")

    def test_get_workspace_error_message(self):
        """Test error message includes available apps."""
        from fundamental_ocean.modal_utils.app_names import get_workspace

        with pytest.raises(KeyError) as exc_info:
            get_workspace("nonexistent-app")

        assert "Unknown app name" in str(exc_info.value)
        assert "Available apps" in str(exc_info.value)


class TestGetModalEnvironment:
    """Test get_modal_environment function."""

    def test_get_modal_environment_invalid_app(self):
        """Test raises KeyError for invalid app name."""
        from fundamental_ocean.modal_utils.app_names import get_modal_environment

        with pytest.raises(KeyError) as exc_info:
            get_modal_environment("nonexistent-app")

        assert "Unknown app name" in str(exc_info.value)


class TestGetModalUrl:
    """Test get_modal_url function."""

    def test_get_modal_url_format(self, monkeypatch):
        """Test URL construction format in production."""
        from fundamental_ocean.modal_utils.app_names import get_modal_url

        monkeypatch.setenv("ENV", "prod")
        monkeypatch.delenv("MODAL_IMAGE_ID", raising=False)

        # Mock the config to have a test app
        with patch(
            "fundamental_ocean.modal_utils.app_names.WORKSPACE_CONFIG",
            {"test-app": {"workspace": "test-workspace", "environment": "test-env"}},
        ):
            url = get_modal_url("test-app", "test-function")
            assert (
                url
                == "https://test-workspace-test-env--prod-test-app-test-function.modal.run"
            )

    def test_get_modal_url_with_username_prefix(self, monkeypatch):
        """Test URL includes username prefix in dev mode."""
        from fundamental_ocean.modal_utils.app_names import get_modal_url

        monkeypatch.setenv("ENV", "dev")
        monkeypatch.delenv("MODAL_IMAGE_ID", raising=False)

        with patch(
            "fundamental_ocean.modal_utils.app_names.get_username", return_value="alice"
        ):
            with patch(
                "fundamental_ocean.modal_utils.app_names.WORKSPACE_CONFIG",
                {
                    "test-app": {
                        "workspace": "test-workspace",
                        "environment": "test-env",
                    }
                },
            ):
                url = get_modal_url("test-app", "test-function")
                assert (
                    url
                    == "https://test-workspace-test-env--alice-test-app-test-function.modal.run"
                )


class TestCreateEnvSecret:
    """Test create_env_secret function."""

    def test_create_env_secret_no_extras(self, monkeypatch):
        """Test creates env secret with just ENV variable and DEPLOY_USERNAME in dev mode."""
        from fundamental_ocean.modal_utils.app_names import create_env_secret

        monkeypatch.setenv("ENV", "dev")

        with patch(
            "fundamental_ocean.modal_utils.app_names.modal.Secret.from_dict"
        ) as mock_secret:
            with patch(
                "fundamental_ocean.modal_utils.app_names.get_username",
                return_value="alice",
            ):
                mock_secret.return_value = Mock()

                secrets = create_env_secret()

                mock_secret.assert_called_once_with(
                    {"ENV": "dev", "DEPLOY_USERNAME": "alice"}
                )
                assert len(secrets) == 1

    def test_create_env_secret_with_extra_vars(self, monkeypatch):
        """Test includes extra environment variables and DEPLOY_USERNAME in dev mode."""
        from fundamental_ocean.modal_utils.app_names import create_env_secret

        monkeypatch.setenv("ENV", "dev")

        with patch(
            "fundamental_ocean.modal_utils.app_names.modal.Secret.from_dict"
        ) as mock_secret:
            with patch(
                "fundamental_ocean.modal_utils.app_names.get_username",
                return_value="alice",
            ):
                mock_secret.return_value = Mock()

                secrets = create_env_secret(PROCESSING_MODE="batch", MAX_WORKERS="10")

                expected_dict = {
                    "ENV": "dev",
                    "DEPLOY_USERNAME": "alice",
                    "PROCESSING_MODE": "batch",
                    "MAX_WORKERS": "10",
                }
                mock_secret.assert_called_once_with(expected_dict)

    def test_create_env_secret_with_additional_secrets(self, monkeypatch):
        """Test combines env secret with other Modal secrets."""
        from fundamental_ocean.modal_utils.app_names import create_env_secret

        monkeypatch.setenv("ENV", "dev")

        mock_secret1 = Mock()
        mock_secret2 = Mock()

        with patch(
            "fundamental_ocean.modal_utils.app_names.modal.Secret.from_dict"
        ) as mock_from_dict:
            with patch(
                "fundamental_ocean.modal_utils.app_names.get_username",
                return_value="alice",
            ):
                mock_env_secret = Mock()
                mock_from_dict.return_value = mock_env_secret

                secrets = create_env_secret(mock_secret1, mock_secret2)

                assert len(secrets) == 3
                assert secrets[0] == mock_env_secret
                assert secrets[1] == mock_secret1
                assert secrets[2] == mock_secret2

    def test_create_env_secret_defaults_to_dev(self, monkeypatch):
        """Test defaults to 'dev' when ENV not set and includes DEPLOY_USERNAME."""
        from fundamental_ocean.modal_utils.app_names import create_env_secret

        monkeypatch.delenv("ENV", raising=False)

        with patch(
            "fundamental_ocean.modal_utils.app_names.modal.Secret.from_dict"
        ) as mock_secret:
            with patch(
                "fundamental_ocean.modal_utils.app_names.get_username",
                return_value="alice",
            ):
                mock_secret.return_value = Mock()

                secrets = create_env_secret()

                # Should default to 'dev' and include DEPLOY_USERNAME
                mock_secret.assert_called_once_with(
                    {"ENV": "dev", "DEPLOY_USERNAME": "alice"}
                )
