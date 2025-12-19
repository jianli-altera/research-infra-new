"""Deployment manager for orchestrating Render resource creation and deletion."""

import logging
import re

import httpx
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception_type,
    stop_after_delay,
    wait_fixed,
)

from render_scaling.github_helper import get_pr_info_from_url
from render_scaling.models import (
    CreateDeploymentRequest,
    CreateDeploymentResponse,
    DeleteDeploymentResponse,
    DeploymentInfo,
    ResourceDetails,
    ResourceInfo,
    ScaleServiceRequest,
    ScaleServiceResponse,
)
from render_scaling.render_client import RenderAPIError, RenderClient

logger = logging.getLogger(__name__)


class DeploymentManager:
    """Manages deployment lifecycle for Render resources."""

    def __init__(self):
        """Initialize the deployment manager."""
        self.client = RenderClient()

    async def _cleanup_environment_resources(self, environment_id: str) -> None:
        """Delete all resources in an environment, then delete the environment itself."""
        # Get environment to see what resources exist
        env = await self.client.get_environment(environment_id)

        # Delete each resource individually
        database_ids = env.get("databasesIds", []) or []
        redis_ids = env.get("redisIds", []) or []
        service_ids = env.get("serviceIds", []) or []

        total_resources = len(database_ids) + len(redis_ids) + len(service_ids)
        if total_resources > 0:
            logger.info(f"Deleting {total_resources} resources")

            # Delete databases
            for db_id in database_ids:
                logger.info(f"Deleting database: {db_id}")
                await self.client._request("DELETE", f"/postgres/{db_id}")

            # Delete redis instances
            for redis_id in redis_ids:
                logger.info(f"Deleting redis: {redis_id}")
                await self.client._request("DELETE", f"/key-value/{redis_id}")

            # Delete services
            for service_id in service_ids:
                logger.info(f"Deleting service: {service_id}")
                await self.client._request("DELETE", f"/services/{service_id}")

            logger.info("All resources deleted")

        # Now delete the environment
        await self.client.delete_environment(environment_id)
        logger.info(f"Environment deleted: {environment_id}")

    async def _find_existing_deployment(self, environment_name: str) -> str | None:
        """Find an existing deployment by environment name, return its ID or None."""
        try:
            environments = await self.client.list_environments()
            for env in environments:
                if env.get("name") == environment_name:
                    return env["id"]
        except RenderAPIError:
            pass
        return None

    async def create_deployment(
        self, request: CreateDeploymentRequest
    ) -> CreateDeploymentResponse:
        """Create a complete deployment with environment, database, redis, and service."""
        # Step 1: Fetch PR details from GitHub
        logger.info(f"STEP 1: Fetching PR details from GitHub: {request.pr_url}")
        pr_number, branch, repo_url = await get_pr_info_from_url(request.pr_url)
        logger.info(f"PR #{pr_number}: branch={branch}, repo={repo_url}")

        # Use repo from request if provided, otherwise use fetched repo URL
        repo = request.repo or repo_url
        environment_name = f"benchmark-pr-{pr_number}"

        # Step 1.5: Check for existing deployment and delete it
        existing_env_id = await self._find_existing_deployment(environment_name)
        if existing_env_id:
            logger.info(f"Found existing deployment: {existing_env_id}, deleting...")
            await self._cleanup_environment_resources(existing_env_id)
            logger.info("Existing deployment deleted")

        # Step 2: Create environment
        logger.info(f"STEP 2: Creating Render environment: {environment_name}")
        logger.info(f"Using PROJECT_ID: {self.client.PROJECT_ID}")
        env_response = await self.client.create_environment(environment_name)
        environment_id: str = env_response["id"]
        logger.info(f"Environment created: {environment_id}")

        try:
            # Step 3: Create database and redis in parallel
            logger.info("STEP 3: Creating database and redis in parallel")
            logger.info(
                f"DB plan: {request.database.plan}, Redis plan: {request.redis.plan}"
            )
            logger.info(f"Using OWNER_ID: {self.client.owner_id}")
            db_name = f"{environment_name}-db"
            redis_name = f"{environment_name}-redis"

            db_response = await self.client.create_postgres(
                name=db_name,
                plan=request.database.plan,
                region=self.client.REGION,
                environment_id=environment_id,
            )
            redis_response = await self.client.create_keyvalue(
                name=redis_name,
                plan=request.redis.plan,
                region=self.client.REGION,
                environment_id=environment_id,
            )

            database_id = db_response["id"]
            redis_id = redis_response["id"]
            logger.info(f"Database created: {database_id}, Redis created: {redis_id}")

            # Step 4: Fetch connection strings in parallel
            logger.info("STEP 4: Fetching connection strings")
            logger.info(f"DB ID: {database_id}, Redis ID: {redis_id}")
            db_conn_info = await self.client.get_postgres_connection_info(database_id)
            redis_conn_info = await self.client.get_keyvalue_connection_info(redis_id)
            database_uri = db_conn_info["internalConnectionString"]
            redis_uri = redis_conn_info["internalConnectionString"]
            logger.info("Connection strings fetched")

            # Step 5: Build environment variables
            logger.info(
                "STEP 5: Fetching env vars from env group and building final set"
            )
            logger.info(f"Env group ID: {self.client.ENV_GROUP_ID}")

            # Fetch env vars from the env group
            env_group = await self.client.get_env_group(self.client.ENV_GROUP_ID)
            env_group_vars = env_group.get("envVars", [])
            logger.info(f"Fetched {len(env_group_vars)} env vars from env group")

            # Merge env group vars with connection strings
            env_vars = env_group_vars + [
                {"key": "DATABASE_URI", "value": database_uri},
                {"key": "REDIS_URI", "value": redis_uri},
                {"key": "CLIENT_REDIS_URI", "value": redis_uri},
            ]

            logger.info(f"Total env vars to pass: {len(env_vars)}")

            # Step 6: Create service
            logger.info("STEP 6: Creating service")
            logger.info(f"Branch: {branch}, Repo: {repo}")
            service_name = environment_name
            service_response = await self.client.create_service(
                name=service_name,
                branch=branch,
                env_vars=env_vars,
                plan=request.service.plan,
                num_instances=request.service.num_instances,
                environment_id=environment_id,
                repo=repo,
            )
            service_id = service_response["service"]["id"]
            logger.info(f"Service created: {service_id}")

            # Return deployment info
            return CreateDeploymentResponse(
                environment_id=environment_id,
                environment_name=environment_name,
                pr_number=pr_number,
                branch=branch,
                status="creating",
                resources=ResourceInfo(
                    database_id=database_id,
                    redis_id=redis_id,
                    service_id=service_id,
                ),
            )

        except Exception as e:
            logger.error(f"Deployment creation failed: {e}", exc_info=True)
            # Attempt cleanup
            try:
                logger.info(f"Attempting to cleanup environment: {environment_id}")
                await self._cleanup_environment_resources(environment_id)
                logger.info("Cleanup successful")
            except Exception as cleanup_error:
                logger.error(f"Cleanup failed: {cleanup_error}")
            raise

    async def delete_deployment(self, environment_id: str) -> DeleteDeploymentResponse:
        """Delete a deployment (batch delete resources, then environment)."""
        logger.info(f"Deleting deployment: {environment_id}")
        try:
            await self._cleanup_environment_resources(environment_id)
            return DeleteDeploymentResponse(environment_id=environment_id)
        except RenderAPIError as e:
            logger.error(f"Failed to delete deployment: {e}")
            raise

    async def list_deployments(self) -> list[DeploymentInfo]:
        """List all deployment environments."""
        logger.info("Listing deployments")
        try:
            environments = await self.client.list_environments()

            # Filter for benchmark environments and extract PR numbers
            deployments = []
            for env in environments:
                env_name = env.get("name", "")
                # Match pattern: benchmark-pr-{number}
                match = re.match(r"benchmark-pr-(\d+)", env_name)
                pr_number = int(match.group(1)) if match else None

                # Build deployment with resource details
                deployment = DeploymentInfo(
                    environment_id=env["id"],
                    environment_name=env_name,
                    pr_number=pr_number,
                )

                # Add resource details if available
                database_ids = env.get("databasesIds", [])
                if database_ids:
                    deployment.database = ResourceDetails(id=database_ids[0])

                redis_ids = env.get("redisIds", [])
                if redis_ids:
                    deployment.redis = ResourceDetails(id=redis_ids[0])

                service_ids = env.get("serviceIds", [])
                if service_ids:
                    deployment.service = ResourceDetails(id=service_ids[0])

                deployments.append(deployment)

            logger.info(f"Found {len(deployments)} deployments")
            return deployments
        except RenderAPIError as e:
            logger.error(f"Failed to list deployments: {e}")
            raise

    async def get_deployment(self, environment_id: str) -> DeploymentInfo:
        """Get detailed information about a deployment."""
        logger.info(f"Getting deployment details: {environment_id}")
        try:
            env = await self.client.get_environment(environment_id)

            # Extract PR number from environment name
            env_name = env.get("name", "")
            match = re.match(r"benchmark-pr-(\d+)", env_name)
            pr_number = int(match.group(1)) if match else None

            # Build deployment info
            deployment = DeploymentInfo(
                environment_id=env["id"],
                environment_name=env_name,
                pr_number=pr_number,
            )

            # Add resource details if available
            database_ids = env.get("databasesIds", [])
            if database_ids:
                deployment.database = ResourceDetails(id=database_ids[0])

            redis_ids = env.get("redisIds", [])
            if redis_ids:
                deployment.redis = ResourceDetails(id=redis_ids[0])

            service_ids = env.get("serviceIds", [])
            if service_ids:
                deployment.service = ResourceDetails(id=service_ids[0])

            logger.info(f"Retrieved deployment details for: {environment_id}")
            return deployment
        except RenderAPIError as e:
            logger.error(f"Failed to get deployment: {e}")
            raise

    async def scale_service(
        self, environment_id: str, request: ScaleServiceRequest
    ) -> ScaleServiceResponse:
        """Scale a service in a deployment (update num_instances or plan)."""
        logger.info(f"Scaling service in deployment: {environment_id}")

        try:
            # Get the deployment to find the service ID
            env = await self.client.get_environment(environment_id)
            service_ids = env.get("serviceIds", [])

            if not service_ids:
                raise RenderAPIError(
                    f"No service found in deployment: {environment_id}"
                )

            service_id = service_ids[0]
            logger.info(f"Found service: {service_id}")

            # Update the service
            await self.client.scale_service(
                service_id=service_id,
                num_instances=request.num_instances,
            )
            logger.info(f"Service updated: num_instances={request.num_instances}")

            return ScaleServiceResponse(
                service_id=service_id,
                num_instances=request.num_instances,
            )
        except RenderAPIError as e:
            logger.error(f"Failed to scale service: {e}")
            raise

    async def wait_for_ready(
        self,
        environment_name: str,
        timeout_seconds: int = 600,
        poll_interval: int = 10,
    ) -> bool:
        """Wait for a deployment to be ready by polling the service URL.

        Args:
            environment_name: The environment name (used to construct the URL)
            timeout_seconds: Maximum time to wait (default 10 minutes)
            poll_interval: Seconds between polls (default 10s)

        Returns:
            True if service became ready

        Raises:
            TimeoutError: If service doesn't become ready within timeout
        """
        url = f"https://{environment_name}.onrender.com/"
        logger.info(f"Waiting for service to be ready: {url}")

        class ServiceNotReady(Exception):
            pass

        @retry(
            retry=retry_if_exception_type(ServiceNotReady),
            stop=stop_after_delay(timeout_seconds),
            wait=wait_fixed(poll_interval),
            before_sleep=before_sleep_log(logger, logging.INFO),
            reraise=True,
        )
        async def check_ready() -> bool:
            async with httpx.AsyncClient() as client:
                try:
                    response = await client.get(url, timeout=10)
                    if response.status_code < 300:
                        logger.info("Service is ready")
                        return True
                    raise ServiceNotReady(f"Status {response.status_code}")
                except httpx.RequestError as e:
                    raise ServiceNotReady(str(e)) from e

        try:
            return await check_ready()
        except ServiceNotReady as e:
            raise TimeoutError(
                f"Service not ready after {timeout_seconds}s: {e}"
            ) from e
