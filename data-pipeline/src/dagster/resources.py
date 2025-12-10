"""
Dagster resources for the trace pipeline.
"""

import subprocess
from typing import Optional

from dagster import ConfigurableResource, get_dagster_logger


class ModalResource(ConfigurableResource):
    """Resource for running Modal commands."""

    env: str = "longdev"
    timeout: int = 3600  # 1 hour default

    def run(
        self,
        script: str,
        date: str,
        project: Optional[str] = None,
        extra_args: Optional[list] = None,
        timeout: Optional[int] = None,
    ) -> dict:
        """
        Run a Modal script and return the result.

        Args:
            script: Modal script path (e.g., "-m workers.modal.langsmith_bulk_export")
            date: Date to process (YYYY-MM-DD)
            project: Project name (optional)
            extra_args: Additional arguments to pass
            timeout: Timeout in seconds (overrides default)

        Returns:
            dict with status and output

        Raises:
            Exception if the Modal command fails
        """
        logger = get_dagster_logger()

        cmd = ["modal", "run", "--env", self.env]

        # Handle both module (-m) and file path formats
        if script.startswith("-m"):
            cmd.extend(script.split())
        else:
            cmd.append(script)

        # Add date
        cmd.extend(["--date", date])

        # Add project if specified
        if project:
            if "bulk_export" in script:
                cmd.extend(["--project-filter", project])
            elif "conversation_extraction" in script:
                cmd.extend(["--project-name", project])
                cmd.extend(["--start-date", date, "--end-date", date])
            else:
                cmd.extend(["--project", project])

        # Add any extra args
        if extra_args:
            cmd.extend(extra_args)

        logger.info(f"Running: {' '.join(cmd)}")

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout or self.timeout,
        )

        if result.returncode != 0:
            logger.error(f"STDERR: {result.stderr}")
            raise Exception(f"Modal command failed: {result.stderr}")

        logger.info(f"STDOUT: {result.stdout[:500]}...")

        return {
            "status": "success",
            "date": date,
            "project": project,
            "output": result.stdout[-2000:] if result.stdout else "",
        }
