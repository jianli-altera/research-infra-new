"""
Microsoft Graph API client for file operations.

Provides upload and download functionality for OneDrive/SharePoint files
using the Microsoft Graph REST API.

See: https://learn.microsoft.com/en-us/graph/api/driveitem-put-content

Environment Variables:
    AZURE_CLIENT_ID: Azure AD application client ID
    AZURE_CLIENT_SECRET: Azure AD application client secret
    AZURE_TENANT_ID: Azure AD tenant ID
    AZURE_USER_ID: User ID or UPN (email) for app-only auth (required for client credentials flow)
"""

import logging
from typing import Optional

import httpx
import msal
from pydantic import BaseModel

from webenv.server.excel.constants import (
    AZURE_CLIENT_ID,
    AZURE_CLIENT_SECRET,
    AZURE_TENANT_ID,
    AZURE_USER_ID,
    GRAPH_API_BASE,
)

logging.basicConfig(level=logging.INFO)

# Maximum file size for simple upload (250 MB)
MAX_SIMPLE_UPLOAD_SIZE = 250 * 1024 * 1024


class DriveItem(BaseModel):
    """Represents a file/folder in OneDrive/SharePoint."""

    id: str
    name: str
    size: Optional[int] = None
    web_url: Optional[str] = None
    download_url: Optional[str] = None


class User(BaseModel):
    """Represents a Microsoft 365 user."""

    id: str
    display_name: str
    user_principal_name: str  # Usually the email
    mail: Optional[str] = None


class GraphAPIError(Exception):
    """Exception raised for Graph API errors."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        self.message = message
        self.status_code = status_code
        super().__init__(self.message)


def _get_user_id() -> str:
    """Get the user ID from environment variable."""
    if not AZURE_USER_ID:
        raise GraphAPIError(
            "AZURE_USER_ID not set. App-only authentication requires a user ID or UPN (email). "
            "Set AZURE_USER_ID environment variable."
        )
    return AZURE_USER_ID


def get_token() -> str:
    """
    Acquire an access token using MSAL client credentials flow.

    Returns:
        Access token string

    Raises:
        GraphAPIError: If credentials are not set or token acquisition fails
    """
    if not all([AZURE_CLIENT_ID, AZURE_CLIENT_SECRET, AZURE_TENANT_ID]):
        raise GraphAPIError(
            "Azure credentials not set. Required environment variables: "
            "AZURE_CLIENT_ID, AZURE_CLIENT_SECRET, AZURE_TENANT_ID"
        )

    app = msal.ConfidentialClientApplication(
        AZURE_CLIENT_ID,
        authority=f"https://login.microsoftonline.com/{AZURE_TENANT_ID}",
        client_credential=AZURE_CLIENT_SECRET,
    )

    result = app.acquire_token_for_client(
        scopes=["https://graph.microsoft.com/.default"]
    )

    if "access_token" in result:
        return result["access_token"]

    error = result.get("error", "Unknown error")
    error_description = result.get("error_description", "")
    raise GraphAPIError(f"Failed to acquire token: {error} - {error_description}")


async def list_users(token: str) -> list[User]:
    """
    List all users in the tenant.

    Args:
        token: Graph API access token

    Returns:
        List of User objects

    Raises:
        GraphAPIError: If request fails
    """
    url = f"{GRAPH_API_BASE}/users"
    headers = {"Authorization": f"Bearer {token}"}

    async with httpx.AsyncClient() as client:
        response = await client.get(url, headers=headers, timeout=30.0)

        if response.status_code != 200:
            error_detail = response.text
            try:
                error_json = response.json()
                if "error" in error_json:
                    error_detail = error_json["error"].get("message", error_detail)
            except Exception:
                pass
            raise GraphAPIError(
                f"Failed to list users: {error_detail}",
                status_code=response.status_code,
            )

        data = response.json()
        users = []
        for user_data in data.get("value", []):
            users.append(
                User(
                    id=user_data["id"],
                    display_name=user_data.get("displayName", ""),
                    user_principal_name=user_data.get("userPrincipalName", ""),
                    mail=user_data.get("mail"),
                )
            )
        return users


async def get_user_by_email(token: str, email: str) -> User:
    """
    Get a user by their email address (UPN).

    Args:
        token: Graph API access token
        email: User's email address

    Returns:
        User object

    Raises:
        GraphAPIError: If request fails or user not found
    """
    url = f"{GRAPH_API_BASE}/users/{email}"
    headers = {"Authorization": f"Bearer {token}"}

    async with httpx.AsyncClient() as client:
        response = await client.get(url, headers=headers, timeout=30.0)

        if response.status_code != 200:
            error_detail = response.text
            try:
                error_json = response.json()
                if "error" in error_json:
                    error_detail = error_json["error"].get("message", error_detail)
            except Exception:
                pass
            raise GraphAPIError(
                f"Failed to get user: {error_detail}",
                status_code=response.status_code,
            )

        data = response.json()
        return User(
            id=data["id"],
            display_name=data.get("displayName", ""),
            user_principal_name=data.get("userPrincipalName", ""),
            mail=data.get("mail"),
        )


async def upload_file(
    token: str,
    file_content: bytes,
    filename: str,
    folder_path: str = "root",
    drive_id: Optional[str] = None,
    content_type: str = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
) -> DriveItem:
    """
    Upload a file to OneDrive using the Graph API.

    Uses simple upload for files <= 250MB.

    Args:
        token: Graph API access token
        file_content: Raw bytes of the file
        filename: Name for the uploaded file
        folder_path: Path within the drive (default: root)
        drive_id: Specific drive ID (default: user's OneDrive from AZURE_USER_ID)
        content_type: MIME type of the file

    Returns:
        DriveItem with file metadata including web_url for sharing

    Raises:
        GraphAPIError: If upload fails
    """
    if len(file_content) > MAX_SIMPLE_UPLOAD_SIZE:
        raise GraphAPIError(
            f"File size ({len(file_content)} bytes) exceeds maximum for simple upload "
            f"({MAX_SIMPLE_UPLOAD_SIZE} bytes). Use resumable upload for larger files."
        )

    # Build the upload URL
    if drive_id:
        if folder_path == "root":
            url = f"{GRAPH_API_BASE}/drives/{drive_id}/root:/{filename}:/content"
        else:
            url = f"{GRAPH_API_BASE}/drives/{drive_id}/root:/{folder_path}/{filename}:/content"
    else:
        user_id = _get_user_id()
        if folder_path == "root":
            url = f"{GRAPH_API_BASE}/users/{user_id}/drive/root:/{filename}:/content"
        else:
            url = f"{GRAPH_API_BASE}/users/{user_id}/drive/root:/{folder_path}/{filename}:/content"

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": content_type,
    }

    async with httpx.AsyncClient() as client:
        response = await client.put(
            url,
            content=file_content,
            headers=headers,
            timeout=60.0,
        )

        if response.status_code not in (200, 201):
            error_detail = response.text
            try:
                error_json = response.json()
                if "error" in error_json:
                    error_detail = error_json["error"].get("message", error_detail)
            except Exception:
                pass
            raise GraphAPIError(
                f"Upload failed: {error_detail}",
                status_code=response.status_code,
            )

        data = response.json()
        return DriveItem(
            id=data["id"],
            name=data["name"],
            size=data.get("size"),
            web_url=data.get("webUrl"),
        )


async def download_file(
    token: str,
    item_id: str,
    drive_id: Optional[str] = None,
) -> bytes:
    """
    Download a file from OneDrive using the Graph API.

    Args:
        token: Graph API access token
        item_id: The driveItem ID of the file
        drive_id: Specific drive ID (default: user's OneDrive from AZURE_USER_ID)

    Returns:
        Raw bytes of the file content

    Raises:
        GraphAPIError: If download fails
    """
    # Build the download URL
    if drive_id:
        url = f"{GRAPH_API_BASE}/drives/{drive_id}/items/{item_id}/content"
    else:
        user_id = _get_user_id()
        url = f"{GRAPH_API_BASE}/users/{user_id}/drive/items/{item_id}/content"

    headers = {
        "Authorization": f"Bearer {token}",
    }

    async with httpx.AsyncClient(follow_redirects=True) as client:
        response = await client.get(
            url,
            headers=headers,
            timeout=120.0,
        )

        if response.status_code != 200:
            error_detail = response.text
            try:
                error_json = response.json()
                if "error" in error_json:
                    error_detail = error_json["error"].get("message", error_detail)
            except Exception:
                pass
            raise GraphAPIError(
                f"Download failed: {error_detail}",
                status_code=response.status_code,
            )

        return response.content


async def get_download_url(
    token: str,
    item_id: str,
    drive_id: Optional[str] = None,
) -> str:
    """
    Get a pre-authenticated download URL for a file.

    The returned URL is temporary and can be shared for direct download.

    Args:
        token: Graph API access token
        item_id: The driveItem ID of the file
        drive_id: Specific drive ID (default: user's OneDrive from AZURE_USER_ID)

    Returns:
        Pre-authenticated download URL

    Raises:
        GraphAPIError: If request fails
    """
    # Request the downloadUrl property
    if drive_id:
        url = f"{GRAPH_API_BASE}/drives/{drive_id}/items/{item_id}?select=id,name,@microsoft.graph.downloadUrl"
    else:
        user_id = _get_user_id()
        url = f"{GRAPH_API_BASE}/users/{user_id}/drive/items/{item_id}?select=id,name,@microsoft.graph.downloadUrl"

    headers = {
        "Authorization": f"Bearer {token}",
    }

    async with httpx.AsyncClient() as client:
        response = await client.get(
            url,
            headers=headers,
            timeout=30.0,
        )

        if response.status_code != 200:
            error_detail = response.text
            try:
                error_json = response.json()
                if "error" in error_json:
                    error_detail = error_json["error"].get("message", error_detail)
            except Exception:
                pass
            raise GraphAPIError(
                f"Failed to get download URL: {error_detail}",
                status_code=response.status_code,
            )

        data = response.json()
        download_url = data.get("@microsoft.graph.downloadUrl")
        if not download_url:
            raise GraphAPIError("No download URL returned by Graph API")

        return download_url


async def get_file_metadata(
    token: str,
    item_id: str,
    drive_id: Optional[str] = None,
) -> DriveItem:
    """
    Get metadata for a file in OneDrive.

    Args:
        token: Graph API access token
        item_id: The driveItem ID of the file
        drive_id: Specific drive ID (default: user's OneDrive from AZURE_USER_ID)

    Returns:
        DriveItem with file metadata

    Raises:
        GraphAPIError: If request fails
    """
    if drive_id:
        url = f"{GRAPH_API_BASE}/drives/{drive_id}/items/{item_id}"
    else:
        user_id = _get_user_id()
        url = f"{GRAPH_API_BASE}/users/{user_id}/drive/items/{item_id}"

    headers = {
        "Authorization": f"Bearer {token}",
    }

    async with httpx.AsyncClient() as client:
        response = await client.get(
            url,
            headers=headers,
            timeout=30.0,
        )

        if response.status_code != 200:
            error_detail = response.text
            try:
                error_json = response.json()
                if "error" in error_json:
                    error_detail = error_json["error"].get("message", error_detail)
            except Exception:
                pass
            raise GraphAPIError(
                f"Failed to get file metadata: {error_detail}",
                status_code=response.status_code,
            )

        data = response.json()
        return DriveItem(
            id=data["id"],
            name=data["name"],
            size=data.get("size"),
            web_url=data.get("webUrl"),
            download_url=data.get("@microsoft.graph.downloadUrl"),
        )


async def delete_file(
    token: str,
    item_id: str,
    drive_id: Optional[str] = None,
) -> None:
    """
    Delete a file from OneDrive using the Graph API.

    Args:
        token: Graph API access token
        item_id: The driveItem ID of the file to delete
        drive_id: Specific drive ID (default: user's OneDrive from AZURE_USER_ID)

    Raises:
        GraphAPIError: If deletion fails
    """
    if drive_id:
        url = f"{GRAPH_API_BASE}/drives/{drive_id}/items/{item_id}"
    else:
        user_id = _get_user_id()
        url = f"{GRAPH_API_BASE}/users/{user_id}/drive/items/{item_id}"

    headers = {
        "Authorization": f"Bearer {token}",
    }

    async with httpx.AsyncClient() as client:
        response = await client.delete(
            url,
            headers=headers,
            timeout=30.0,
        )

        if response.status_code != 204:
            error_detail = response.text
            try:
                error_json = response.json()
                if "error" in error_json:
                    error_detail = error_json["error"].get("message", error_detail)
            except Exception:
                pass
            raise GraphAPIError(
                f"Delete failed: {error_detail}",
                status_code=response.status_code,
            )
