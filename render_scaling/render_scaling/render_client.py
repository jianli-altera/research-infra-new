"""Render API client for managing environments and resources."""

import logging
import os
import re
from typing import Any

import httpx
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

logger = logging.getLogger(__name__)


class RenderAPIError(Exception):
    """Exception raised for Render API errors."""

    pass


class RenderClient:
    """Client for interacting with Render API."""

    BASE_URL = "https://api.render.com/v1"

    # Constants for longcut benchmark project
    PROJECT_ID = "prj-d2r2smt6ubrc73e59sqg"
    ENV_GROUP_ID = "evg-d36arj6mcj7s73ddh8eg"
    REGION = "oregon"
    REPO = "https://github.com/lyfegame/longcut"

    def __init__(self):
        """Initialize the Render API client."""
        self.api_key = os.environ.get("RENDER_API_KEY")
        if not self.api_key:
            raise ValueError("RENDER_API_KEY environment variable is required")

        # Owner ID is required (workspace ID)
        self.owner_id = os.environ.get("RENDER_OWNER_ID")
        if not self.owner_id:
            raise ValueError("RENDER_OWNER_ID environment variable is required")

        # GitHub token for Docker build secrets (optional but needed for private repos)
        self.github_token = os.environ.get("GITHUB_TOKEN")

        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def _request(self, method: str, endpoint: str, **kwargs) -> Any:
        """Make an HTTP request to the Render API."""
        url = f"{self.BASE_URL}{endpoint}"

        # Log request
        logger.info(f"Render API Request: {method} {url}")
        if kwargs.get("json"):
            # Log body without sensitive data
            body_log = {
                k: v
                for k, v in kwargs["json"].items()
                if "key" not in k.lower() and "token" not in k.lower()
            }
            logger.debug(f"Request body: {body_log}")

        async with httpx.AsyncClient() as client:
            response = await client.request(
                method, url, headers=self.headers, timeout=120, **kwargs
            )
            if response.status_code >= 400:
                # Enhanced error logging
                logger.error(f"Render API Error: {method} {url}")
                logger.error(f"Status: {response.status_code}")
                logger.error(f"Response: {response.text}")
                raise RenderAPIError(
                    f"Render API error: {response.status_code} - {response.text}"
                )
            if response.status_code in (202, 204):
                # 202 Accepted (e.g., scale) and 204 No Content return empty bodies
                return {}
            return response.json()

    # Environment management
    async def create_environment(self, name: str) -> dict[str, Any]:
        """Create a new environment."""
        return await self._request(
            "POST",
            "/environments",
            json={"name": name, "projectId": self.PROJECT_ID},
        )

    async def delete_environment(self, environment_id: str) -> None:
        """Delete an environment (cascade deletes all resources)."""
        await self._request("DELETE", f"/environments/{environment_id}")

    async def list_environments(self) -> list[dict[str, Any]]:
        """List all benchmark environments in the project (matching pattern: benchmark-pr-{number})."""
        response = await self._request(
            "GET", f"/environments?projectId={self.PROJECT_ID}"
        )
        # Response is list of {"environment": {...}, "cursor": "..."}
        # Filter to only include benchmark environments

        return [
            item["environment"]
            for item in response
            if re.match(r"benchmark-pr-\d+", item["environment"].get("name", ""))
        ]

    async def get_environment(self, environment_id: str) -> dict[str, Any]:
        """Get environment details."""
        return await self._request("GET", f"/environments/{environment_id}")

    async def get_env_group(self, env_group_id: str) -> dict[str, Any]:
        """Get environment group details including env vars."""
        return await self._request("GET", f"/env-groups/{env_group_id}")

    # Postgres management
    async def create_postgres(
        self,
        name: str,
        plan: str,
        region: str,
        environment_id: str,
        version: str = "17",
    ) -> dict[str, Any]:
        """Create a Postgres database."""
        return await self._request(
            "POST",
            "/postgres",
            json={
                "name": name,
                "plan": plan,
                "region": region,
                "version": version,
                "ownerId": self.owner_id,
                "environmentId": environment_id,
            },
        )

    async def get_postgres_connection_info(self, postgres_id: str) -> dict[str, Any]:
        """Get Postgres connection information."""
        return await self._request("GET", f"/postgres/{postgres_id}/connection-info")

    # Key Value (Redis) management
    async def create_keyvalue(
        self, name: str, plan: str, region: str, environment_id: str
    ) -> dict[str, Any]:
        """Create a Key Value (Redis) instance."""
        return await self._request(
            "POST",
            "/key-value",
            json={
                "name": name,
                "plan": plan,
                "region": region,
                "ownerId": self.owner_id,
                "environmentId": environment_id,
            },
        )

    async def get_keyvalue_connection_info(self, keyvalue_id: str) -> dict[str, Any]:
        """Get Key Value connection information."""
        return await self._request("GET", f"/key-value/{keyvalue_id}/connection-info")

    # Service management
    async def create_service(
        self,
        name: str,
        branch: str,
        env_vars: list[dict[str, str]],
        plan: str,
        num_instances: int,
        environment_id: str,
        repo: str | None = None,
    ) -> dict[str, Any]:
        """Create a web service."""
        repo_url = repo or self.REPO

        # Build secret files for Docker build (e.g., GitHub token for private repos)
        secret_files = []
        if self.github_token:
            secret_files.append({"name": "github_token", "content": self.github_token})

        return await self._request(
            "POST",
            "/services",
            json={
                "type": "web_service",
                "name": name,
                "ownerId": self.owner_id,
                "repo": repo_url,
                "branch": branch,
                "environmentId": environment_id,
                "envVars": env_vars,
                "secretFiles": secret_files,
                "serviceDetails": {
                    "runtime": "docker",
                    "plan": plan,
                    "numInstances": num_instances,
                    "region": self.REGION,
                    "envSpecificDetails": {
                        "dockerFilePath": "./backend/Dockerfile",
                        "dockerContext": "./backend",
                    },
                },
            },
        )

    async def scale_service(
        self,
        service_id: str,
        num_instances: int,
    ) -> dict[str, Any]:
        """Scale a web service to a fixed number of instances."""
        return await self._request(
            "POST",
            f"/services/{service_id}/scale",
            json={"numInstances": num_instances},
        )

    async def get_service(self, service_id: str) -> dict[str, Any]:
        """Get service details."""
        return await self._request("GET", f"/services/{service_id}")
