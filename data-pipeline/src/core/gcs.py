"""
GCS utilities for trace export and coverage tracking.

This module provides:
- GCSClient: S3-compatible client for GCS operations
- GCSCoverageTracker: Track export coverage using GCS-based storage
- Utility functions for checking GCS paths
"""

import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import pytz


class GCSClient:
    """
    S3-compatible client for GCS operations using HMAC credentials.

    Uses boto3 with GCS endpoint for S3-compatible API access.
    """

    def __init__(
        self,
        access_key: Optional[str] = None,
        secret_key: Optional[str] = None,
    ):
        """
        Initialize GCS client.

        Args:
            access_key: GCS HMAC access key (or from env GCS_ACCESS_KEY_ID)
            secret_key: GCS HMAC secret key (or from env GCS_SECRET_ACCESS_KEY)
        """
        self.access_key = access_key or os.environ.get("GCS_ACCESS_KEY_ID")
        self.secret_key = secret_key or os.environ.get("GCS_SECRET_ACCESS_KEY")
        self._client = None

    @property
    def client(self):
        """Lazy initialization of boto3 client."""
        if self._client is None:
            import boto3
            from botocore.config import Config

            # GCS requires specific configuration to work with boto3:
            # - signature_version s3v4 for HMAC authentication
            # - s3 addressing_style "path" (not virtual hosted)
            # - Disable payload signing to avoid SignatureDoesNotMatch errors
            # - Disable checksum calculation (MD5/CRC) which GCS doesn't support via boto3
            self._client = boto3.client(
                "s3",
                endpoint_url="https://storage.googleapis.com",
                aws_access_key_id=self.access_key,
                aws_secret_access_key=self.secret_key,
                config=Config(
                    signature_version="s3v4",
                    s3={
                        "addressing_style": "path",
                        "payload_signing_enabled": False,
                    },
                    request_checksum_calculation="when_required",
                    response_checksum_validation="when_required",
                ),
            )
        return self._client

    def object_exists(self, bucket: str, key: str) -> bool:
        """
        Check if an object exists in GCS.

        Args:
            bucket: Bucket name
            key: Object key

        Returns:
            True if object exists, False otherwise
        """
        try:
            self.client.head_object(Bucket=bucket, Key=key)
            return True
        except Exception:
            return False

    def prefix_exists(self, bucket: str, prefix: str) -> bool:
        """
        Check if any objects exist with the given prefix.

        Args:
            bucket: Bucket name
            prefix: Key prefix to check

        Returns:
            True if any objects exist with prefix, False otherwise
        """
        try:
            response = self.client.list_objects_v2(
                Bucket=bucket, Prefix=prefix, MaxKeys=1
            )
            return response.get("KeyCount", 0) > 0
        except Exception:
            return False

    def get_object(self, bucket: str, key: str) -> Optional[bytes]:
        """
        Get object contents from GCS.

        Args:
            bucket: Bucket name
            key: Object key

        Returns:
            Object contents as bytes, or None if not found
        """
        try:
            response = self.client.get_object(Bucket=bucket, Key=key)
            return response["Body"].read()
        except Exception:
            return None

    def put_object(
        self,
        bucket: str,
        key: str,
        body: bytes,
        content_type: str = "application/octet-stream",
    ) -> bool:
        """
        Put object to GCS.

        Args:
            bucket: Bucket name
            key: Object key
            body: Object contents
            content_type: Content type header

        Returns:
            True if successful, False otherwise
        """
        try:
            self.client.put_object(
                Bucket=bucket,
                Key=key,
                Body=body,
                ContentType=content_type,
            )
            return True
        except Exception as e:
            print(f"Warning: Failed to put object to GCS: {e}")
            return False

    def list_objects(
        self, bucket: str, prefix: str, max_keys: int = 1000
    ) -> List[Dict[str, Any]]:
        """
        List objects in GCS with prefix.

        Args:
            bucket: Bucket name
            prefix: Key prefix
            max_keys: Maximum number of keys to return

        Returns:
            List of object metadata dictionaries
        """
        try:
            response = self.client.list_objects_v2(
                Bucket=bucket, Prefix=prefix, MaxKeys=max_keys
            )
            return response.get("Contents", [])
        except Exception:
            return []


class GCSCoverageTracker:
    """
    Track export coverage using GCS-based storage.

    Coverage files are stored in GCS at:
        gs://{bucket}/langsmith-traces/production/coverage/{project_name}/{date}.json

    Each date file contains the export records for hours on that date.
    """

    def __init__(
        self,
        project_name: str,
        bucket_name: str,
        gcs_access_key: Optional[str] = None,
        gcs_secret_key: Optional[str] = None,
        base_prefix: str = "langsmith-traces/production/coverage",
    ):
        """
        Initialize GCS-based coverage tracker.

        Args:
            project_name: Project name (e.g., "longcut-web")
            bucket_name: GCS bucket name
            gcs_access_key: GCS HMAC access key (or from env)
            gcs_secret_key: GCS HMAC secret key (or from env)
            base_prefix: Base prefix for coverage files
        """
        self.project_name = project_name
        self.bucket_name = bucket_name
        self.base_prefix = f"{base_prefix}/{project_name}"
        self.gcs_client = GCSClient(gcs_access_key, gcs_secret_key)

        # Local cache of loaded date files
        self._cache: Dict[str, Dict] = {}

    def _get_gcs_path(self, date_str: str) -> str:
        """Get GCS path for a date's coverage file."""
        return f"{self.base_prefix}/{date_str}.json"

    def _load_date_coverage(self, date_str: str) -> Dict:
        """Load coverage data for a specific date from GCS."""
        if date_str in self._cache:
            return self._cache[date_str]

        gcs_path = self._get_gcs_path(date_str)
        data = self.gcs_client.get_object(self.bucket_name, gcs_path)

        if data:
            try:
                parsed = json.loads(data.decode("utf-8"))
                self._cache[date_str] = parsed
                return parsed
            except Exception:
                pass

        # File doesn't exist or error reading
        default_data = {
            "project_name": self.project_name,
            "date": date_str,
            "exported_hours": {},
            "last_updated": None,
        }
        self._cache[date_str] = default_data
        return default_data

    def _save_date_coverage(self, date_str: str):
        """Save coverage data for a specific date to GCS."""
        if date_str not in self._cache:
            return

        data = self._cache[date_str]
        data["last_updated"] = datetime.now(timezone.utc).isoformat()
        gcs_path = self._get_gcs_path(date_str)

        self.gcs_client.put_object(
            self.bucket_name,
            gcs_path,
            json.dumps(data, indent=2).encode("utf-8"),
            content_type="application/json",
        )

    def _get_date_str(self, dt: datetime) -> str:
        """Get date string from datetime (in PST)."""
        pst = pytz.timezone("America/Los_Angeles")
        if dt.tzinfo is None:
            dt = pst.localize(dt)
        else:
            dt = dt.astimezone(pst)
        return dt.strftime("%Y-%m-%d")

    def is_hour_exported(self, start_time: datetime) -> Optional[Dict]:
        """
        Check if an hour has already been exported.

        Args:
            start_time: Hour start time

        Returns:
            Export metadata if exists, None otherwise
        """
        date_str = self._get_date_str(start_time)
        data = self._load_date_coverage(date_str)
        hour_key = start_time.isoformat()
        return data["exported_hours"].get(hour_key)

    def mark_hour_exported(
        self, start_time: datetime, end_time: datetime, export_result: Dict
    ):
        """
        Mark an hour as exported.

        Args:
            start_time: Hour start time
            end_time: Hour end time
            export_result: Export result dictionary
        """
        date_str = self._get_date_str(start_time)
        data = self._load_date_coverage(date_str)

        hour_key = start_time.isoformat()
        data["exported_hours"][hour_key] = {
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "export_id": export_result.get("export_id"),
            "status": export_result.get("status"),
            "time_range": export_result.get("time_range"),
            "gcs_path": export_result.get("gcs_path"),
            "exported_at": datetime.now(timezone.utc).isoformat(),
        }

        self._save_date_coverage(date_str)

    def get_coverage_stats(self) -> Dict:
        """Get coverage statistics from cached data."""
        total = 0
        completed = 0
        skipped = 0

        for date_data in self._cache.values():
            for hour_info in date_data.get("exported_hours", {}).values():
                total += 1
                if hour_info.get("status") == "completed":
                    completed += 1
                elif hour_info.get("status") == "skipped":
                    skipped += 1

        return {
            "total_hours_tracked": total,
            "completed": completed,
            "skipped": skipped,
        }

    def preload_date_range(self, start_date: datetime, end_date: datetime):
        """
        Preload coverage data for a date range.

        Args:
            start_date: Start date
            end_date: End date
        """
        current = start_date
        dates_to_load = set()

        while current < end_date:
            date_str = self._get_date_str(current)
            dates_to_load.add(date_str)
            current += timedelta(days=1)

        print(f"Loading coverage data for {len(dates_to_load)} dates from GCS...")
        for date_str in sorted(dates_to_load):
            self._load_date_coverage(date_str)


def check_gcs_prefix_exists(
    bucket_name: str,
    prefix: str,
    gcs_access_key: Optional[str] = None,
    gcs_secret_key: Optional[str] = None,
) -> bool:
    """
    Check if any objects exist in GCS with the given prefix.

    Args:
        bucket_name: GCS bucket name
        prefix: Key prefix to check
        gcs_access_key: GCS HMAC access key (or from env)
        gcs_secret_key: GCS HMAC secret key (or from env)

    Returns:
        True if any objects exist with prefix, False otherwise
    """
    client = GCSClient(gcs_access_key, gcs_secret_key)
    return client.prefix_exists(bucket_name, prefix)


def format_time_range(start_time: datetime) -> str:
    """
    Format a start time into time range string for directory naming.

    Args:
        start_time: Hour start time (should be timezone-aware)

    Returns:
        Time range string like "2025-11-25_00-01"
    """
    pst = pytz.timezone("America/Los_Angeles")
    if start_time.tzinfo is None:
        start_pst = pst.localize(start_time)
    else:
        start_pst = start_time.astimezone(pst)

    end_pst = start_pst + timedelta(hours=1)
    return f"{start_pst.strftime('%Y-%m-%d_%H')}-{end_pst.strftime('%H')}"


def get_export_id_from_gcs(
    bucket_name: str,
    prefix: str,
    gcs_access_key: Optional[str] = None,
    gcs_secret_key: Optional[str] = None,
) -> List[str]:
    """
    Extract all export_ids from GCS directory structure.

    The LangSmith bulk export creates directories like:
        {prefix}/export_id={uuid}/tenant_id={uuid}/...

    There may be multiple export_ids if the same hour was exported multiple times
    (e.g., from retries or re-runs).

    Args:
        bucket_name: GCS bucket name
        prefix: Key prefix (e.g., "langsmith-traces/production/longcut-web/2025-12-03_13-14")
        gcs_access_key: GCS HMAC access key (or from env)
        gcs_secret_key: GCS HMAC secret key (or from env)

    Returns:
        List of export ID strings found (may be empty)
    """
    client = GCSClient(gcs_access_key, gcs_secret_key)

    # List objects to find export_id directories
    # Use more keys to ensure we find all export_ids
    objects = client.list_objects(bucket_name, prefix, max_keys=100)

    export_ids = set()
    for obj in objects:
        key = obj.get("Key", "")
        # Look for export_id= pattern in the path
        # Example: langsmith-traces/production/longcut-web/2025-12-03_13-14/export_id=8d01ea08-bc61-4405-be14-2b1b585c8299/...
        parts = key.split("/")
        for part in parts:
            if part.startswith("export_id="):
                export_ids.add(part.replace("export_id=", ""))

    return list(export_ids)


def verify_export_status_via_api(
    export_id: str,
    api_key: Optional[str] = None,
    tenant_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Verify the status of an export job via LangSmith API.

    Args:
        export_id: Export ID to check
        api_key: LangSmith API key (or from env LANGSMITH_API_KEY)
        tenant_id: Tenant ID (or from env PROD_WORKSPACE_ID)

    Returns:
        Dict with 'status' and optional 'error' keys
        Status values: "Completed", "Running", "Pending", "Failed", "Cancelled", "Unknown", "Error"
    """
    import requests

    api_key = api_key or os.environ.get("LANGSMITH_API_KEY")
    tenant_id = tenant_id or os.environ.get("PROD_WORKSPACE_ID")

    if not api_key:
        return {"status": "Error", "error": "LANGSMITH_API_KEY not set"}

    headers = {
        "X-API-Key": api_key,
        "Content-Type": "application/json",
    }
    if tenant_id:
        headers["X-Tenant-Id"] = tenant_id

    try:
        url = f"https://api.smith.langchain.com/api/v1/bulk-exports/{export_id}"
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()

        export_data = response.json()
        return {
            "status": export_data.get("status", "Unknown"),
            "export_id": export_id,
            "created_at": export_data.get("created_at"),
            "updated_at": export_data.get("updated_at"),
        }
    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 404:
            return {"status": "NotFound", "error": f"Export {export_id} not found"}
        return {"status": "Error", "error": str(e)}
    except Exception as e:
        return {"status": "Error", "error": str(e)}


def check_gcs_export_completed(
    bucket_name: str,
    prefix: str,
    api_key: Optional[str] = None,
    tenant_id: Optional[str] = None,
    gcs_access_key: Optional[str] = None,
    gcs_secret_key: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Check if a GCS export exists AND is verified as completed via LangSmith API.

    This is the recommended way to check if an hour has been successfully exported,
    as it verifies both that files exist in GCS AND that the export job completed.

    If multiple exports exist for the same hour (e.g., from retries), all are checked
    and the result reflects whether ANY export was verified as completed.

    Args:
        bucket_name: GCS bucket name
        prefix: Key prefix (e.g., "langsmith-traces/production/longcut-web/2025-12-03_13-14")
        api_key: LangSmith API key (or from env)
        tenant_id: Tenant ID (or from env)
        gcs_access_key: GCS HMAC access key (or from env)
        gcs_secret_key: GCS HMAC secret key (or from env)

    Returns:
        Dict with:
        - 'exists': bool - whether files exist in GCS
        - 'verified': bool - whether ANY export was verified as Completed
        - 'export_id': str - the verified export ID (or first found if none verified)
        - 'export_ids': list - all export IDs found
        - 'statuses': dict - mapping of export_id to status
        - 'status': str - status of the verified/first export
        - 'error': str - error message if any
    """
    result = {
        "exists": False,
        "verified": False,
        "export_id": None,
        "export_ids": [],
        "statuses": {},
        "status": None,
        "error": None,
    }

    # Check if files exist in GCS
    if not check_gcs_prefix_exists(bucket_name, prefix, gcs_access_key, gcs_secret_key):
        return result

    result["exists"] = True

    # Extract all export_ids from directory structure
    export_ids = get_export_id_from_gcs(
        bucket_name, prefix, gcs_access_key, gcs_secret_key
    )

    if not export_ids:
        result["error"] = "Could not extract export_id from GCS path"
        return result

    result["export_ids"] = export_ids

    # Verify status for each export_id
    verified_export_id = None
    for export_id in export_ids:
        api_result = verify_export_status_via_api(export_id, api_key, tenant_id)
        status = api_result.get("status")
        result["statuses"][export_id] = status

        if status == "Completed" and not verified_export_id:
            # Found a completed export
            verified_export_id = export_id
            result["verified"] = True
            result["export_id"] = export_id
            result["status"] = status

    # If no completed export found, use the first one for reporting
    if not verified_export_id and export_ids:
        first_export_id = export_ids[0]
        result["export_id"] = first_export_id
        result["status"] = result["statuses"].get(first_export_id)

    return result
