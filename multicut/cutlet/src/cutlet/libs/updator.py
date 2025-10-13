"""
Updator - Handles code updates and process restarts

Responsibilities:
- Listen to UPDATE events from Cutlet
- Execute git pull to get latest code
- Implement restart policies (immediate, graceful, scheduled)
"""

import asyncio
import logging
from pathlib import Path
from typing import Literal

logger = logging.getLogger(__name__)


RestartPolicy = Literal["IMMEDIATE", "GRACEFUL", "SCHEDULED"]


class Updator:
    """
    Handles code updates and process restarts
    Restart policy comes from UPDATE event
    """

    def __init__(
        self,
        git_repo_path: Path,
    ):
        self.git_repo_path = git_repo_path
        logger.info(f"Updator initialized (git_repo={git_repo_path})")

    async def handle_update(
        self, force: bool = False, policy: RestartPolicy = "GRACEFUL"
    ) -> dict:
        """
        Handle an UPDATE request from Cutlet

        Args:
            force: Force immediate restart
            policy: Restart policy (IMMEDIATE, GRACEFUL, SCHEDULED)

        Returns:
            dict with keys: success, should_restart, force
        """
        logger.info("Updator: Received update request")

        # Override policy if force is set
        if force:
            policy = "IMMEDIATE"

        logger.info(f"Updator: Executing update with policy={policy}")

        # Pull latest code
        success = await self._pull_latest_code()
        if not success:
            logger.error("Updator: Failed to pull latest code, aborting update")
            return {"success": False, "should_restart": False, "force": False}

        # Return result based on policy
        if policy == "IMMEDIATE":
            logger.warning("Updator: Immediate restart requested - forcing shutdown")
            return {"success": True, "should_restart": True, "force": True}

        elif policy == "GRACEFUL":
            logger.info("Updator: Graceful restart requested - waiting for sessions")
            return {"success": True, "should_restart": True, "force": False}

        elif policy == "SCHEDULED":
            logger.info("Updator: Scheduled restart - will restart when idle")
            # Caller should implement logic to restart when pool is idle
            return {"success": True, "should_restart": False, "force": False}

        else:
            logger.warning(f"Updator: Unknown restart policy: {policy}")
            return {"success": False, "should_restart": False, "force": False}

    async def _pull_latest_code(self) -> bool:
        """
        Execute git pull to get latest code (non-blocking)

        Returns:
            True if pull successful
        """
        logger.info(f"Updator: Pulling latest code from {self.git_repo_path}")

        try:
            # Create async subprocess for git pull
            process = await asyncio.create_subprocess_exec(
                "git",
                "pull",
                "--rebase",
                cwd=self.git_repo_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            # Wait for completion with timeout
            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(), timeout=60.0
                )
            except asyncio.TimeoutError:
                logger.error("Updator: Git pull timed out")
                process.kill()
                await process.wait()
                return False

            # Decode output
            stdout_text = stdout.decode() if stdout else ""
            stderr_text = stderr.decode() if stderr else ""

            if process.returncode != 0:
                logger.error(
                    f"Updator: Git pull failed: {stderr_text}",
                    extra={"stdout": stdout_text, "stderr": stderr_text},
                )
                return False

            logger.info(
                "Updator: Git pull successful",
                extra={"stdout": stdout_text},
            )
            return True

        except Exception as e:
            logger.error(f"Updator: Error pulling code: {e}", exc_info=True)
            return False
