"""Playwright handlers for Shortcut benchmark testing"""

import asyncio
import logging
import re  # Add re for pattern matching
import time
from typing import Dict, List, Optional


class PlaywrightHandlers:
    # Type hints for attributes that will exist on the inheriting class
    message_history: List[Dict]
    current_chunk: List[Dict]
    has_summarized: bool
    share_link: Optional[str]
    network_trace: List[Dict]
    console_errors: List[str]
    vercel_loop_timings: List[Dict]
    selected_tool_definitions: Optional[List[Dict]]

    async def _handle_console_message(self, msg):
        """Handle console messages to capture conversation history"""
        # Wrap EVERYTHING in try-catch to prevent handler death
        msg_id = f"{time.time():.3f}"

        try:
            # Track handler activity
            self.total_console_msgs = getattr(self, "total_console_msgs", 0) + 1

            # Log every 50 messages to confirm handler is alive
            if self.total_console_msgs % 10 == 0:
                logging.info(
                    f"Console handler alive: {self.total_console_msgs} messages processed"
                )

            # Log to Modal
            # logging.info(f"[Browser] {msg.text}")

            if msg.type == "error":
                truncated_msg = msg.text[:200]
                self.console_errors.append(truncated_msg)
                logging.error(f"Console error captured: {truncated_msg}")

            # # Check if this is a summarization marker
            if "exceeds context limit, summarizing..." in msg.text.lower():
                #     if self.current_chunk:
                #         self.message_history.extend(self.current_chunk)
                #         self.current_chunk = []
                #     self.has_summarized = True
                logging.info("Context summarization detected")

            # Look for vercelMessages logs (was looking for anthropicMessages)
            if "vercelMessages" in msg.text:
                try:
                    if len(msg.args) >= 2:
                        # Add timeout protection for json_value()
                        messages = await asyncio.wait_for(
                            msg.args[1].json_value(), timeout=3.0
                        )

                        # Validate the data
                        if not isinstance(messages, list):
                            logging.warning(f"Expected list, got {type(messages)}")
                            return

                        # # If we've summarized, skip the first message
                        # if self.has_summarized and len(messages) > 0:
                        #     messages = messages[1:]

                        # Replace current chunk since logs are cumulative
                        self.current_chunk = messages
                        logging.info(
                            f"[{msg_id}] Current chunk now has {len(messages)} messages"
                        )
                    else:
                        logging.warning(
                            f"anthropicMessages log has unexpected format: {len(msg.args)} args"
                        )
                except asyncio.TimeoutError:
                    logging.error(f"[{msg_id}] Timeout extracting anthropicMessages")
                except Exception as e:
                    logging.error(
                        f"[{msg_id}] Error parsing anthropicMessages: {e}",
                        exc_info=True,
                    )
                    logging.warning(f"Message text was: {msg.text[:200]}...")

            # Share link handling
            if "share link" in msg.text and len(msg.args) >= 2:
                try:
                    link = await asyncio.wait_for(msg.args[1].json_value(), timeout=3.0)
                    logging.info(f"[{msg_id}] Share link extracted: {link}")

                    if isinstance(link, str) and link.startswith(
                        ("http://", "https://")
                    ):
                        self.share_link = link
                    else:
                        logging.warning(
                            f"Invalid share link: {type(link).__name__} - {link}"
                        )
                        self.share_link = None
                except asyncio.TimeoutError:
                    logging.error(f"[{msg_id}] Timeout extracting share link")
                    self.share_link = None
                except Exception as e:
                    logging.error(f"[{msg_id}] Error parsing share link: {e}")
                    self.share_link = None

            # Capture VercelLoop timing logs
            if "[VercelLoop]" in msg.text:
                logging.info(f"[{msg_id}] VercelLoop detected: {msg.text}")
                try:
                    # Extract timing pattern: [X.XXs | +Y.YYs]
                    timing_match = re.search(
                        r"\[(\d+\.\d+)s \| \+(\d+\.\d+)s\]", msg.text
                    )

                    if timing_match:
                        # Extract message after [VercelLoop]
                        message_match = re.search(r"\[VercelLoop\]\s+(.+)", msg.text)
                        message = message_match.group(1) if message_match else ""

                        # Simple extraction - just the raw data
                        timing_entry = {
                            "elapsed": float(timing_match.group(1)),
                            "delta": float(timing_match.group(2)),
                            "message": message,
                        }

                        # Only extract step number if it's there
                        step_match = re.search(r"step (\d+)", message, re.IGNORECASE)
                        if step_match:
                            timing_entry["step"] = int(step_match.group(1))

                        self.vercel_loop_timings.append(timing_entry)
                        logging.info(
                            f"[{msg_id}] VercelLoop: {message} [{timing_entry['elapsed']}s]"
                        )

                except Exception as e:
                    logging.warning(f"Error parsing VercelLoop timing: {e}")

            # Capture selected tool definitions
            if "selectedToolDefinitions" in msg.text:
                try:
                    if len(msg.args) >= 2:
                        # Add timeout protection for json_value()
                        tool_definitions = await asyncio.wait_for(
                            msg.args[1].json_value(), timeout=3.0
                        )

                        # Validate the data
                        if not isinstance(tool_definitions, list):
                            logging.warning(
                                f"Expected list for tool definitions, got {type(tool_definitions)}"
                            )
                            return

                        self.selected_tool_definitions = tool_definitions
                        logging.info(
                            f"[{msg_id}] Captured {len(tool_definitions)} tool definitions"
                        )
                    else:
                        logging.warning(
                            f"selectedToolDefinitions log has unexpected format: {len(msg.args)} args"
                        )
                except asyncio.TimeoutError:
                    logging.error(
                        f"[{msg_id}] Timeout extracting selectedToolDefinitions"
                    )
                except Exception as e:
                    logging.error(
                        f"[{msg_id}] Error parsing selectedToolDefinitions: {e}",
                        exc_info=True,
                    )
                    logging.warning(f"Message text was: {msg.text[:200]}...")

        except Exception as e:
            # CRITICAL: Catch ALL exceptions to keep handler alive
            self.handler_errors = getattr(self, "handler_errors", 0) + 1
            logging.error(
                f"[{msg_id}] Console handler error #{self.handler_errors}: {e}",
                exc_info=True,
            )

    async def _handle_network_request(self, request):
        """Handle network request events for tracing"""
        try:
            # Filter out noise and blobs
            if any(
                ext in request.url
                for ext in [
                    ".woff",
                    ".ttf",
                    ".ico",
                    ".png",
                    ".jpg",
                    ".jpeg",
                    ".gif",
                    ".svg",
                ]
            ) or request.url.startswith("blob:"):
                return

            trace_entry = {
                "type": "request",
                "timestamp": time.time(),
                "url": request.url,
                "method": request.method,
                "resource_type": request.resource_type,
                # Only include headers for API calls to avoid sensitive data leakage
                "headers": dict(request.headers) if "/api/" in request.url else None,
            }

            self.network_trace.append(trace_entry)

        except Exception as e:
            logging.warning(f"Error capturing network request: {e}")

    async def _handle_network_response(self, response):
        """Handle network response events for tracing"""
        try:
            # Filter out noise and blobs
            if any(
                ext in response.url
                for ext in [
                    ".woff",
                    ".ttf",
                    ".ico",
                    ".png",
                    ".jpg",
                    ".jpeg",
                    ".gif",
                    ".svg",
                ]
            ) or response.url.startswith("blob:"):
                return

            trace_entry = {
                "type": "response",
                "timestamp": time.time(),
                "url": response.url,
                "status": response.status,
                "status_text": response.status_text,
                # Only log certain headers to avoid sensitive data
                "headers": {
                    "content-type": response.headers.get("content-type"),
                    "content-length": response.headers.get("content-length"),
                }
                if "/api/" in response.url
                else None,
            }

            self.network_trace.append(trace_entry)

        except Exception as e:
            logging.warning(f"Error capturing network response: {e}")
