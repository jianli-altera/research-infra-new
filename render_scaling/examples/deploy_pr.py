#!/usr/bin/env python3
"""Example script to deploy a PR and wait for user input before cleanup."""

import argparse
import asyncio
import logging

from render_scaling.deployment_manager import DeploymentManager
from render_scaling.models import (
    CreateDeploymentRequest,
    DatabaseSpec,
    RedisSpec,
    ScaleServiceRequest,
    ServiceSpec,
)


async def main(pr_url: str) -> None:
    """Deploy a PR, print the URL, wait for input, then clean up."""
    manager = DeploymentManager()

    # Create deployment request with default specs
    request = CreateDeploymentRequest(
        pr_url=pr_url,
        service=ServiceSpec(num_instances=1, plan="starter"),
        database=DatabaseSpec(plan="basic_1gb"),
        redis=RedisSpec(plan="free"),
    )

    print(f"Creating deployment for: {pr_url}")
    print("This may take a few minutes...")

    # Create the deployment
    result = await manager.create_deployment(request)

    # Build the Render URL (service name matches environment name)
    render_url = f"https://{result.environment_name}.onrender.com"

    print()
    print("=" * 60)
    print("Deployment created!")
    print(f"  Environment ID: {result.environment_id}")
    print(f"  Environment:    {result.environment_name}")
    print(f"  PR Number:      {result.pr_number}")
    print(f"  Branch:         {result.branch}")
    print(f"  Status:         {result.status}")
    print()
    print(f"  Render URL:     {render_url}")
    print("=" * 60)
    print()
    print("Waiting for service to become available...")
    print()

    # Wait for deployment to be ready
    await manager.wait_for_ready(result.environment_name)

    print("Service is ready!")
    print()

    # Wait for user input to scale up
    input("Press Enter to scale up the service...")

    print()
    print("Scaling service to 3 instances...")

    # Scale up the service
    scale_request = ScaleServiceRequest(num_instances=3)
    scale_result = await manager.scale_service(result.environment_id, scale_request)

    print()
    print("=" * 60)
    print("Service scaled!")
    print(f"  Service ID:     {scale_result.service_id}")
    print(f"  Num Instances:  {scale_result.num_instances}")
    print("=" * 60)
    print()

    # Wait for user input to delete
    input("Press Enter to shut down the deployment...")

    print()
    print(f"Deleting deployment: {result.environment_id}")

    # Delete the deployment
    await manager.delete_deployment(result.environment_id)

    print("Deployment deleted successfully.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Deploy a GitHub PR to Render and wait for cleanup"
    )
    parser.add_argument(
        "pr_url",
        help="GitHub PR URL (e.g., https://github.com/owner/repo/pull/123)",
    )
    args = parser.parse_args()
    # enable logging
    logging.basicConfig(level=logging.INFO)

    asyncio.run(main(args.pr_url))
