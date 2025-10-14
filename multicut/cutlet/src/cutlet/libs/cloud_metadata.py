"""
Cloud metadata detection utilities

Detects instance metadata from AWS, GCP, Azure, etc.
# NOTE: GCP and Azure are not used yet.
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)


def get_aws_instance_id() -> Optional[str]:
    """
    Get AWS EC2 instance ID using IMDSv2 (more secure)

    Falls back to IMDSv1 if v2 fails.

    Returns:
        Instance ID like "i-1234567890abcdef0" or None
    """
    try:
        import httpx

        # Try IMDSv2 first (more secure)
        try:
            # Step 1: Get session token
            token_response = httpx.put(
                "http://169.254.169.254/latest/api/token",
                headers={"X-aws-ec2-metadata-token-ttl-seconds": "21600"},
                timeout=1.0,
            )
            if token_response.status_code == 200:
                token = token_response.text

                # Step 2: Use token to get instance ID
                response = httpx.get(
                    "http://169.254.169.254/latest/meta-data/instance-id",
                    headers={"X-aws-ec2-metadata-token": token},
                    timeout=1.0,
                )
                if response.status_code == 200:
                    instance_id = response.text.strip()
                    logger.info(f"Detected AWS instance ID (IMDSv2): {instance_id}")
                    return instance_id
        except Exception as e:
            logger.debug(f"IMDSv2 failed, trying IMDSv1: {e}")

        # Fall back to IMDSv1
        response = httpx.get(
            "http://169.254.169.254/latest/meta-data/instance-id",
            timeout=1.0,
        )
        if response.status_code == 200:
            instance_id = response.text.strip()
            logger.info(f"Detected AWS instance ID (IMDSv1): {instance_id}")
            return instance_id

    except Exception as e:
        logger.debug(f"Not running on AWS EC2: {e}")

    return None


def get_gcp_instance_id() -> Optional[str]:
    """
    Get GCP Compute Engine instance ID

    Returns:
        Instance ID like "1234567890123456789" or None
    """
    try:
        import httpx

        response = httpx.get(
            "http://metadata.google.internal/computeMetadata/v1/instance/id",
            headers={"Metadata-Flavor": "Google"},
            timeout=1.0,
        )
        if response.status_code == 200:
            instance_id = response.text.strip()
            logger.info(f"Detected GCP instance ID: {instance_id}")
            return instance_id

    except Exception as e:
        logger.debug(f"Not running on GCP: {e}")

    return None


def get_azure_vm_id() -> Optional[str]:
    """
    Get Azure VM ID

    Returns:
        VM ID or None
    """
    try:
        import httpx

        response = httpx.get(
            "http://169.254.169.254/metadata/instance/compute/vmId",
            headers={"Metadata": "true"},
            params={"api-version": "2021-02-01", "format": "text"},
            timeout=1.0,
        )
        if response.status_code == 200:
            vm_id = response.text.strip()
            logger.info(f"Detected Azure VM ID: {vm_id}")
            return vm_id

    except Exception as e:
        logger.debug(f"Not running on Azure: {e}")

    return None


def get_cloud_instance_id() -> Optional[tuple[str, str]]:
    """
    Auto-detect cloud provider and get instance ID

    Tries AWS, GCP, Azure in order.

    Returns:
        Tuple of (cloud_provider, instance_id) or None
        Examples:
            ("aws", "i-1234567890abcdef0")
            ("gcp", "1234567890123456789")
            ("azure", "12345678-1234-1234-1234-123456789012")
    """
    # Try AWS first (most common)
    aws_id = get_aws_instance_id()
    if aws_id:
        return ("aws", aws_id)

    # Try GCP
    gcp_id = get_gcp_instance_id()
    if gcp_id:
        return ("gcp", gcp_id)

    # Try Azure
    azure_id = get_azure_vm_id()
    if azure_id:
        return ("azure", azure_id)

    logger.debug("Not running on any detected cloud provider")
    return None


def get_aws_metadata(key: str) -> Optional[str]:
    """
    Get AWS EC2 metadata using IMDSv2 (more secure)

    Args:
        key: Metadata key (e.g., 'instance-type', 'placement/availability-zone')

    Returns:
        Metadata value or None
    """
    try:
        import httpx

        # Try IMDSv2 first
        try:
            # Get session token
            token_response = httpx.put(
                "http://169.254.169.254/latest/api/token",
                headers={"X-aws-ec2-metadata-token-ttl-seconds": "21600"},
                timeout=1.0,
            )
            if token_response.status_code == 200:
                token = token_response.text

                # Use token to get metadata
                response = httpx.get(
                    f"http://169.254.169.254/latest/meta-data/{key}",
                    headers={"X-aws-ec2-metadata-token": token},
                    timeout=1.0,
                )
                if response.status_code == 200:
                    return response.text.strip()
        except Exception as e:
            logger.debug(f"IMDSv2 failed for {key}, trying IMDSv1: {e}")

        # Fall back to IMDSv1
        response = httpx.get(
            f"http://169.254.169.254/latest/meta-data/{key}",
            timeout=1.0,
        )
        if response.status_code == 200:
            return response.text.strip()

    except Exception as e:
        logger.debug(f"Failed to get AWS metadata {key}: {e}")

    return None


def get_vm_metadata() -> dict:
    """
    Get comprehensive VM metadata including cloud provider, instance type, region

    Returns:
        Dictionary with:
        - provider: "aws", "gcp", "azure", or "local"
        - instance_type: Instance type/size or "unknown"
        - region: Region/zone or "unknown"
        - availability_zone: AZ or "unknown"
    """
    metadata = {
        "provider": "local",
        "instance_type": "unknown",
        "region": "unknown",
        "availability_zone": "unknown",
    }

    # Try AWS
    aws_id = get_aws_instance_id()
    if aws_id:
        metadata["provider"] = "aws"

        # Get instance type
        instance_type = get_aws_metadata("instance-type")
        if instance_type:
            metadata["instance_type"] = instance_type

        # Get availability zone (e.g., us-west-1a)
        az = get_aws_metadata("placement/availability-zone")
        if az:
            metadata["availability_zone"] = az
            # Extract region from AZ (remove last character)
            metadata["region"] = az[:-1]

        logger.info(f"AWS metadata: {metadata}")
        return metadata

    # Try GCP
    gcp_id = get_gcp_instance_id()
    if gcp_id:
        metadata["provider"] = "gcp"
        # TODO: Add GCP metadata extraction if needed
        return metadata

    # Try Azure
    azure_id = get_azure_vm_id()
    if azure_id:
        metadata["provider"] = "azure"
        # TODO: Add Azure metadata extraction if needed
        return metadata

    # Local/unknown
    return metadata


def get_vm_id() -> str:
    """
    Get VM ID with intelligent fallback

    Priority:
    1. Cloud metadata (aws-*, gcp-*, azure-*)
    2. Hostname

    Returns:
        VM ID string (never None)
    """
    # Try cloud detection
    cloud_info = get_cloud_instance_id()
    if cloud_info:
        provider, instance_id = cloud_info
        vm_id = f"{provider}-{instance_id}"
        logger.info(f"Using cloud VM ID: {vm_id}")
        return vm_id

    # Fall back to hostname
    import socket

    hostname = socket.gethostname()
    logger.info(f"Using hostname as VM ID: {hostname}")
    # not any cloud provider, so we use local-hostname
    return f"local-{hostname}"
