"""Modal sandbox client adapter.

This adapter manages Modal-hosted sandbox environments.
"""

import logging
import asyncio
from typing import Any, Dict, Optional, Tuple
import httpx

from agent.abstract.base_sandbox_client import BaseSandboxClient

logger = logging.getLogger(__name__)


class ModalSandboxClient(BaseSandboxClient):
    """Modal API implementation of sandbox client.

    ADAPTER PATTERN: Adapts Modal's sandbox API to BaseSandboxClient interface.

    Could be replaced with:
    - DockerSandboxClient: Docker container-based sandboxes
    - KubernetesSandboxClient: Kubernetes pod-based sandboxes
    - LocalSandboxClient: Local process-based sandboxes
    """

    def __init__(
        self,
        base_url: str,
        timeout: int = 3000,
        truncation_strategy: Optional[str] = None,
        truncation_max_tokens: int = 16000,
    ):
        """Initialize Modal sandbox client.

        Corresponds to lines 224-298 in orchestrator_excel_agent_loop.py
        """
        self.base_url = base_url
        self.truncation_strategy = truncation_strategy
        self.truncation_max_tokens = truncation_max_tokens
        self.client = httpx.AsyncClient(timeout=timeout, follow_redirects=True)

    def _compose_endpoint(self, path_suffix: str) -> str:
        """Compose full endpoint URL from base and suffix.

        Corresponds to lines 284-296 in orchestrator_excel_agent_loop.py
        """

        return f"{self.base_url}-{path_suffix}.modal.run"

    async def initialize_sandbox(
        self,
        instance_id: str,
        run_id: str,
        notebook_id: str,
        dataset_name: str,
        **kwargs,
    ) -> Tuple[str, Optional[str], Optional[str]]:
        """Initialize a Modal sandbox environment for Excel tasks.

        Corresponds to lines 2224-2332 in orchestrator_excel_agent_loop.py
        Returns: (sandbox_id, first_cell_code, first_cell_output)
        """

        endpoint_url = self._compose_endpoint("init-sandbox")
        request_params = {
            "dataset": dataset_name,
            "instance_id": instance_id,
            "run_id": run_id,
            "notebook_id": notebook_id,
            "model_endpoint": "verl",
            "truncation_strategy": self.truncation_strategy or "ast_llm_compaction",
            "max_tokens": self.truncation_max_tokens,
        }

        logger.info(
            f"🔧 SANDBOX: Calling init-sandbox with instance_id={instance_id}, dataset={dataset_name}"
        )

        try:
            init_response = await self.client.post(endpoint_url, json=request_params)
            logger.info(
                f"🔧 SANDBOX: Init-sandbox HTTP status: {init_response.status_code}"
            )

            if init_response.status_code != 200:
                logger.error(
                    f"🔧 SANDBOX: HTTP error {init_response.status_code}: {init_response.text}"
                )
                raise RuntimeError(
                    f"Modal API HTTP {init_response.status_code}: {init_response.text}"
                )

            init_data = init_response.json()
            logger.info(f"🔧 SANDBOX: init-sandbox response: {init_data}")

            first_cell_content = init_data.get("first_cell_code")
            first_cell_results = init_data.get("first_cell_output")

            if first_cell_content:
                logger.info(
                    f"🔧 SANDBOX: Extracted first cell content from init response (length: {len(first_cell_content)} chars)"
                )
            if first_cell_results:
                logger.info(
                    f"🔧 SANDBOX: Extracted first cell results from init response (length: {len(first_cell_results)} chars)"
                )
        except Exception as e:
            logger.error(f"🔧 SANDBOX: Exception during init-sandbox call: {e}")
            logger.error(f"🔧 SANDBOX: Endpoint URL was: {endpoint_url}")
            raise

        is_success = init_data.get("success") or init_data.get("status") == "exists"
        if not is_success:
            logger.error(f"Failed to initialize Modal sandbox: {init_data}")
            raise RuntimeError(f"Failed to initialize Modal sandbox: {init_data}")

        sandbox_id = init_data.get("sandbox_id")
        logger.info(f"Initialized Modal sandbox: {sandbox_id}")

        return sandbox_id, first_cell_content, first_cell_results

    async def execute_code(
        self, instance_id: str, run_id: str, notebook_id: str, code: str, **kwargs
    ) -> Dict[str, Any]:
        """Execute code in the Modal sandbox.

        Corresponds to lines 1884-1971 in orchestrator_excel_agent_loop.py
        Returns: Execution result dict
        """

        endpoint_url = self._compose_endpoint("execute-cell")
        request_data = {
            "instance_id": instance_id,
            "run_id": run_id,
            "notebook_id": notebook_id,
            "cell_content": code,
        }

        logger.info(
            f"🔧 SANDBOX: Calling execute-code with instance_id={instance_id}, notebook_id={notebook_id}"
        )
        logger.info(f"🔧 SANDBOX: Endpoint: {endpoint_url}")
        logger.info(f"🔧 SANDBOX: Code length: {len(code)} chars")

        try:
            exec_response = await self.client.post(endpoint_url, json=request_data)
            logger.info(f"🔧 SANDBOX: Response status: {exec_response.status_code}")

            if exec_response.status_code != 200:
                logger.error(
                    f"🔧 SANDBOX: HTTP error {exec_response.status_code}: {exec_response.text}"
                )
                raise RuntimeError(
                    f"Modal API HTTP {exec_response.status_code}: {exec_response.text}"
                )

            exec_data = exec_response.json()
            logger.info(f"🔧 SANDBOX: execute-code response: {exec_data}")

            if not exec_data.get("success", False):
                error_msg = exec_data.get("error", "Unknown execution error")
                logger.warning(f"🔧 SANDBOX: Cell execution failed: {error_msg}")

        except asyncio.TimeoutError:
            logger.error(f"🔧 SANDBOX: TIMEOUT executing cell for {instance_id}")
            return {
                "success": False,
                "error": "Modal API timeout - sandbox may be unresponsive",
                "terminated": True,
            }
        except Exception as e:
            logger.error(f"🔧 SANDBOX: EXCEPTION executing cell for {instance_id}: {e}")
            return {
                "success": False,
                "error": f"Modal API exception: {str(e)}",
                "terminated": True,
            }

        return exec_data

    async def terminate_sandbox(
        self, instance_id: str, run_id: str, **kwargs
    ) -> Tuple[str, Dict[str, Any]]:
        """Terminate Modal sandbox and get Excel file path.

        Corresponds to lines 2117-2222 in orchestrator_excel_agent_loop.py
        Returns: (excel_file_path, metadata)
        """
        solution_patch = ""
        solution_metadata = {}

        endpoint_url = self._compose_endpoint("terminate-sandbox")
        request_data = {
            "instance_id": instance_id,
            "run_id": run_id,
        }

        try:
            terminate_response = await self.client.post(endpoint_url, json=request_data)
            logger.info(
                f"🔧 SANDBOX: Response status: {terminate_response.status_code}"
            )

            if terminate_response.status_code == 200:
                terminate_data = terminate_response.json()
                logger.info(f"🔧 SANDBOX: terminate-sandbox response: {terminate_data}")

                if terminate_data.get("success"):
                    solution_patch = (
                        terminate_data.get("file_path")
                        or terminate_data.get("filepath")
                        or terminate_data.get("path")
                        or terminate_data.get("output_file")
                        or terminate_data.get("excel_file")
                        or terminate_data.get("solution_path")
                        or ""
                    )
                    solution_metadata = terminate_data.get("metadata", {})

        except asyncio.TimeoutError:
            logger.error(f"🔧 SANDBOX: TIMEOUT terminating sandbox for {instance_id}")
        except Exception as e:
            logger.error(
                f"🔧 SANDBOX: EXCEPTION terminating sandbox for {instance_id}: {e}"
            )

        return solution_patch, solution_metadata
