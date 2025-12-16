"""SDK runner for Shortcut benchmark testing using the Python SDK"""

import logging
import time
from pathlib import Path
from typing import Dict, List, Optional

from shortcut_sdk.client import EnvironmentType

from benchmarking.service.type.event import ShortcutRunnerResult
from shortcut_sdk import QueryTimeoutError, WorkbookClient, WorkbookClientError


class SdkRunner:
    """
    Shortcut Benchmark Runner using Python SDK

    This runner uses the shortcut SDK's WorkbookClient to run queries directly
    via HTTP API, replacing the Playwright browser automation approach.

    Parameters:
    - executor_url: (str, required) The SpreadJS executor endpoint URL
        (from Modal secret SPREADJS_EXECUTOR_ENDPOINT)
    - agent_url: (str, optional) The agent backend URL
        (default: https://staging-agent.fundamentalresearch.ai)
    - timeout_seconds: (int, optional) Maximum time to wait for query completion
        (default: 2700 = 45 minutes)
    """

    def __init__(
        self,
        executor_url: str,
        environment_url: str = "https://staging.tryshortcut.ai",
        agent_url: str = "https://staging-agent.fundamentalresearch.ai",
        timeout_seconds: int = 2700,  # 45 minutes
        environment_type: EnvironmentType = "spreadjs",  # "spreadjs" or "excel"
    ):
        self.executor_url = executor_url
        self.environment_url = environment_url
        self.agent_url = agent_url
        self.timeout_seconds = timeout_seconds
        self.environment_type = environment_type

        # Initialize tracking for observability
        self.message_history: List[Dict] = []
        self.share_link: str = ""
        self.console_errors: List[str] = []
        self.modal_volume_url: Optional[str] = None

    async def run(
        self,
        user_query: str,
        input_file: str,
        supplementary_file_paths: Optional[List[str]] = None,
        supplementary_file_urls: Optional[List[str]] = None,
        output_dir: str = "benchmark_outputs",
        task_name: str = "benchmark",
        client_id: Optional[str] = None,
    ) -> ShortcutRunnerResult:
        """Run the benchmark using the SDK.

        Args:
            user_query: The query to run
            input_file: Path to the input Excel file
            supplementary_file_paths: List of paths to supplementary files (deprecated, for backward compatibility)
            supplementary_file_urls: List of HTTP URLs to supplementary files accessible by the browser
            output_dir: Directory to save output files
            task_name: Name of the task for logging purposes

        Returns:
            ShortcutRunnerResult: Contains the following keys:
                - success (bool): Whether the run completed successfully
                - output_file (Optional[str]): Path to the downloaded output file
                - total_time_ms (float): Total execution time in milliseconds
                - error (Optional[str]): Error message if the run failed
                - conversation_parts (List[Dict]): AI conversation history
                - share_link (str): Share link for the completed query
        """
        if supplementary_file_paths is None:
            supplementary_file_paths = []
        if supplementary_file_urls is None:
            supplementary_file_urls = []

        logging.info(f"[SDK Runner] Starting benchmark task: {task_name}")
        logging.info(f"[SDK Runner] Input file: {input_file}")
        logging.info(
            f"[SDK Runner] Supplementary files (paths): {supplementary_file_paths}"
        )
        logging.info(
            f"[SDK Runner] Supplementary files (URLs): {supplementary_file_urls}"
        )
        logging.info(f"[SDK Runner] Query: {user_query}")
        logging.info(f"[SDK Runner] Executor URL: {self.executor_url}")
        logging.info(f"[SDK Runner] Agent URL: {self.agent_url}")

        result = {
            "success": False,
            "output_file": None,
            "total_time_ms": 0,
            "error": None,
        }

        # Reset tracking for this run
        self.message_history = []
        self.share_link = ""
        self.modal_volume_url = ""
        self.console_errors = []

        start_time = time.time()

        # Ensure output directory exists
        Path(output_dir).mkdir(parents=True, exist_ok=True)

        try:
            # Create SDK client with optional client_id for tracking
            # For Excel, pass input_file as init_file (uploaded to OneDrive at session creation)
            with WorkbookClient(
                base_url=self.executor_url,
                spreadsheet_type=self.environment_type,
                api_url=self.environment_url,
                agent_url=self.agent_url,
                client_id=client_id,
                init_file=input_file if self.environment_type == "excel" else None,
            ) as client:
                logging.info(f"[SDK Runner] Created session: {client.session_id}")
                result["session_id"] = client.session_id
                # Generate Modal volume URL using environment variables
                # TODO: get modal workspace, environment, and volume name from session api
                modal_workspace = "fairies"
                modal_environment = "dev"
                modal_volume_name = (
                    "excel_webenv_volume"
                    if self.environment_type == "excel"
                    else "spreadjs_webenv_volume"
                )
                self.modal_volume_url = f"https://modal.com/storage/{modal_workspace}/{modal_environment}/{modal_volume_name}/{client.session_id}"
                logging.info(f"[SDK Runner] Modal volume URL: {self.modal_volume_url}")

                # Upload main input file (skip for Excel - already uploaded via init_file)
                if self.environment_type != "excel":
                    logging.info(f"[SDK Runner] Uploading input file: {input_file}")
                    client.upload_file(input_file)
                else:
                    logging.info(
                        "[SDK Runner] Skipping file upload for Excel (uploaded via init_file)"
                    )

                # Upload supplementary files if provided via paths (deprecated path, for backward compatibility)
                # Modern callers should use supplementary_file_urls instead
                if supplementary_file_paths:
                    logging.info(
                        f"[SDK Runner] Uploading {len(supplementary_file_paths)} supplementary files from paths"
                    )
                    for supp_file in supplementary_file_paths:
                        logging.info(f"[SDK Runner] Uploading: {supp_file}")
                        client.upload_file(supp_file)

                # Run the query with supplementary file URLs if provided
                logging.info("[SDK Runner] Starting query execution")
                query_res = client.run_query(
                    query=user_query,
                    agent_url=self.agent_url,
                    file_uploads=supplementary_file_urls
                    if supplementary_file_urls
                    else None,
                    # add 5 mins buffer to timeout so that polling will always complete first
                    timeout_sec=self.timeout_seconds + 300,
                )
                if supplementary_file_urls:
                    logging.info(
                        f"[SDK Runner] Query started with {len(supplementary_file_urls)} supplementary file URLs"
                    )
                query_id = query_res["queryId"]
                logging.info(f"[SDK Runner] Query started with ID: {query_id}")

                # Wait for completion with progress logging
                logging.info(
                    f"[SDK Runner] Waiting for query completion (timeout: {self.timeout_seconds}s)"
                )
                query_data = client.wait_for_query_completion(
                    query_id=query_id,
                    poll_interval=5.0,
                    max_wait_seconds=self.timeout_seconds,
                    verbose=False,
                )
                logging.info(f"[SDK Runner] Final query data: {query_data}")

                # Calculate execution time
                end_time = time.time()
                total_time_ms = (end_time - start_time) * 1000

                logging.info(
                    f"[SDK Runner] Query completed in {total_time_ms / 1000:.2f}s"
                )

                # Get query data (share link, message history, console errors) BEFORE downloading
                # IMPORTANT: For Excel, downloading is destructive - it closes the browser to
                # release the OneDrive lock. We must fetch query data while session is still active.
                logging.info("[SDK Runner] Fetching query data")
                query_data = {}
                try:
                    query_data = client.get_query_data(query_id, 60)
                except Exception as e:
                    logging.error(f"[SDK Runner] Error fetching query data: {e}")
                    result["error"] = "Error fetching query data: " + str(e)

                # Extract observability data
                # Note: get_query_data returns the full API response with success/data structure
                self.share_link = query_data.get("share_link", "")

                # Handle conversation data - the API returns a conversation object with a messages list
                conversation_data = query_data.get("conversation", {})
                if isinstance(conversation_data, dict):
                    # Extract the messages list from the conversation object
                    self.message_history = conversation_data.get("messages", [])
                elif isinstance(conversation_data, list):
                    # Fallback: if it's already a list, use it directly
                    self.message_history = conversation_data
                else:
                    self.message_history = []

                # Get console_errors for backward compatibility
                self.console_errors = query_data.get("console_errors", [])

                logging.info(f"[SDK Runner] Share link: {self.share_link}")
                logging.info(
                    f"[SDK Runner] Captured {len(self.message_history)} conversation messages"
                )
                if self.console_errors:
                    logging.info(
                        f"[SDK Runner] Console errors: {len(self.console_errors)}"
                    )

                # Download the result file (do this AFTER getting query data)
                # For Excel, this closes the browser to release the OneDrive lock
                timestamp = time.strftime("%Y%m%d_%H%M%S")
                output_filename = f"output_{timestamp}.xlsx"
                output_path = Path(output_dir) / output_filename

                logging.info(f"[SDK Runner] Downloading result to: {output_path}")
                client.download_file(output_path)

                result["output_file"] = str(output_path)
                result["total_time_ms"] = total_time_ms

                # Update result
                result["success"] = True

        except QueryTimeoutError as e:
            error_msg = f"Query timed out after {self.timeout_seconds}s: {str(e)}"
            logging.error(f"[SDK Runner] {error_msg}")
            result["success"] = False
            result["error"] = error_msg
            result["total_time_ms"] = (time.time() - start_time) * 1000

        except WorkbookClientError as e:
            error_msg = f"SDK client error: {str(e)}"
            logging.error(f"[SDK Runner] {error_msg}")
            result["success"] = False
            result["error"] = error_msg
            result["total_time_ms"] = (time.time() - start_time) * 1000

        except Exception as e:
            error_msg = f"Unexpected error: {str(e)}"
            logging.error(f"[SDK Runner] {error_msg}")
            result["success"] = False
            result["error"] = error_msg
            result["total_time_ms"] = (time.time() - start_time) * 1000

        # Add observability data to result
        # Filter out None values that may be returned by the API
        result["conversation_parts"] = [
            m for m in self.message_history if m is not None
        ]
        result["share_link"] = self.share_link

        # Add Modal volume URL if available
        if self.modal_volume_url:
            result["modal_volume_url"] = self.modal_volume_url
            logging.info(
                f"[SDK Runner] Added Modal volume URL to result: {self.modal_volume_url}"
            )

        # Add console errors if any were captured
        if self.console_errors:
            result["console_errors"] = self.console_errors
            logging.info(
                f"[SDK Runner] Added {len(self.console_errors)} console errors to result"
            )

        # Log final status
        if result["success"]:
            logging.info(
                f"[SDK Runner] ✓ Benchmark completed successfully for {task_name}"
            )
        else:
            logging.error(
                f"[SDK Runner] ✗ Benchmark failed for {task_name}: {result['error']}"
            )

        return ShortcutRunnerResult(**result)
