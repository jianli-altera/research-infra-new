"""
Credential management for LangSmith trace tools.
"""

import os
from typing import Optional, Tuple


def get_gcs_credentials() -> Tuple[Optional[str], Optional[str]]:
    """
    Get GCS HMAC credentials from environment variables.

    Returns:
        Tuple of (access_key, secret_key)

    Environment variables:
        GCS_ACCESS_KEY_ID: GCS HMAC access key
        GCS_SECRET_ACCESS_KEY: GCS HMAC secret key
    """
    return (
        os.getenv("GCS_ACCESS_KEY_ID"),
        os.getenv("GCS_SECRET_ACCESS_KEY"),
    )


def get_langsmith_credentials() -> Tuple[Optional[str], Optional[str]]:
    """
    Get LangSmith API credentials from environment variables.

    Returns:
        Tuple of (api_key, tenant_id)

    Environment variables:
        LANGSMITH_API_KEY: LangSmith API key
        LANGSMITH_TENANT_ID: LangSmith tenant ID
    """
    return (
        os.getenv("LANGSMITH_API_KEY"),
        os.getenv("LANGSMITH_TENANT_ID"),
    )


def get_aws_credentials() -> Tuple[Optional[str], Optional[str]]:
    """
    Get AWS credentials from environment variables.

    Returns:
        Tuple of (access_key_id, secret_access_key)

    Environment variables:
        AWS_ACCESS_KEY_ID: AWS access key ID
        AWS_SECRET_ACCESS_KEY: AWS secret access key
    """
    return (
        os.getenv("AWS_ACCESS_KEY_ID"),
        os.getenv("AWS_SECRET_ACCESS_KEY"),
    )


def validate_credentials(
    access_key: Optional[str],
    secret_key: Optional[str],
    credential_type: str = "credentials",
) -> Tuple[str, str]:
    """
    Validate that credentials are provided.

    Args:
        access_key: Access key (or None)
        secret_key: Secret key (or None)
        credential_type: Type of credentials for error message

    Returns:
        Tuple of (access_key, secret_key) if valid

    Raises:
        ValueError: If credentials are missing
    """
    if not access_key or not secret_key:
        raise ValueError(
            f"{credential_type} required. "
            f"Provide via arguments or environment variables."
        )

    return access_key, secret_key
