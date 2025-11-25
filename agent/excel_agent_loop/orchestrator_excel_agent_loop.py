# Copyright 2024 Bytedance Ltd. and/or its affiliates
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
import asyncio
import copy
import json
import logging
import os
import re  # Added for code block extraction
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
from uuid import uuid4
import threading
import modal
import subprocess

# TOREVIEW (Shankha): Import httpx for Modal API calls
import httpx
# from datasets import load_dataset  # No longer needed for Excel tasks

# TOREVIEW (Shankha): Import truncation utilities for AST-based compaction
from verl.experimental.agent_loop.utils.compact_truncate import truncate_conversation

from verl.experimental.agent_loop.agent_loop import (
    AgentLoopBase,
    AgentLoopOutput,
    register,
)

# from verl.experimental.agent_loop.tool_parser import FunctionCall, ToolParser  # TOREVIEW (Shankha): Commented out - not using tool parsing
from verl.tools.schemas import ToolResponse

# from verl.tools.utils.tool_registry import initialize_tools_from_config  # TOREVIEW (Shankha): Commented out - not using tool registry
from verl.utils.profiler import simple_timer
from verl.utils.rollout_trace import rollout_trace_op

logger = logging.getLogger(__file__)

# Set logger level based on environment variable
log_level = os.getenv("VERL_LOGGING_LEVEL", "INFO")
if log_level.upper() == "DEBUG":
    logger.setLevel(logging.DEBUG)
elif log_level.upper() == "WARNING":
    logger.setLevel(logging.WARNING)
elif log_level.upper() == "ERROR":
    logger.setLevel(logging.ERROR)
else:
    logger.setLevel(logging.INFO)

# Ensure logger outputs to console
if not logger.handlers:
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logger.level)  # Use the same level as the logger
    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)


# Global variable to store the log file path for this run
_current_log_file = None


def save_llm_interaction(messages, output_text, log_file_path=None):
    """Save LLM input messages and output to JSON file"""
    global _current_log_file

    if log_file_path is None:
        if _current_log_file is None:
            # Create timestamped filename in ~/RLlog/ - once per run
            timestamp = int(time.time())
            log_dir = os.path.expanduser("~/RLlog")
            os.makedirs(log_dir, exist_ok=True)
            _current_log_file = os.path.join(log_dir, f"test_llm_{timestamp}.json")
        log_file_path = _current_log_file

    try:
        interaction_data = {
            "timestamp": time.time(),
            "messages": messages,
            "output": output_text,
        }

        # Ensure the directory exists
        os.makedirs(os.path.dirname(log_file_path), exist_ok=True)

        # Read existing data if file exists
        existing_data = []
        if os.path.exists(log_file_path):
            try:
                with open(log_file_path, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                    if content:
                        existing_data = json.loads(content)
                        if not isinstance(existing_data, list):
                            existing_data = [existing_data]
            except (json.JSONDecodeError, IOError) as e:
                logger.warning(f"Could not read existing log file: {e}")
                existing_data = []

        # Append new data
        existing_data.append(interaction_data)

        # Write back to file
        with open(log_file_path, "w", encoding="utf-8") as f:
            json.dump(existing_data, f, indent=2, ensure_ascii=False)

        logger.info(f"Saved LLM interaction to {log_file_path}")
    except Exception as e:
        logger.error(f"Failed to save LLM interaction: {e}")


# SUBLEADER_TEST_VOLUME_PATH = Path("/mnt/orchestrator_subleader_test")


def _log_to_modal_volume(content: str, log_file_path: Path | None = None):
    """Write logs directly to the mounted Modal volume (standalone function)"""
    if log_file_path is None:
        log_file_path = Path("main.log")
    # full_path = SUBLEADER_TEST_VOLUME_PATH / log_file_path
    full_path = (
        Path("/mnt/orchestrator_subleader_test") / log_file_path
    )  # Temporary inline path
    try:
        # Create parent directories if they don't exist
        full_path.parent.mkdir(parents=True, exist_ok=True)
        with open(full_path, "a") as f:
            f.write(content + "\n")
    except Exception as e:
        print(f"Failed to write to Modal volume: {e}")


# def get_subleader_log_file_path(run_id: str, notebook_id: str, is_subleader: int):
#     leader_name = "leader" if is_subleader == 0 else f"subleader_{is_subleader}"
#     return Path(f"{run_id}/{notebook_id}/{leader_name}.log")


@register("orchestrator_excel_agent")
class OrchestratorExcelAgentLoop(AgentLoopBase):
    """
    TOREVIEW (Shankha): Modal notebook agent with AST-based truncation support

    Key design decisions:
    1. Tracks conversation as messages throughout the loop (not just tokens)
    2. Applies truncation before generation when context gets too long
    3. Regenerates response_mask and log_probs after truncation (simpler than tracking)
    4. Uses the same truncation utilities as inference (leader_agent.py)

    Flow:
    1. Dataset provides agent_name="orchestrator_excel_agent" in non_tensor_batch
    2. AgentLoopWorker looks up this agent in _agent_loop_registry
    3. This class is instantiated with VERL's tokenizer/processor
    4. Messages are tokenized using VERL's approach (supports multi-modal)
    5. Truncation strategies use their own tokenization (acceptable mismatch)

    TODO (Shankha): Consider these improvements:
    1. Cache tokenization results to avoid re-tokenizing after truncation
    2. Track response_mask segments to preserve them through truncation
    3. Add configuration for when to trigger truncation (e.g., buffer before max)
    4. Handle multi-modal data through truncation (currently might lose images)
    """

    def log_to_modal_volume(self, content: str, log_file_path: Path | None = None):
        """Write logs directly to the mounted Modal volume"""
        _log_to_modal_volume(content, log_file_path)

    @classmethod
    def init_class(cls, config, tokenizer, processor, **kwargs):
        if cls._class_initialized:
            return
        cls._class_initialized = True
        print("Performing class-level OrchestratorCodingAgentLoop initialization")

        # Reset the global log file for this new run
        global _current_log_file
        _current_log_file = None

        # TOREVIEW (Shankha): Initialize basic attributes
        cls.tokenizer = tokenizer
        cls.processor = processor
        cls.max_user_turns = config.actor_rollout_ref.rollout.multi_turn.max_user_turns
        cls.max_assistant_turns = (
            config.actor_rollout_ref.rollout.multi_turn.max_assistant_turns
        )

        # DEBUG: Log the actual configured values
        print(f"🔧 DEBUG: Configured max_user_turns: {cls.max_user_turns}")
        print(f"🔧 DEBUG: Configured max_assistant_turns: {cls.max_assistant_turns}")
        # cls.max_parallel_calls = config.actor_rollout_ref.rollout.multi_turn.max_parallel_calls  # TOREVIEW (Shankha): Not needed for sequential notebook execution
        cls.max_tool_response_length = (
            config.actor_rollout_ref.rollout.multi_turn.max_tool_response_length
        )  # TOREVIEW (Shankha): Reuse for output length limit
        cls.max_response_length = (
            config.actor_rollout_ref.rollout.response_length
        )  # TOREVIEW (Shankha): Reuse for output length limit
        cls.tool_response_truncate_side = (
            config.actor_rollout_ref.rollout.multi_turn.tool_response_truncate_side
        )  # TOREVIEW (Shankha): Reuse for output truncation

        # Configuration options for code extraction and conversation flow
        cls.strict_code_tags = config.actor_rollout_ref.rollout.multi_turn.get(
            "strict_code_tags", False
        )  # If True, only accept <code> tags
        cls.auto_detect_code = config.actor_rollout_ref.rollout.multi_turn.get(
            "auto_detect_code", True
        )  # Enable heuristic code detection
        cls.continue_on_no_code = config.actor_rollout_ref.rollout.multi_turn.get(
            "continue_on_no_code", True
        )  # Continue conversation even without code

        # Configuration for tokenization logging to Modal volume
        cls.log_tokenized_messages = config.actor_rollout_ref.rollout.multi_turn.get(
            "log_tokenized_messages", True
        )  # Enable detailed tokenization logging
        # Allow environment variable override for easy debugging
        if os.getenv("LOG_TOKENIZED_MESSAGES"):
            cls.log_tokenized_messages = (
                os.getenv("LOG_TOKENIZED_MESSAGES", "true").lower() == "true"
            )

        # Configure tokenization logs volume path
        cls.tokenization_logs_path = config.actor_rollout_ref.rollout.multi_turn.get(
            "tokenization_logs_path",
            os.getenv("TOKENIZATION_LOGS_PATH", "/mnt/tokenization_logs"),
        )

        print(
            f"🔤 DEBUG: Tokenized message logging enabled: {cls.log_tokenized_messages}"
        )
        if cls.log_tokenized_messages:
            print(
                "🔤 DEBUG: Will log detailed tokenization info for every generation step"
            )
            print(
                f"🔤 DEBUG: Tokenization logs will be written to: {cls.tokenization_logs_path}"
            )

        # TOREVIEW (Shankha): Tool initialization commented out - using Modal API instead
        # tool_config_path = config.actor_rollout_ref.rollout.multi_turn.tool_config_path
        # tool_list = initialize_tools_from_config(tool_config_path) if tool_config_path else []
        # cls.tools = {tool.name: tool for tool in tool_list}
        # cls.tool_schemas = [tool.tool_schema.model_dump(exclude_unset=True, exclude_none=True) for tool in tool_list]
        # cls.tool_parser = ToolParser.get_tool_parser(config.actor_rollout_ref.rollout.multi_turn.format, cls.tokenizer)
        # print(f"Initialized tools: {cls.tools}")

        # TOREVIEW (Shankha): Initialize Modal-specific configuration
        # cls.modal_base_url = config.actor_rollout_ref.rollout.multi_turn.get("modal_base_url", "https://fairies--incremental-leader-agent-api")
        cls.modal_base_url = config.actor_rollout_ref.rollout.multi_turn.get(
            "modal_base_url", "https://fairies--incremental-leader-agent-api"
        )

        cls.modal_timeout = config.actor_rollout_ref.rollout.multi_turn.get(
            "modal_timeout", 3000
        )
        cls.code_pattern = re.compile(
            r"<code>(.*?)</code>", re.DOTALL
        )  # TOREVIEW (Shankha): Pattern to extract code blocks

        # NEW: Modal endpoint configuration for text generation
        cls.use_modal_endpoint = config.actor_rollout_ref.rollout.multi_turn.get(
            "use_modal_endpoint", False
        )
        cls.modal_chat_endpoint = config.actor_rollout_ref.rollout.multi_turn.get(
            "modal_chat_endpoint",
            "https://fairies--vllm-global-step-900-cons-7514578f-serve.modal.run/v1/chat/completions",
        )
        cls.modal_model_name = config.actor_rollout_ref.rollout.multi_turn.get(
            "modal_model_name", "vllm-global-step-900-cons-7514578f"
        )

        # NEW: Oracle generation configuration
        cls.use_oracle_generation = config.actor_rollout_ref.rollout.multi_turn.get(
            "use_oracle_generation", False
        )
        cls.use_random_rewards = (
            os.getenv("USE_RANDOM_REWARDS", "false").lower() == "true"
        )
        # cls.use_subleader_oracle = config.actor_rollout_ref.rollout.multi_turn.get("use_subleader_oracle", False)

        # DEBUG: Print oracle configuration clearly
        print(f"🔮 DEBUG: Oracle generation enabled: {cls.use_oracle_generation}")
        print(f"🎲 DEBUG: Random rewards enabled: {cls.use_random_rewards}")
        # print(f"📁 DEBUG: Subleader oracle enabled: {cls.use_subleader_oracle}")
        # _log_to_modal_volume(f"🔮 DEBUG: Subleader oracle enabled: {cls.use_subleader_oracle}")
        print(
            f"🔧 DEBUG: USE_ORACLE_GENERATION env: {os.getenv('USE_ORACLE_GENERATION', 'not_set')}"
        )
        print(
            f"🔧 DEBUG: USE_RANDOM_REWARDS env: {os.getenv('USE_RANDOM_REWARDS', 'not_set')}"
        )
        print(
            f"🔧 DEBUG: Config oracle value: {config.actor_rollout_ref.rollout.multi_turn.get('use_oracle_generation', 'NOT_FOUND')}"
        )
        # Oracle file configuration - expect these to be properly configured
        cls.oracle_messages_file = config.actor_rollout_ref.rollout.multi_turn.get(
            "oracle_messages_file"
        )
        cls.oracle_messages_dir = config.actor_rollout_ref.rollout.multi_turn.get(
            "oracle_messages_dir"
        )

        print(f"🔮 Oracle messages file: {cls.oracle_messages_file}")
        print(f"🔮 Oracle messages dir: {cls.oracle_messages_dir}")
        cls.oracle_messages = None
        cls.oracle_assistant_index = 0
        cls.oracle_user_index = 0
        cls._last_loaded_oracle_file = (
            None  # Track the loaded oracle file path for finding solution.patch
        )

        print(f"Initialized Modal agent with base URL: {cls.modal_base_url}")
        print(f"Random rewards enabled: {cls.use_random_rewards}")
        if cls.use_oracle_generation:
            print(f"🔮 Oracle generation enabled")

            # Load oracle file immediately if configured
            if cls.oracle_messages_file and os.path.isfile(cls.oracle_messages_file):
                print(f"✅ Loading oracle file: {cls.oracle_messages_file}")
                cls._load_oracle_messages()
            elif cls.oracle_messages_dir and os.path.isdir(cls.oracle_messages_dir):
                print(f"✅ Oracle directory configured: {cls.oracle_messages_dir}")
            else:
                raise ValueError(
                    f"Oracle generation enabled but no valid oracle_messages_file or oracle_messages_dir configured"
                )
        elif cls.use_modal_endpoint:
            print(
                f"Using Modal endpoint for text generation: {cls.modal_chat_endpoint}"
            )
        else:
            print("Using server_manager for text generation")

        # Normalize modal endpoint helpers to avoid malformed hostnames
        def _compose_endpoint(path_suffix: str) -> str:
            base = cls.modal_base_url.rstrip("/")
            # Modal converts function names with underscores to hyphens in URLs
            # e.g., init_sandbox -> init-sandbox
            # Remove any leading hyphens or slashes from the suffix
            normalized_suffix = path_suffix.lstrip("/-")
            if base.endswith(".modal.run"):
                # Full domain provided: use path-based endpoints
                return f"{base}/{normalized_suffix}"
            # Prefix provided: construct subdomain per Modal convention
            # Modal app name: incremental-leader-agent-api
            # Function: init_sandbox -> URL: incremental-leader-agent-api-init-sandbox.modal.run
            return f"{base}-{normalized_suffix}.modal.run"

        cls._endpoint = staticmethod(_compose_endpoint)

        # TOREVIEW (Shankha): Initialize truncation configuration for AST-based compaction
        cls.truncation_strategy = config.actor_rollout_ref.rollout.multi_turn.get(
            "truncation_strategy", None
        )
        cls.truncation_max_tokens = config.actor_rollout_ref.rollout.multi_turn.get(
            "truncation_max_tokens", 16000
        )
        cls.enable_truncation = True
        cls.apply_chat_template_kwargs = config.data.get(
            "apply_chat_template_kwargs", {}
        )
        cls.prompt_length = config.actor_rollout_ref.rollout.prompt_length
        cls.response_length = config.actor_rollout_ref.rollout.response_length

        logger.info(
            f"🔧 DEBUG: Configured prompt_length: {cls.prompt_length}, response_length: {cls.response_length}"
        )
        logger.info(
            f"🔧 DEBUG: Configured truncation_max_tokens: {cls.truncation_max_tokens}, enable_truncation: {cls.enable_truncation}"
        )

        # TOREVIEW (Jeffrey) Initialize LRU cache for tokenization
        cls.enable_tokenization_cache = config.actor_rollout_ref.rollout.multi_turn.get(
            "enable_tokenization_cache", True
        )
        cls._cached_apply_chat_template = lru_cache(
            maxsize=1000
        )(  # could probably make maxsize larger if you wanted
            cls._apply_chat_template_worker
        )

    @classmethod
    def _load_oracle_messages(cls):
        """Load oracle messages from JSON file"""
        try:
            with open(cls.oracle_messages_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                cls.oracle_messages = data.get("messages", [])
                cls.oracle_assistant_index = 0
                cls.oracle_user_index = 0
                print(f"✅ Loaded {len(cls.oracle_messages)} oracle messages")

                # Filter messages for replay
                assistant_messages = [
                    msg for msg in cls.oracle_messages if msg.get("role") == "assistant"
                ]
                user_messages = [
                    msg for msg in cls.oracle_messages if msg.get("role") == "user"
                ]
                print(
                    f"✅ Found {len(assistant_messages)} assistant messages and {len(user_messages)} user messages to replay"
                )

        except Exception as e:
            logger.error(
                f"Failed to load oracle messages from {cls.oracle_messages_file}: {e}"
            )
            cls.oracle_messages = []
            cls.oracle_assistant_index = 0
            cls.oracle_user_index = 0

    @staticmethod
    @lru_cache(maxsize=2048)
    def _find_oracle_file(
        oracle_dir: str, instance_id: str, use_subleader_oracle: bool = False
    ) -> str | None:  # use_subleader_oracle param kept for compatibility but not used
        """Find oracle JSON file for a given instance_id under oracle_dir.

        Expected structure:
        - Normal mode: {oracle_dir}/{instance_id}/ipynbs_subleader/SWEB_*_main_messages.json
        # - Subleader mode: {oracle_dir}/ipynbs_subleader_v4/complete_trajectory_main_messages.json  # Commented out

        Returns the first matching file or None if not found.
        """
        if not oracle_dir or not os.path.isdir(oracle_dir) or not instance_id:
            return None

        logger.info(f"🔍 Looking for oracle file for instance: {instance_id}")
        logger.info(f"   Base directory: {oracle_dir}")

        # First, try the expected path structure
        expected_dir = os.path.join(
            oracle_dir, instance_id, "ipynbs_subleader"
        )  # Note: 'ipynbs_subleader' is just a directory name, not subleader functionality
        logger.info(f"   Checking expected directory: {expected_dir}")

        if os.path.isdir(expected_dir):
            logger.info(
                f"   ✅ Directory exists, looking for SWEB_*_main_messages.json files..."
            )

            # List all files in the directory
            try:
                files = os.listdir(expected_dir)
                logger.info(f"   Found {len(files)} files in directory")

                # Look for SWEB_*_main_messages.json pattern
                sweb_files = []
                for fname in files:
                    if re.match(r"^SWEB_.*_main_messages\.json$", fname):
                        full_path = os.path.join(expected_dir, fname)
                        sweb_files.append(full_path)
                        logger.info(f"   ✅ Found SWEB oracle file: {fname}")

                if sweb_files:
                    # Return the first one (or could sort for consistency)
                    selected = sorted(sweb_files)[0]
                    logger.info(
                        f"   📄 Selected oracle file: {os.path.basename(selected)}"
                    )
                    return selected
                else:
                    logger.warning(
                        f"   ⚠️ No SWEB_*_main_messages.json files found in {expected_dir}"
                    )

            except Exception as e:
                logger.error(f"   ❌ Error reading directory {expected_dir}: {e}")
        else:
            logger.warning(f"   ⚠️ Expected directory does not exist: {expected_dir}")

        # Fallback: search recursively for any path containing instance_id
        logger.info(f"   Falling back to recursive search...")
        candidates = []

        try:
            for root, dirs, files in os.walk(oracle_dir):
                # Check if this directory is relevant to our instance
                if instance_id in root:
                    # Look for SWEB files in this directory
                    for fname in files:
                        if re.match(r"^SWEB_.*_main_messages\.json$", fname):
                            full_path = os.path.join(root, fname)
                            candidates.append(full_path)
                            logger.debug(f"   Found candidate: {full_path}")

                            # Prefer files in ipynbs_subleader directories (just a directory name)
                            if "ipynbs_subleader" in root:
                                logger.info(
                                    f"   ✅ Found SWEB file in ipynbs_subleader: {full_path}"
                                )  # Note: 'ipynbs_subleader' is just a directory name
                                return full_path

        except Exception as e:
            logger.error(f"   ❌ Error during recursive search: {e}")

        # Return the first candidate if any were found
        if candidates:
            selected = sorted(candidates)[0]
            logger.info(f"   📄 Selected oracle file from fallback search: {selected}")
            return selected

        logger.warning(f"⚠️ No oracle file found for instance_id: {instance_id}")
        return None

    def _ensure_oracle_loaded_for_instance(self, instance_id: str) -> None:
        """Ensure self.oracle_messages is loaded for the given instance_id.

        If a per-instance file is found under oracle_messages_dir, load it; otherwise
        fall back to class-configured oracle_messages_file (if any).
        """
        if not self.use_oracle_generation:
            return

        logger.info(f"🔮 Ensuring oracle loaded for instance: {instance_id}")

        # If already loaded for this instance, skip
        if getattr(self, "_loaded_oracle_instance_id", None) == instance_id and getattr(
            self, "oracle_messages", None
        ):
            messages = getattr(self, "oracle_messages", [])
            logger.info(
                f"✅ Oracle already loaded for {instance_id}: {len(messages)} messages"
            )
            return

        selected_file = None
        if getattr(self, "oracle_messages_dir", None):
            logger.info(
                f"🔍 Searching for oracle file in directory: {self.oracle_messages_dir}"
            )
            selected_file = self._find_oracle_file(
                self.oracle_messages_dir, instance_id, False
            )  # self.use_subleader_oracle)
            if selected_file:
                logger.info(f"✅ Found oracle file in directory: {selected_file}")

        if (
            not selected_file
            and getattr(self, "oracle_messages_file", None)
            and os.path.isfile(self.oracle_messages_file)
        ):
            selected_file = self.oracle_messages_file
            logger.info(f"📄 Using configured oracle file: {selected_file}")

        if not selected_file:
            # Oracle data should always be available - this is an error
            raise FileNotFoundError(
                f"Oracle file not found for instance {instance_id}. "
                f"Searched directory: {getattr(self, 'oracle_messages_dir', None)}, "
                f"Configured file: {getattr(self, 'oracle_messages_file', None)}"
            )

        # Load file
        try:
            logger.info(f"📥 Loading oracle file: {selected_file}")
            logger.info(f"   File size: {os.path.getsize(selected_file)} bytes")
            logger.info(f"   File name: {os.path.basename(selected_file)}")
            # if self.use_subleader_oracle:
            #     self.log_to_modal_volume(f"Loading subleader oracle messages from: {self.oracle_messages_dir}")
            #     subleader_dir = os.path.join(self.oracle_messages_dir, "ipynbs_subleader_v4")
            #     self.load_oracle_subleader_messages(subleader_dir)
            with open(selected_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.oracle_messages = data.get("messages", [])
                self.oracle_assistant_index = 0
                self.oracle_user_index = 0
                self._loaded_oracle_instance_id = instance_id
                self._last_loaded_oracle_file = (
                    selected_file  # Store the path for finding solution.patch
                )

                # Log detailed breakdown
                assistant_msgs = [
                    msg
                    for msg in self.oracle_messages
                    if msg.get("role") == "assistant"
                ]
                user_msgs = [
                    msg for msg in self.oracle_messages if msg.get("role") == "user"
                ]
                system_msgs = [
                    msg for msg in self.oracle_messages if msg.get("role") == "system"
                ]

                logger.info(f"✅ Loaded oracle file for {instance_id}: {selected_file}")
                logger.info(f"   Total messages: {len(self.oracle_messages)}")
                logger.info(f"   Assistant messages: {len(assistant_msgs)}")
                logger.info(f"   User messages: {len(user_msgs)}")
                logger.info(f"   System messages: {len(system_msgs)}")

                # Log first and last assistant message previews
                if assistant_msgs:
                    first_content = assistant_msgs[0].get("content", "")
                    if isinstance(first_content, list):
                        first_content = str(first_content)
                    logger.info(
                        f"   First assistant message preview: {first_content[:150]}..."
                    )

                    last_content = assistant_msgs[-1].get("content", "")
                    if isinstance(last_content, list):
                        last_content = str(last_content)
                    logger.info(
                        f"   Last assistant message preview: {last_content[:150]}..."
                    )

        except Exception as e:
            logger.error(
                f"❌ Failed to load oracle file {selected_file} for {instance_id}: {e}"
            )
            import traceback

            logger.error(f"Traceback: {traceback.format_exc()}")
            self.oracle_messages = []
            self.oracle_assistant_index = 0
            self.oracle_user_index = 0
            self._loaded_oracle_instance_id = instance_id

    @classmethod
    def _apply_chat_template_worker(cls, messages_tuple, processor_kwargs_tuple):
        # Convert back from tuples (since lru_cache needs hashable arguments)
        messages = list(messages_tuple)
        processor_kwargs = dict(processor_kwargs_tuple)

        return cls.processor.apply_chat_template(
            messages,
            add_generation_prompt=True,
            tokenize=False,
            **processor_kwargs,
        )

    async def _generate_with_modal_endpoint(
        self, messages, sampling_params, request_id
    ):
        """Generate text using Modal chat completion endpoint"""
        from verl.workers.rollout.async_server import TokenOutput

        async with httpx.AsyncClient(
            timeout=self.modal_timeout, follow_redirects=True
        ) as client:
            # Prepare OpenAI-compatible request
            request_data = {
                "model": self.modal_model_name,
                "messages": messages,
                "max_tokens": sampling_params.get("max_tokens", 100),
                "temperature": sampling_params.get("temperature", 0.7),
                "top_p": sampling_params.get("top_p", 1.0),
                "stream": False,
            }

            # Add logprobs if requested
            if sampling_params.get("logprobs"):
                request_data["logprobs"] = True
                request_data["top_logprobs"] = 5

            try:
                # Log the request details for debugging
                logger.info(f"Making Modal API request to: {self.modal_chat_endpoint}")
                logger.info(f"Request data: {json.dumps(request_data, indent=2)}")

                response = await client.post(
                    self.modal_chat_endpoint,
                    json=request_data,
                    headers={"Content-Type": "application/json"},
                )

                logger.info(f"Modal API response status: {response.status_code}")
                logger.info(f"Modal API response headers: {dict(response.headers)}")

                # Capture response content BEFORE raise_for_status
                response_content = None
                try:
                    response_content = response.content.decode("utf-8")
                    logger.info(
                        f"Modal API response content length: {len(response_content)} chars"
                    )
                except Exception as decode_err:
                    logger.error(f"Failed to decode response content: {decode_err}")
                    response_content = str(response.content)

                # Try to parse JSON response content before checking status
                response_json = None
                if response_content:
                    try:
                        response_json = json.loads(response_content)
                        logger.info(
                            f"Modal API response JSON: {json.dumps(response_json, indent=2)}"
                        )
                    except json.JSONDecodeError as json_err:
                        logger.error(f"Response content is not valid JSON: {json_err}")
                        logger.error(f"Raw response content: {response_content}")

                # Now check status and include response content in error
                if response.status_code != 200:
                    error_msg = f"HTTP {response.status_code} from Modal API"
                    if response_json and "error" in response_json:
                        error_msg += f": {response_json['error']}"
                    elif response_content:
                        error_msg += f": {response_content[:500]}..."
                    logger.error(error_msg)
                    raise Exception(error_msg)

                response.raise_for_status()

                response_data = response.json()

                # Extract response text
                choices = response_data.get("choices", [])
                if not choices:
                    logger.error("No choices returned from modal endpoint")
                    return TokenOutput(token_ids=[], log_probs=None)

                choice = choices[0]
                response_text = choice["message"]["content"]

                # Save LLM interaction to JSONL file
                save_llm_interaction(messages, response_text)

                # Convert response text to token IDs
                response_ids = self.tokenizer.encode(
                    response_text, add_special_tokens=False
                )

                # Extract logprobs if available
                log_probs = None
                if sampling_params.get("logprobs") and "logprobs" in choice:
                    log_probs = []
                    if choice["logprobs"] and "content" in choice["logprobs"]:
                        for token_info in choice["logprobs"]["content"]:
                            log_probs.append(token_info.get("logprob", 0.0))

                    # Ensure log_probs matches response_ids length
                    while len(log_probs) < len(response_ids):
                        log_probs.append(0.0)
                    log_probs = log_probs[: len(response_ids)]

                return TokenOutput(token_ids=response_ids, log_probs=log_probs)

            except Exception as e:
                logger.error(f"Error calling Modal endpoint: {e}")

                # If it's an HTTP error, show detailed response information
                if hasattr(e, "response"):
                    response = e.response
                    logger.error(f"HTTP Response Status: {response.status_code}")
                    logger.error(f"HTTP Response Headers: {dict(response.headers)}")

                    # Capture and parse response content
                    try:
                        response_content = response.content.decode("utf-8")
                        logger.error(
                            f"HTTP Response Content ({len(response_content)} chars): {response_content}"
                        )

                        # Try to parse as JSON to get structured error
                        try:
                            error_json = json.loads(response_content)
                            logger.error(
                                f"HTTP Response JSON Error: {json.dumps(error_json, indent=2)}"
                            )
                        except json.JSONDecodeError:
                            logger.error("HTTP Response is not valid JSON")

                    except Exception as decode_err:
                        logger.error(f"Failed to decode response content: {decode_err}")
                        logger.error(f"HTTP Response Raw Content: {response.content}")

                # Fallback to empty response
                return TokenOutput(token_ids=[], log_probs=None)

    async def _generate_with_oracle(
        self, messages, is_subleader
    ):  # is_subleader param kept for compatibility but not used
        """Generate text using oracle messages (replay assistant responses)"""
        from verl.workers.rollout.async_server import TokenOutput

        current_messages = self.oracle_messages

        # Oracle messages should always be loaded
        if current_messages is None or len(current_messages) == 0:
            raise RuntimeError(
                f"Oracle messages not loaded for instance {getattr(self, '_loaded_oracle_instance_id', 'unknown')}"
            )

        # Find next assistant message to replay
        assistant_messages = [
            msg for msg in current_messages if msg.get("role") == "assistant"
        ]

        # Check if we have any assistant messages at all
        if not assistant_messages:
            logger.warning(
                f"No assistant messages found in oracle data for instance {getattr(self, '_loaded_oracle_instance_id', 'unknown')}"
            )
            return TokenOutput(token_ids=[], log_probs=None)

        # if is_subleader == 0:
        if self.oracle_assistant_index >= len(assistant_messages):
            logger.warning(
                f"Oracle assistant index {self.oracle_assistant_index} exceeds available assistant messages ({len(assistant_messages)})"
            )
            # Return empty response when we run out of oracle messages
            return TokenOutput(token_ids=[], log_probs=None)
        # else:
        #     if self.subleader_oracle_assistant_index[is_subleader] >= len(assistant_messages):
        #         logger.warning(f"Oracle assistant index {self.subleader_oracle_assistant_index[is_subleader]} exceeds available assistant messages ({len(assistant_messages)})")
        #         # Return empty response when we run out of oracle messages
        #         return TokenOutput(token_ids=[], log_probs=None)

        # Get the current assistant message to replay
        # if is_subleader == 0:
        current_message = assistant_messages[self.oracle_assistant_index]
        self.oracle_assistant_index += 1
        # else:
        #     current_message = assistant_messages[self.subleader_oracle_assistant_index[is_subleader]]
        #     self.subleader_oracle_assistant_index[is_subleader] += 1

        # Extract content from the message
        content = current_message.get("content", "")
        if isinstance(content, list):
            # Handle structured content (like from Claude API)
            text_content = ""
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text":
                    text_content += item.get("text", "")
                elif isinstance(item, str):
                    text_content += item
            content = text_content

        # Fix common typos in oracle content as well
        original_content = content
        content = self._fix_common_typos(content)
        if content != original_content:
            logger.info(
                f"🔮 ORACLE_TYPO_FIX: Applied typo corrections to oracle content"
            )

        logger.info(
            f"Oracle replaying assistant message {self.oracle_assistant_index}/{len(assistant_messages)}"
        )
        logger.info(f"Oracle content length: {len(content)} chars")

        # Save the oracle interaction for logging
        save_llm_interaction(messages, content)

        # Tokenize the oracle response
        response_ids = self.tokenizer.encode(content, add_special_tokens=False)

        # Generate dummy log probabilities (as requested: 0.5 for each token)
        # Note: log_probs should be len(response_ids) - 1 if we exclude the first token
        # But based on the user's comment, let's use len(response_ids) for now
        log_probs = [0.5] * len(response_ids) if response_ids else None

        logger.info(
            f"Oracle generated {len(response_ids)} tokens with {len(log_probs) if log_probs else 0} log_probs"
        )

        return TokenOutput(token_ids=response_ids, log_probs=log_probs)

    def _get_next_oracle_user_message(self):
        """Get the next user message from oracle for fake execution results"""
        # Oracle messages should always be loaded
        if self.oracle_messages is None:
            raise RuntimeError(
                f"Oracle messages not loaded for instance {getattr(self, '_loaded_oracle_instance_id', 'unknown')}"
            )

        user_messages = [
            msg for msg in self.oracle_messages if msg.get("role") == "user"
        ]

        if self.oracle_user_index >= len(user_messages):
            logger.warning(
                f"Oracle user index {self.oracle_user_index} exceeds available user messages ({len(user_messages)})"
            )
            return "Oracle user message not available"

        # Get the current user message to use as fake execution result
        current_message = user_messages[self.oracle_user_index]
        self.oracle_user_index += 1

        # Extract content from the message
        content = current_message.get("content", "")
        if isinstance(content, list):
            # Handle structured content (like from Claude API)
            text_content = ""
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text":
                    text_content += item.get("text", "")
                elif isinstance(item, str):
                    text_content += item
            content = text_content

        logger.info(
            f"Oracle using user message {self.oracle_user_index}/{len(user_messages)} as fake execution result"
        )
        logger.info(f"Oracle user content preview: {content[:200]}...")

        return content

    def _extract_solution_from_oracle_messages(self):
        """Extract the solution patch from solution.patch file in the oracle directory"""
        logger.info(
            f"🔍 Looking for solution.patch file for instance: {getattr(self, '_loaded_oracle_instance_id', 'unknown')}"
        )

        # First, try to find solution.patch file based on the oracle directory structure
        if (
            hasattr(self, "_loaded_oracle_instance_id")
            and self._loaded_oracle_instance_id
        ):
            instance_id = self._loaded_oracle_instance_id

            # Try different possible locations for solution.patch
            possible_paths = []

            # If we have oracle_messages_dir, look for solution.patch there
            if hasattr(self, "oracle_messages_dir") and self.oracle_messages_dir:
                base_dir = self.oracle_messages_dir

                # Pattern 1: {base_dir}/noninteractive_results_swe_gym_train_rest/{instance_id}/solution.patch
                path1 = os.path.join(
                    base_dir,
                    "noninteractive_results_swe_gym_train_rest",
                    instance_id,
                    "solution.patch",
                )
                possible_paths.append(path1)

                # Pattern 2: {base_dir}/{instance_id}/solution.patch
                path2 = os.path.join(base_dir, instance_id, "solution.patch")
                possible_paths.append(path2)

                # Pattern 3: Same directory as the oracle messages file
                if (
                    hasattr(self, "_last_loaded_oracle_file")
                    and self._last_loaded_oracle_file
                ):
                    oracle_dir = os.path.dirname(self._last_loaded_oracle_file)
                    # Go up one level from ipynbs_subleader to instance directory
                    if (
                        "ipynbs_subleader" in oracle_dir
                    ):  # Note: 'ipynbs_subleader' is just a directory name
                        instance_dir = os.path.dirname(oracle_dir)
                        path3 = os.path.join(instance_dir, "solution.patch")
                        possible_paths.append(path3)

            # Try each possible path
            for patch_path in possible_paths:
                logger.info(f"   Checking for solution.patch at: {patch_path}")
                if os.path.exists(patch_path):
                    try:
                        with open(patch_path, "r", encoding="utf-8") as f:
                            patch_content = f.read()
                        logger.info(f"✅ Found solution.patch file: {patch_path}")
                        logger.info(f"   Patch size: {len(patch_content)} characters")
                        logger.info(f"   Patch preview: {patch_content[:200]}...")
                        return patch_content
                    except Exception as e:
                        logger.error(
                            f"❌ Error reading solution.patch from {patch_path}: {e}"
                        )

            logger.warning(f"⚠️ No solution.patch file found for instance {instance_id}")
            logger.warning(f"   Searched paths: {possible_paths}")

        # Fallback: Try to extract from oracle messages (original logic)
        logger.info("📝 Falling back to extracting solution from oracle messages...")

        if not self.oracle_messages:
            logger.error("❌ No oracle messages loaded!")
            return "No oracle messages loaded"

        # Log message types and counts
        assistant_msgs = [
            msg for msg in self.oracle_messages if msg.get("role") == "assistant"
        ]
        user_msgs = [msg for msg in self.oracle_messages if msg.get("role") == "user"]
        logger.info(
            f"📊 Oracle message breakdown: {len(assistant_msgs)} assistant, {len(user_msgs)} user messages"
        )

        # Look for messages that contain solution patches or git diffs
        for idx, message in enumerate(self.oracle_messages):
            if message.get("role") == "assistant":
                content = message.get("content", "")

                # Handle structured content
                if isinstance(content, list):
                    text_content = ""
                    for item in content:
                        if isinstance(item, dict) and item.get("type") == "text":
                            text_content += item.get("text", "")
                        elif isinstance(item, str):
                            text_content += item
                    content = text_content

                # Look for git diff patterns
                if content and ("diff --git" in content or content.startswith("diff")):
                    logger.info(
                        f"✅ Found solution patch in oracle message {idx}: {len(content)} characters"
                    )
                    return content

                # Check for unified diff format
                if (
                    content
                    and "\n@@" in content
                    and ("\n+" in content or "\n-" in content)
                ):
                    logger.info(f"✅ Found unified diff format in message {idx}")
                    return content

        logger.warning(
            "⚠️ No solution patch found in oracle messages or solution.patch file"
        )
        return "No solution patch found"

    def _fix_common_typos(self, text: str) -> str:
        """Fix common typos in model output before processing.

        Args:
            text: Original text from model

        Returns:
            Text with typos corrected
        """
        if not text:
            return text

        # Fix the specific typo: Sequence[Tool] -> Sequence[BaseTool]
        fixed_text = text.replace("Sequence[Tool]", "Sequence[BaseTool]")

        # Log if we made any changes
        if fixed_text != text:
            logger.info(
                f"🔧 TYPO_FIX: Replaced 'Sequence[Tool]' with 'Sequence[BaseTool]'"
            )

        # Add more typo fixes here as needed in the future
        # Example:
        # fixed_text = fixed_text.replace("other_typo", "correct_spelling")

        return fixed_text

    def extract_code_from_response(self, response: str) -> list[str]:
        """Extract code from response using simple, proven approach.
        Only extracts explicitly marked code blocks to avoid syntax errors.
        """
        extracted_blocks = []

        # Simple <code> tag extraction (proven to work)
        i = 0
        while i < len(response):
            if response[i : i + 6] == "<code>":
                opening_positions = [i + 6]
                i += 6
                inner_blocks = []

                while i < len(response) and opening_positions:
                    if response[i : i + 6] == "<code>":
                        opening_positions.append(i + 6)
                        i += 6
                    elif response[i : i + 7] == "</code>":
                        if opening_positions:
                            start = opening_positions.pop()
                            content = response[start:i]

                            if not opening_positions:
                                extracted_blocks.append(content.strip())
                            else:
                                inner_blocks.append(content.strip())
                        i += 7
                    else:
                        i += 1

                if opening_positions and inner_blocks:
                    extracted_blocks.extend(inner_blocks)
            else:
                i += 1

        # Also try ```python blocks as backup
        if not extracted_blocks:
            import re

            python_pattern = r"```python\n(.*?)```"
            python_matches = re.findall(python_pattern, response, re.DOTALL)
            if python_matches:
                extracted_blocks.extend(python_matches)
                logger.info(f"Found {len(python_matches)} ```python code blocks")

        # Filter out empty blocks and return
        result = [block for block in extracted_blocks if block.strip()]

        if result:
            logger.info(f"Successfully extracted {len(result)} code block(s)")
        else:
            logger.warning("No code blocks could be extracted from response")

        return result

    @rollout_trace_op
    async def run(
        self, sampling_params: dict[str, Any], **kwargs
    ) -> list[AgentLoopOutput]:
        instance_id = kwargs.get("instance_id", "default_instance")
        logger.info(f"🚀 TRAJECTORY STARTED for instance: {instance_id}")
        logger.info(f"   Oracle generation enabled: {self.use_oracle_generation}")
        logger.info(f"   Modal endpoint enabled: {self.use_modal_endpoint}")
        logger.info(f"   Random rewards enabled: {self.use_random_rewards}")
        logger.info(f"   ⏰ Start time: {time.strftime('%H:%M:%S')}")

        # Debug kwargs to understand what's being passed
        logger.info(f"📋 Kwargs keys: {list(kwargs.keys())}")
        if "task_prompt" in kwargs:
            task_prompt_len = len(kwargs["task_prompt"]) if kwargs["task_prompt"] else 0
            logger.info(f"📋 task_prompt length in kwargs: {task_prompt_len} chars")
        else:
            logger.warning(f"⚠️ task_prompt NOT in kwargs!")

        # Wrap entire agent loop in try-catch to handle any failures gracefully
        return await self._run_agent_loop_safe(sampling_params, **kwargs)

    async def _run_notebook_session(
        self,
        client: httpx.AsyncClient,
        instance_id: str,
        run_id: str,
        notebook_id: str,
        conversation_messages: List[Dict[str, Any]],
        sampling_params: Dict[str, Any],
        is_subleader: int = 0,  # Param kept for compatibility but not used
        request_id: str = "",
        image_data: Optional[Any] = None,
        first_cell_content: Optional[str] = None,
        first_cell_results: Optional[str] = None,
    ) -> Tuple[List[AgentLoopOutput], float, Dict[str, Any]]:
        """Run a notebook session. # (leader or subleader) - subleader functionality commented out

        Returns:
            - outputs: List of AgentLoopOutput objects created during the session
            - sequence_gen_time: Time spent in sequence generation (for metrics)
            - final_conversation_message: Final conversation message
        """
        # if is_subleader > 1:
        #     dummy_final_conversation_message = {
        #         "thinking": "",
        #         "output": "dummy notebook session",
        #         "tool_calls": []
        #     }
        #     return [], 0.0, dummy_final_conversation_message
        # Make a working copy of messages to avoid modifying the input
        messages = copy.deepcopy(conversation_messages)

        # Note: We'll apply truncation and tokenization after populating conversation with first cell content
        # This ensures we tokenize the actual conversation, not an empty message list

        # Initialize session state
        # prompt_ids = initial_prompt_ids.copy() if initial_prompt_ids else []
        # train_prompt_ids = initial_train_prompt_ids.copy() if initial_train_prompt_ids else []
        # Note: response_mask and response_logprobs are initialized after tokenizing the first cell messages
        outputs: List[AgentLoopOutput] = []
        # Note: user_turns and assistant_turns track interactive turns after initial context
        assistant_turns = 0
        metrics: Dict[str, Any] = {}
        sequence_gen_time = 0.0
        # self.log_to_modal_volume(f"🔮 SUBLEADER_{is_subleader}: Running notebook session", get_subleader_log_file_path(run_id, notebook_id, is_subleader))

        # Get first cell data from sandbox initialization (passed from _run_agent_loop_safe)
        # Add first cell content to conversation
        if first_cell_content:
            # conversation_messages.append({"content": first_cell_content, "role": "user"})
            conversation_messages.append(
                {"role": "user", "content": first_cell_content}
            )
            logger.info(f"🔧 FIRST_CELL: Added first cell content to conversation")
            logger.info(
                f"📝 CONTEXT_ADDED [{instance_id}]: First cell code ({len(first_cell_content)} chars): {first_cell_content}"
            )
        else:
            logger.warning(
                f"🔧 FIRST_CELL: No first cell content received from init_sandbox"
            )

        # Add first cell results to conversation
        if first_cell_results:
            # conversation_messages.append({"content": first_cell_results, "role": "user"})
            conversation_messages.append(
                {"role": "user", "content": first_cell_results}
            )
            logger.info(
                f"🔧 FIRST_CELL: Added first cell output to conversation (length: {len(first_cell_results)} chars)"
            )
            logger.info(
                f"📝 CONTEXT_ADDED [{instance_id}]: First cell output ({len(first_cell_results)} chars): {first_cell_results}"
            )
        else:
            logger.warning(
                f"🔧 FIRST_CELL: No first cell output received from init_sandbox"
            )

        # Safety check: Ensure conversation_messages is not empty before starting generation loop
        if not conversation_messages:
            logger.warning(
                "🚨 WARNING: conversation_messages is empty after first cell execution - adding fallback message"
            )
            # fallback_content = "I need to work on this Excel task. Let me start by analyzing what needs to be done."
            # conversation_messages.append({"content": fallback_content, "role": "user"})
            # logger.info(f"📝 CONTEXT_ADDED [{instance_id}]: Fallback message ({len(fallback_content)} chars): {fallback_content}")

        # Now apply truncation and tokenization after we have actual conversation content
        logger.info(
            f"🔧 TOKENIZATION: About to tokenize conversation with {len(conversation_messages)} messages"
        )
        messages = await self._apply_initial_truncation(conversation_messages)
        prompt_ids = await self._tokenize_chat(messages, add_generation_prompt=True)
        train_prompt_ids = prompt_ids.copy()  # Preserve initial prompt for training
        logger.info(f"🔧 TOKENIZATION: Generated {len(prompt_ids)} prompt tokens")

        # Log the initial tokenized messages to volume
        self._log_tokenized_messages(
            messages, prompt_ids, "INITIAL_TOKENIZATION", instance_id, run_id
        )

        # Initialize response_mask and response_logprobs as empty lists
        # They will track only the response tokens generated after train_prompt_ids
        # The initial prompt tokens are not part of the response
        response_mask = []
        response_logprobs = []
        logger.info(
            f"🔧 FIRST_CELL: Initialized empty response_mask and response_logprobs (will track only response tokens)"
        )

        # Initialize user_turns to 0
        # The first cell messages are part of the initial context, not interactive turns
        # Interactive turns are counted only for back-and-forth after the initial setup
        user_turns = 0
        logger.info(
            f"🔧 FIRST_CELL: Initialized user_turns to 0 (first cell messages are initial context, not turns)"
        )

        # Update conversation_messages to reflect any truncation
        conversation_messages = copy.deepcopy(messages)

        # self.log_to_modal_volume(f"🔮 SUBLEADER_{is_subleader}: finished running initial code blocks", get_subleader_log_file_path(run_id, notebook_id, is_subleader))
        #
        # self.log_to_modal_volume(f"🔮 SUBLEADER_{is_subleader}: starting main generation/execution loop", get_subleader_log_file_path(run_id, notebook_id, is_subleader))
        # Main generation/execution loop
        while True:
            # Apply truncation before generation if enabled
            logger.info(
                f"🔧 DEBUG: Current prompt_ids length: {len(prompt_ids)}, truncation_max_tokens: {self.truncation_max_tokens}"
            )
            if self.enable_truncation and (
                len(prompt_ids) > self.truncation_max_tokens
                or len(prompt_ids[len(train_prompt_ids) :]) > self.max_response_length
            ):
                if len(prompt_ids) > self.truncation_max_tokens:
                    logger.info(
                        f"🔄 TRUNCATION TRIGGERED: {len(prompt_ids)} tokens > {self.truncation_max_tokens}"
                    )
                if len(prompt_ids[len(train_prompt_ids) :]) > self.max_response_length:
                    logger.info(
                        f"🔄 TRUNCATION TRIGGERED: {len(prompt_ids[len(train_prompt_ids) :])} tokens > {self.max_response_length}"
                    )
                # Defensive length checks before truncation
                response_ids_length = len(prompt_ids[len(train_prompt_ids) :])
                if len(response_logprobs) != len(response_mask):
                    logger.error(
                        f"PRE-TRUNCATION Length mismatch: response_logprobs={len(response_logprobs)} vs response_mask={len(response_mask)}"
                    )
                if len(response_logprobs) != response_ids_length:
                    logger.error(
                        f"PRE-TRUNCATION Length mismatch: response_logprobs={len(response_logprobs)} vs response_ids={response_ids_length}"
                    )
                if len(response_mask) != response_ids_length:
                    logger.error(
                        f"PRE-TRUNCATION Length mismatch: response_mask={len(response_mask)} vs response_ids={response_ids_length}"
                    )

                assert (
                    len(response_logprobs) == len(response_mask) == response_ids_length
                ), (
                    f"PRE-TRUNCATION: response_logprobs length, {len(response_logprobs)} != response_mask length , {len(response_mask)} != response_ids length {response_ids_length}"
                )

                # Emit intermediate output before truncation
                await self._emit_intermediate_output(
                    outputs,
                    train_prompt_ids,
                    prompt_ids,
                    response_mask,
                    response_logprobs,
                    conversation_messages,
                    metrics,
                    user_turns,
                    assistant_turns,
                )

                # Truncate and retokenize
                (
                    truncated_messages,
                    prompt_ids,
                    train_prompt_ids,
                ) = await self._truncate_and_retokenize(conversation_messages)

                # Update conversation messages to reflect truncation
                conversation_messages = truncated_messages

                logger.warning(
                    "Truncation applied - response mask and log probs will be regenerated from this point"
                )
                response_mask = []
                response_logprobs = []

            # Log conversation state before generation
            logger.info(f"🔄 GENERATION: Starting turn {assistant_turns + 1}")
            logger.info(
                f"🔄 GENERATION: Conversation has {len(conversation_messages)} messages"
            )
            last_message_role = (
                conversation_messages[-1].get("role")
                if conversation_messages
                else "none"
            )
            logger.info(f"🔄 GENERATION: Last message role: {last_message_role}")

            with simple_timer("generate_sequences", metrics):
                # Generate next response
                output, elapsed = await self._generate_next(
                    conversation_messages,
                    prompt_ids,
                    sampling_params,
                    0,
                    request_id,
                    image_data,  # is_subleader hardcoded to 0
                )

                # Update sequence_gen_time
                sequence_gen_time += elapsed

            # Log generation results
            logger.info(
                f"🔄 GENERATION: Generated {len(output.token_ids) if output.token_ids else 0} tokens"
            )

            response_ids = output.token_ids

            # Check for empty response and log it for debugging
            if not response_ids:
                logger.warning("Received empty response from model")
                logger.warning(f"Model output: {output}")
                logger.warning(
                    "This will cause tokenizer.decode to return empty string and no code blocks to be found"
                )
                # Continue with empty response - the no-code-blocks check will handle termination
                # Note: When response_ids is empty, we don't add anything to prompt_ids, response_mask, or response_logprobs
                # But we need to ensure response_logprobs consistency for batch processing

            # Only update arrays if we have actual response tokens
            if response_ids:
                prompt_ids += response_ids
                response_mask += [1] * len(response_ids)
                if self.use_oracle_generation:
                    response_logprobs += [0.5] * len(response_ids)
                else:
                    # Ensure we have log_probs for PPO training
                    if output.log_probs is None:
                        logger.error(
                            f"Missing log_probs from server_manager.generate - this will break PPO training"
                        )
                        logger.error(
                            f"Server output: token_ids={len(output.token_ids) if output.token_ids else 0}, log_probs={output.log_probs}"
                        )
                        raise AssertionError(
                            "output.log_probs is None - PPO training requires logprobs"
                        )
                    response_logprobs += output.log_probs

                # Log the updated conversation state after adding response tokens
                self._log_tokenized_messages(
                    conversation_messages,
                    prompt_ids,
                    "POST_GENERATION_STATE",
                    instance_id,
                    run_id,
                )
            else:
                # Handle empty response case: ensure consistent behavior
                # If this is the first generation and we get empty response, we need to handle it properly
                # The oracle generation returns None for log_probs when no tokens, so we should be consistent
                logger.warning(
                    "Empty response detected - this may cause batch consistency issues if mixed with non-empty responses"
                )
            assistant_turns += 1

            # reach max total turns - only stop early if tool_calls == [] is detected in execution
            total_turns = assistant_turns
            logger.info(
                f"🔧 TURN_CHECK: assistant_turns={assistant_turns}, max_assistant_turns={self.max_assistant_turns}"
            )
            if total_turns >= self.max_assistant_turns:
                logger.info(
                    f"Reached maximum turns limit ({self.max_assistant_turns}): assistant_turns={assistant_turns}, user_turns={user_turns}"
                )
                break

            # Extract code blocks from response
            response_text = self.tokenizer.decode(
                response_ids, skip_special_tokens=True
            )

            # Fix common typos in model output before processing
            original_response_text = response_text
            response_text = self._fix_common_typos(response_text)

            if response_text != original_response_text:
                logger.info(f"🔧 TYPO_FIX: Applied typo corrections to model output")

            # Add detailed logging for debugging
            logger.info(f"Response text length: {len(response_text)}")
            if len(response_text) > 500:
                logger.info(
                    f"Response preview (first 500 chars): {response_text[:500]}..."
                )
            else:
                logger.info(f"Full response: {response_text}")

            # Update conversation messages with assistant response
            conversation_messages.append(
                {"content": response_text, "role": "assistant"}
            )
            logger.info(
                f"🤖 MODEL_GENERATED [{instance_id}]: Assistant response ({len(response_text)} chars): {response_text}"
            )

            code_blocks = self.extract_code_from_response(response_text)
            logger.info(f"Extracted {len(code_blocks)} code block(s) from response")

            # Debug: Log the extracted code blocks to identify syntax issues
            for i, block in enumerate(code_blocks):
                logger.info(f"🔧 CODE_BLOCK_{i + 1}: Length {len(block)} chars")
                if len(block) > 500:
                    logger.info(f"🔧 CODE_BLOCK_{i + 1}: Preview: {block[:500]}...")
                else:
                    logger.info(f"🔧 CODE_BLOCK_{i + 1}: Full content: {block}")

                # Check for malformed content
                if "<thinking>" in block or "</thinking>" in block:
                    logger.error(
                        f"🚨 CODE_BLOCK_{i + 1}: Contains thinking tags! This will cause syntax errors!"
                    )
                if "<code>" in block or "</code>" in block:
                    logger.error(
                        f"🚨 CODE_BLOCK_{i + 1}: Contains code tags! This will cause syntax errors!"
                    )
                if block.count('"') % 2 != 0:
                    logger.error(
                        f"🚨 CODE_BLOCK_{i + 1}: Unbalanced quotes detected! This will cause syntax errors!"
                    )

            if not code_blocks:
                logger.warning("No code found in model response")
                logger.warning(f"Response text was: {repr(response_text[:1000])}")
                logger.warning(f"Assistant turns so far: {assistant_turns}")
                logger.warning(f"User turns so far: {user_turns}")
                logger.warning(
                    f"Total conversation messages: {len(conversation_messages)}"
                )
                # Still add a message to continue the conversation (like leader_agent)
                no_code_message = {"role": "user", "content": ""}
                # conversation_messages.append(no_code_message)
                logger.info(
                    f"📝 CONTEXT_ADDED [{instance_id}]: No code message ({len(no_code_message['content'])} chars): {no_code_message['content']}"
                )
                user_turns += 1
                continue

            # Execute code blocks (sequentially, as notebooks are stateful)
            tool_responses = []
            execution_errors = []  # Track actual exceptions
            with simple_timer("code_execution", metrics):
                for code_block in code_blocks:
                    try:
                        # Execute code block
                        exec_data = await self._execute_single_code_block(
                            client,
                            instance_id,
                            run_id,
                            notebook_id,
                            code_block,
                            use_oracle=self.use_oracle_generation,
                            is_subleader=0,  # is_subleader hardcoded to 0
                        )

                        # Process execution result
                        tool_response, error_or_signal = self._process_execution_result(
                            exec_data
                        )

                        # Add tool response if there is one
                        if tool_response:
                            tool_responses.append(tool_response)

                        # Handle errors or completion signals
                        if error_or_signal:
                            execution_errors.append(error_or_signal)
                            break

                    except Exception as e:
                        logger.error(f"Error executing code block: {e}")
                        execution_errors.append(e)
                        tool_responses.append(
                            ToolResponse(text=f"Error executing code: {str(e)}")
                        )

            # Break on critical execution errors or completion signal
            if execution_errors:
                # Check if this is a completion signal (tool_calls == [])
                if "COMPLETION_SIGNAL" in execution_errors:
                    logger.info(f"Breaking due to completion signal (tool_calls == [])")
                    break
                else:
                    # Be more lenient like leader_agent - only break on truly critical errors
                    logger.warning(
                        f"Got {len(execution_errors)} execution errors, but continuing like leader_agent..."
                    )
                    critical_errors = [
                        e
                        for e in execution_errors
                        if isinstance(e, Exception) and "Kernel terminated" in str(e)
                    ]
                    if critical_errors:
                        logger.error(
                            f"Breaking due to critical kernel errors: {critical_errors}"
                        )
                        break
                    # Otherwise continue - execution errors are often recoverable

            # Format tool responses as messages
            tool_messages = self._tool_responses_to_messages(tool_responses)

            # Update conversation messages with tool responses
            conversation_messages.extend(tool_messages)
            for i, tool_msg in enumerate(tool_messages):
                content = tool_msg.get("content", "")
                logger.info(
                    f"📝 CONTEXT_ADDED [{instance_id}]: Tool response {i + 1} ({len(content)} chars): {content}"
                )

            # Skip tokenization if no tool messages were generated
            if not tool_messages:
                # Add explicit feedback like leader_agent does when no meaningful output
                feedback_message = {"role": "user", "content": ""}
                conversation_messages.append(feedback_message)
                logger.info(
                    f"📝 CONTEXT_ADDED [{instance_id}]: Feedback message ({len(feedback_message['content'])} chars): {feedback_message['content']}"
                )
                user_turns += 1
                continue

            tool_response_ids = await self._tokenize_chat(
                tool_messages, add_generation_prompt=True
            )
            # Note: system_prompt slicing removed as system_prompt initialization was removed

            # Log tool response tokenization
            self._log_tokenized_messages(
                tool_messages,
                tool_response_ids,
                "TOOL_RESPONSE_TOKENIZATION",
                instance_id,
                run_id,
            )

            prompt_ids += tool_response_ids
            response_mask += [0] * len(tool_response_ids)
            # Always extend response_logprobs to match response_mask length
            response_logprobs += [0.0] * len(tool_response_ids)
            user_turns += 1

        # self.log_to_modal_volume(f"🔮 SUBLEADER_{is_subleader}: finished main generation/execution loop", get_subleader_log_file_path(run_id, notebook_id, is_subleader))
        # self.log_to_modal_volume(f"🔮 SUBLEADER_{is_subleader}: final conversation messages\n", get_subleader_log_file_path(run_id, notebook_id, is_subleader))
        #
        # self.log_to_modal_volume("=" * 50, get_subleader_log_file_path(run_id, notebook_id, is_subleader))
        # self.log_to_modal_volume(json.dumps(conversation_messages[-3], indent=2), get_subleader_log_file_path(run_id, notebook_id, is_subleader))
        # self.log_to_modal_volume("=" * 50, get_subleader_log_file_path(run_id, notebook_id, is_subleader))
        # self.log_to_modal_volume(json.dumps(conversation_messages[-2], indent=2), get_subleader_log_file_path(run_id, notebook_id, is_subleader))
        # self.log_to_modal_volume("=" * 50, get_subleader_log_file_path(run_id, notebook_id, is_subleader))
        # self.log_to_modal_volume(json.dumps(conversation_messages[-1], indent=2), get_subleader_log_file_path(run_id, notebook_id, is_subleader))

        # Create final output
        # Defensive length checks with detailed error reporting
        response_ids_length = len(prompt_ids[len(train_prompt_ids) :])
        if len(response_logprobs) != len(response_mask):
            logger.error(
                f"Length mismatch: response_logprobs={len(response_logprobs)} vs response_mask={len(response_mask)}"
            )
            logger.error(
                f"response_logprobs: {response_logprobs[:10]}..."
                if len(response_logprobs) > 10
                else f"response_logprobs: {response_logprobs}"
            )
            logger.error(
                f"response_mask: {response_mask[:10]}..."
                if len(response_mask) > 10
                else f"response_mask: {response_mask}"
            )
        if len(response_logprobs) != response_ids_length:
            logger.error(
                f"Length mismatch: response_logprobs={len(response_logprobs)} vs response_ids={response_ids_length}"
            )
            logger.error(
                f"train_prompt_ids length: {len(train_prompt_ids)}, total prompt_ids length: {len(prompt_ids)}"
            )
        if len(response_mask) != response_ids_length:
            logger.error(
                f"Length mismatch: response_mask={len(response_mask)} vs response_ids={response_ids_length}"
            )
            logger.error(
                f"train_prompt_ids length: {len(train_prompt_ids)}, total prompt_ids length: {len(prompt_ids)}"
            )

        assert len(response_logprobs) == len(response_mask) == response_ids_length, (
            f"response_logprobs length, {len(response_logprobs)} != response_mask length , {len(response_mask)} != response_ids length {response_ids_length}"
        )

        final_output = self._build_output(
            train_prompt_ids,
            prompt_ids,
            response_mask,
            response_logprobs,
            conversation_messages,
            metrics,
            user_turns,
            assistant_turns,
        )
        outputs.append(final_output)

        # Log final output structure for debugging batch consistency issues
        logger.debug(
            f"Final output structure: response_logprobs={'None' if final_output.response_logprobs is None else f'list[{len(final_output.response_logprobs)}]'}, "
            f"response_ids=list[{len(final_output.response_ids)}], response_mask=list[{len(final_output.response_mask)}]"
        )

        final_conversation_message = (
            conversation_messages[-1]
            if conversation_messages
            else {"content": "", "role": "assistant"}
        )

        # Log notebook session completion
        logger.info(f"📝 NOTEBOOK SESSION COMPLETED for {instance_id}")
        logger.info(f"   - Run ID: {run_id}")
        logger.info(f"   - Assistant turns: {assistant_turns}")
        logger.info(f"   - User turns: {user_turns}")
        logger.info(f"   - Total conversation messages: {len(conversation_messages)}")
        logger.info(f"   - Outputs generated: {len(outputs)}")
        logger.info(f"   - Sequence generation time: {sequence_gen_time:.3f}s")

        # Log complete trajectory summary
        logger.info(f"🔍 TRAJECTORY_SUMMARY [{instance_id}]: Complete conversation:")
        for i, msg in enumerate(conversation_messages):
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            logger.info(
                f"   Message {i + 1} [{role}] ({len(content)} chars): {content}"
            )

        return outputs, sequence_gen_time, final_conversation_message

    async def _run_agent_loop_safe(
        self, sampling_params: dict[str, Any], **kwargs
    ) -> list[AgentLoopOutput]:
        """Internal method that runs the actual agent loop logic"""
        instance_id = kwargs.get("instance_id", "default_instance")

        # Track execution time for this trajectory
        agent_loop_start = time.time()

        # Initialize early failure tracking
        early_failure_count = 0
        outputs: list[
            AgentLoopOutput
        ] = []  # Track outputs for graceful failure handling

        # Generate and store run_id for tokenization logging
        request_id = str(uuid4().hex)[:12]
        run_id = f"run_{request_id}"
        self._current_run_id = run_id  # Store for tokenization logging

        try:
            # DEBUG: Print runtime environment check
            logger.info(
                f"🔧 DEBUG RUNTIME: USE_ORACLE_GENERATION={os.getenv('USE_ORACLE_GENERATION', 'not_set')}"
            )
            logger.info(
                f"🔧 DEBUG RUNTIME: USE_RANDOM_REWARDS={os.getenv('USE_RANDOM_REWARDS', 'not_set')}"
            )

            # Ensure oracle messages are loaded for this instance if using oracle generation
            if self.use_oracle_generation:
                logger.info(
                    f"🔮 DEBUG: Oracle generation enabled, loading for instance: {instance_id}"
                )
                logger.info(
                    f"🔮 DEBUG: Oracle file: {getattr(self, 'oracle_messages_file', 'NOT_SET')}"
                )
                logger.info(
                    f"🔮 DEBUG: Oracle dir: {getattr(self, 'oracle_messages_dir', 'NOT_SET')}"
                )
                self._ensure_oracle_loaded_for_instance(instance_id)
                logger.info(
                    f"🔮 DEBUG: Oracle messages loaded: {len(self.oracle_messages) if self.oracle_messages else 0}"
                )
            else:
                logger.info(f"🔮 DEBUG: Oracle generation disabled")

            # request_id and run_id already generated above
            # instance_id already defined above

            # No need to build first cell - Excel tasks are self-contained
            # The orchestrator environment builds and executes the first cell during init_sandbox
            logger.info(f"📝 Excel task for instance: {instance_id}")

            # Start with empty conversation - first cell data will come from init_sandbox response
            messages = []

            image_data = copy.deepcopy(
                kwargs.get("multi_modal_data", {}).get("image", None)
            )
            metrics = {}

            # TOREVIEW (Shankha): conversation_messages initialization moved to _run_notebook_session
            # # Track conversation messages for truncation
            # # This mirrors the pattern from leader_agent.py
            # conversation_messages = copy.deepcopy(messages)  # Keep track of full conversation
            notebook_id = kwargs.get("notebook_id", "leader")
            dataset_name = kwargs.get("dataset_name", "excel-tasks")
            split = kwargs.get("split", "train")

            # TOREVIEW (Shankha): Check if httpx is available
            if httpx is None:
                raise ImportError(
                    "httpx is required for Modal notebook agent. Install it with: pip install httpx"
                )

            # Initialize variables for first cell data
            first_cell_content = None
            first_cell_results = None

            # TOREVIEW (Shankha): Initialize HTTP client and sandbox
            async with httpx.AsyncClient(
                timeout=self.modal_timeout, follow_redirects=True
            ) as client:
                (
                    sandbox_id,
                    first_cell_content,
                    first_cell_results,
                ) = await self._initialize_sandbox(
                    client, instance_id, run_id, notebook_id, dataset_name
                )

                # Log extracted first cell data
                if first_cell_content:
                    logger.info(f"🔧 SANDBOX: Received first cell content from init")
                if first_cell_results:
                    logger.info(f"🔧 SANDBOX: Received first cell results from init")
            # # Create and start subleader handler
            # subleader_handler = SubleaderHandler(
            #     agent_loop_instance=self,
            #     instance_id=instance_id,
            #     run_id=run_id,
            #     sampling_params=sampling_params,
            #     modal_timeout=self.modal_timeout,
            #     use_dummy_mode=False  # Enable actual subleader processing
            # )
            #
            # # Start handler as async task
            # stop_event = threading.Event()
            # subleader_task = asyncio.create_task(
            #     subleader_handler.handle_requests_async(stop_event)
            # )

            # Run the notebook session
            async with httpx.AsyncClient(
                timeout=self.modal_timeout, follow_redirects=True
            ) as client:
                (
                    outputs,
                    sequence_gen_time,
                    final_conversation_message,
                ) = await self._run_notebook_session(
                    client=client,
                    instance_id=instance_id,
                    run_id=run_id,
                    notebook_id=notebook_id,
                    conversation_messages=messages,  # Pass original messages
                    sampling_params=sampling_params,
                    is_subleader=0,  # Hardcoded to 0 (no subleader functionality)
                    request_id=request_id,
                    image_data=image_data,
                    first_cell_content=first_cell_content,
                    first_cell_results=first_cell_results,
                )

            # TOREVIEW (Shankha): Extract solution and terminate sandbox
            # Step 1: Get the solution patch for reward computation
            # Step 2: Terminate the sandbox to free resources
            # These are separate endpoints for clean separation of concerns
            async with httpx.AsyncClient(
                timeout=self.modal_timeout, follow_redirects=True
            ) as client:
                (
                    solution_patch,
                    solution_metadata,
                ) = await self._extract_solution_and_cleanup(
                    client, instance_id, run_id, notebook_id
                )

            # PROFILE: Track reward setup timing
            reward_setup_start = time.time()

            reward_setup_time = time.time() - reward_setup_start

            # Create complete metrics that all outputs should have
            complete_metrics = {
                "solution_patch": solution_patch,
                "solution_metadata": solution_metadata,
                "instance_id": instance_id,
                "run_id": run_id,
                "profile_sequence_generation_time": sequence_gen_time,
                "profile_reward_setup_time": reward_setup_time,
            }

            # Update all existing outputs with complete metrics
            for existing_output in outputs:
                # Store solution patch and metadata in extra_fields since AgentLoopMetrics has limited fields
                if (
                    not hasattr(existing_output, "extra_fields")
                    or existing_output.extra_fields is None
                ):
                    existing_output.extra_fields = {}
                existing_output.extra_fields.update(complete_metrics)

            logger.info(
                f"⏱️ PROFILE: Reward setup took {reward_setup_time:.3f}s (actual calculation done by RewardManagerWorker)"
            )

            # Calculate total execution time
            agent_loop_total_time = time.time() - agent_loop_start

            # Log trajectory completion with comprehensive stats
            logger.info(f"🎯 TRAJECTORY COMPLETED SUCCESSFULLY for {instance_id}")
            logger.info(f"   ⏱️  Total execution time: {agent_loop_total_time:.2f}s")
            logger.info(f"   📊 Final stats:")
            logger.info(f"      - Outputs generated: {len(outputs)}")
            logger.info(f"      - Sequence generation time: {sequence_gen_time:.3f}s")
            logger.info(f"      - Reward setup time: {reward_setup_time:.3f}s")
            logger.info(f"      - Solution patch length: {len(solution_patch)} chars")
            logger.info(f"      - Has solution changes: {bool(solution_patch.strip())}")
            logger.info(f"   🔮 Oracle mode: {self.use_oracle_generation}")
            logger.info(f"   🎲 Random rewards: {self.use_random_rewards}")

            # All outputs are created in the notebook session, just return them
            return outputs

        except Exception as e:
            # Handle any errors in the agent loop gracefully
            early_failure_count += 1

            # Calculate partial execution time for failed trajectories
            agent_loop_total_time = time.time() - agent_loop_start

            logger.error(
                f"🚨 TRAJECTORY FAILED for {instance_id} (failure #{early_failure_count})"
            )
            logger.error(f"   ⏱️  Partial execution time: {agent_loop_total_time:.2f}s")
            logger.error(f"   ❌ Error type: {type(e).__name__}")
            logger.error(f"   ❌ Error message: {str(e)}")
            logger.error(f"   📊 Partial outputs collected: {len(outputs)}")

            # Log to wandb if available
            try:
                import wandb

                if wandb.run is not None:
                    wandb.log(
                        {
                            "agent_loop_early_failures": early_failure_count,
                            f"agent_loop_failure_type_{type(e).__name__}": 1,
                        }
                    )
            except (ImportError, AttributeError):
                pass  # wandb not available or not initialized

            # If we have some outputs collected, return them
            logger.warning(
                f"⚠️ Returning {len(outputs)} collected outputs due to agent loop failure"
            )
            return outputs

    # TOREVIEW (Shankha): Helper method to apply truncation following leader_agent.py pattern
    async def _apply_truncation(
        self, messages: list[dict[str, str]]
    ) -> list[dict[str, str]]:
        """Apply truncation to messages if enabled and needed, with retry logic and graceful fallback"""
        if not self.enable_truncation or not self.truncation_strategy:
            return messages

        # Check if truncation is needed by tokenizing
        input_ids = await self._tokenize_chat(messages, add_generation_prompt=False)
        current_tokens = len(input_ids)

        if current_tokens <= self.truncation_max_tokens:
            logger.debug(
                f"No truncation needed: {current_tokens} tokens <= {self.truncation_max_tokens}"
            )
            return messages

        logger.info(
            f"Applying truncation: {current_tokens} tokens > {self.truncation_max_tokens}, strategy: {self.truncation_strategy}"
        )

        # Retry logic for truncation (3 attempts)
        max_retries = 3
        for attempt in range(max_retries):
            try:
                # TOREVIEW (Shankha): Using the same truncation logic as leader_agent.py
                # IMPORTANT: Tokenization mismatch analysis:
                # 1. "first_user_priority" strategy uses tokenize_conversation which doesn't match VERL's tokenization
                # 2. "ast_llm_compaction" strategy doesn't use tokenization at all - it uses LLM summarization
                # 3. This mismatch is acceptable because:
                #    - Token counts are only used for approximate length checks
                #    - The actual training tokenization uses VERL's approach (with processor if available)
                #    - AST truncation produces semantically equivalent but shorter messages
                truncated_messages = truncate_conversation(
                    messages,
                    self.tokenizer,
                    strategy=self.truncation_strategy,
                    max_tokens=self.truncation_max_tokens,
                    is_subleader=False,  # Subleader logic not needed
                )

                # Verify truncation worked
                truncated_ids = await self._tokenize_chat(
                    truncated_messages, add_generation_prompt=False
                )
                logger.info(
                    f"✅ Truncation successful (attempt {attempt + 1}/{max_retries}): {current_tokens} → {len(truncated_ids)} tokens"
                )

                return truncated_messages

            except Exception as e:
                logger.error(
                    f"❌ Truncation attempt {attempt + 1}/{max_retries} failed: {e}"
                )

                if attempt == max_retries - 1:
                    # Final attempt failed - log failure and continue with original messages
                    logger.error(
                        f"🚨 All {max_retries} truncation attempts failed. Continuing with original messages."
                    )
                    logger.error(
                        f"   This may cause context length issues but training will continue."
                    )

                    # Track truncation failure for metrics
                    if hasattr(self, "_truncation_failures"):
                        self._truncation_failures += 1
                    else:
                        self._truncation_failures = 1

                    # Log to wandb if available
                    try:
                        import wandb

                        if wandb.run is not None:
                            wandb.log(
                                {"truncation_failures": self._truncation_failures}
                            )
                    except (ImportError, AttributeError):
                        pass  # wandb not available or not initialized

                    return messages
                else:
                    # Wait a bit before retrying
                    import asyncio

                    await asyncio.sleep(1.0)
                    logger.info(f"⏳ Retrying truncation in 1 second...")

        # Should never reach here, but fallback just in case
        return messages

    async def _tokenize_chat(
        self, messages: List[Dict[str, Any]], add_generation_prompt: bool = True
    ) -> List[int]:
        """Tokenize chat messages using apply_chat_template.

        Args:
            messages: List of chat messages
            add_generation_prompt: Whether to add generation prompt

        Returns:
            List of token IDs
        """
        # Use the existing comprehensive tokenization logic
        if self.processor is not None:
            # Handle processor case
            raw_prompt = await self.loop.run_in_executor(
                None,
                lambda: self.processor.apply_chat_template(
                    messages,
                    add_generation_prompt=add_generation_prompt,
                    tokenize=False,
                    **self.apply_chat_template_kwargs,
                ),
            )
            # For generation, we need the tokenized version
            tokens = await self.loop.run_in_executor(
                None, lambda: self.tokenizer.encode(raw_prompt)
            )
            return tokens
        else:
            # Handle tokenizer-only case
            return await self.loop.run_in_executor(
                None,
                lambda: self.tokenizer.apply_chat_template(
                    messages,
                    # tools=self.tool_schemas,  # TOREVIEW (Shankha): No tool schemas needed
                    add_generation_prompt=add_generation_prompt,
                    tokenize=True,
                    **self.apply_chat_template_kwargs,
                ),
            )

    def _log_tokenized_messages(
        self,
        messages: List[Dict[str, Any]],
        prompt_ids: List[int],
        context: str,
        instance_id: str = "",
        run_id: str = "",
    ):
        """Log tokenized messages to Modal volume for analysis.

        Args:
            messages: Original chat messages
            prompt_ids: Tokenized prompt IDs
            context: Context string (e.g., "GENERATION", "INITIAL_TOKENIZATION")
            instance_id: Instance ID for tracking
            run_id: Run ID for file organization
        """
        # Skip logging if disabled
        if not getattr(self, "log_tokenized_messages", True):
            return

        try:
            import time
            import json
            from pathlib import Path

            # Get the run_id from the instance if not provided
            if not run_id:
                run_id = getattr(self, "_current_run_id", "unknown_run")

            # Create log directory structure: /mnt/tokenization_logs/{run_id}/
            logs_base_path = Path(
                getattr(self, "tokenization_logs_path", "/mnt/tokenization_logs")
            )
            run_log_dir = logs_base_path / run_id
            run_log_dir.mkdir(parents=True, exist_ok=True)

            # Decode the tokens to show exactly what was sent to the model
            decoded_tokens = self.tokenizer.decode(
                prompt_ids, skip_special_tokens=False
            )

            # Create structured log entry
            log_entry = {
                "timestamp": time.time(),
                "timestamp_iso": time.strftime("%Y-%m-%dT%H:%M:%S.%fZ", time.gmtime()),
                "context": context,
                "instance_id": instance_id,
                "run_id": run_id,
                "token_count": len(prompt_ids),
                "message_count": len(messages),
                "messages": [
                    {
                        "role": msg.get("role", "unknown"),
                        "content": msg.get("content", ""),
                        "content_length": len(msg.get("content", "")),
                    }
                    for msg in messages
                ],
                "tokenization": {
                    "token_ids": prompt_ids,
                    "decoded_tokens": decoded_tokens,
                    "decoded_length": len(decoded_tokens),
                },
            }

            # Write to a single comprehensive log file for the entire run
            # This file will contain ALL tokenization events in chronological order
            comprehensive_log_path = (
                run_log_dir / f"{run_id}_complete_tokenization_log.json"
            )

            # Read existing entries if file exists
            existing_entries = []
            if comprehensive_log_path.exists():
                try:
                    with open(comprehensive_log_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        if isinstance(data, dict) and "events" in data:
                            existing_entries = data["events"]
                        elif isinstance(data, list):
                            existing_entries = data
                except (json.JSONDecodeError, IOError):
                    existing_entries = []

            # Append new entry
            existing_entries.append(log_entry)

            # Write back with compact formatting for arrays
            comprehensive_data = {
                "run_id": run_id,
                "instance_id": instance_id,
                "total_events": len(existing_entries),
                "events": existing_entries,
            }

            with open(comprehensive_log_path, "w", encoding="utf-8") as f:
                # Custom JSON encoding to keep arrays on one line
                json_str = json.dumps(comprehensive_data, ensure_ascii=False, indent=2)
                # Replace multi-line arrays with single-line arrays for token_ids
                import re

                # Pattern to match token_ids arrays that span multiple lines
                pattern = r'("token_ids":\s*\[\s*\n)((?:\s*[0-9]+,?\s*\n?)+)(\s*\])'

                def compact_array(match):
                    # Extract the numbers and put them on one line
                    numbers = re.findall(r"\d+", match.group(2))
                    return f'"token_ids": [{", ".join(numbers)}]'

                json_str = re.sub(pattern, compact_array, json_str)
                f.write(json_str)

            # Also write individual file for backwards compatibility (optional)
            timestamp_str = time.strftime("%Y%m%d_%H%M%S_%f", time.gmtime())[:-3]
            log_filename = f"{context.lower()}_{instance_id}_{timestamp_str}.json"
            log_file_path = run_log_dir / log_filename

            with open(log_file_path, "w", encoding="utf-8") as f:
                # Use separators to keep arrays compact
                json.dump(
                    log_entry, f, indent=2, ensure_ascii=False, separators=(",", ": ")
                )

            # Log success to regular logger (brief message)
            logger.info(
                f"🔤 TOKENIZATION_LOG [{context}] [{instance_id}]: {len(prompt_ids)} tokens logged to {comprehensive_log_path.name}"
            )

        except Exception as e:
            logger.error(f"🚨 Error writing tokenized messages to volume: {e}")
            # Fallback to regular logging if volume write fails
            try:
                decoded_tokens = self.tokenizer.decode(
                    prompt_ids, skip_special_tokens=False
                )
                logger.info(
                    f"🔤 TOKENIZATION_LOG [{context}] [{instance_id}]: {len(prompt_ids)} tokens, {len(messages)} messages"
                )
                logger.info(
                    f"   Decoded tokens (first 200 chars): {decoded_tokens[:200]}..."
                )
            except Exception as fallback_e:
                logger.error(f"🚨 Fallback logging also failed: {fallback_e}")

    async def _apply_initial_truncation(
        self, messages: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Apply initial truncation if needed.

        Args:
            messages: Input messages

        Returns:
            Potentially truncated messages
        """
        if not self.enable_truncation:
            logger.info(
                f"⚠️ Truncation disabled: enable_truncation={self.enable_truncation}"
            )
            return messages

        initial_tokens = await self._tokenize_chat(
            messages, add_generation_prompt=False
        )
        logger.info(
            f"🔧 DEBUG: Initial tokens: {len(initial_tokens)}, truncation_max_tokens: {self.truncation_max_tokens}"
        )

        if len(initial_tokens) > self.truncation_max_tokens:
            logger.info(
                f"Initial prompt too long ({len(initial_tokens)} tokens > {self.truncation_max_tokens}), applying truncation"
            )
            messages_before = len(messages)
            truncated_messages = await self._apply_truncation(messages)
            messages_after = len(truncated_messages)
            tokens_after = await self._tokenize_chat(
                truncated_messages, add_generation_prompt=False
            )
            logger.info(
                f"✅ Initial truncation: {messages_before} messages → {messages_after} messages, {len(initial_tokens)} tokens → {len(tokens_after)} tokens"
            )
            return truncated_messages
        else:
            logger.info(
                f"✅ Initial prompt OK: {len(initial_tokens)} tokens ≤ {self.truncation_max_tokens}"
            )
            return messages

    async def _emit_intermediate_output(
        self,
        outputs: List[AgentLoopOutput],
        train_prompt_ids: List[int],
        prompt_ids: List[int],
        response_mask: List[int],
        response_logprobs: List[float],
        conversation_messages: List[Dict[str, Any]],
        metrics: Dict[str, Any],
        user_turns: int,
        assistant_turns: int,
    ) -> None:
        """Emit an intermediate output before truncation.

        Args:
            outputs: List to append the output to
            train_prompt_ids: Training prompt IDs
            prompt_ids: Full prompt IDs
            response_mask: Response mask
            response_logprobs: Response log probabilities
            conversation_messages: Current conversation messages
            metrics: Current metrics
            user_turns: Number of user turns
            assistant_turns: Number of assistant turns
        """
        output = self._build_output(
            train_prompt_ids,
            prompt_ids,
            response_mask,
            response_logprobs,
            conversation_messages,
            metrics,
            user_turns,
            assistant_turns,
        )
        outputs.append(output)

    async def _truncate_and_retokenize(
        self, conversation_messages: List[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], List[int], List[int]]:
        """Truncate conversation and retokenize.

        Args:
            conversation_messages: Current conversation messages

        Returns:
            Tuple of (truncated_messages, new_prompt_ids, new_train_prompt_ids)
        """
        truncated_messages = await self._apply_truncation(conversation_messages)

        # Re-tokenize the truncated conversation
        prompt_ids = await self._tokenize_chat(
            truncated_messages, add_generation_prompt=True
        )
        train_prompt_ids = prompt_ids.copy()

        logger.info(
            f"✅ Updated train_prompt_ids after truncation: {len(train_prompt_ids)} tokens"
        )

        # Log the retokenized messages after truncation
        instance_id = getattr(self, "_loaded_oracle_instance_id", "unknown")
        run_id = getattr(self, "_current_run_id", "unknown_run")
        self._log_tokenized_messages(
            truncated_messages,
            prompt_ids,
            "POST_TRUNCATION_RETOKENIZATION",
            instance_id,
            run_id,
        )

        return truncated_messages, prompt_ids, train_prompt_ids

    async def _generate_next(
        self,
        conversation_messages: List[Dict[str, Any]],
        prompt_ids: List[int],
        sampling_params: Dict[str, Any],
        is_subleader: int = 0,  # Param kept for compatibility but not used
        request_id: str = "",
        image_data: Optional[Any] = None,
    ) -> Tuple[Any, float]:  # Returns (ModelOutput, elapsed_seconds)
        """Generate next response using appropriate backend.

        Args:
            conversation_messages: Current conversation messages
            prompt_ids: Current prompt IDs (for server_manager)
            sampling_params: Sampling parameters
            request_id: Request ID
            image_data: Optional image data

        Returns:
            Tuple of (output, elapsed_seconds)
        """
        gen_start = time.time()

        # Extract instance_id and run_id for logging
        instance_id = getattr(self, "_loaded_oracle_instance_id", "unknown")
        run_id = getattr(self, "_current_run_id", "unknown_run")

        # Log tokenized messages being sent to model for generation
        self._log_tokenized_messages(
            conversation_messages, prompt_ids, "GENERATION", instance_id, run_id
        )

        if self.use_oracle_generation:
            # Use Oracle generation (replay from file)
            logger.info("🔮 DEBUG: Using ORACLE generation (replaying from file)")
            output = await self._generate_with_oracle(
                conversation_messages, 0
            )  # is_subleader hardcoded to 0
        elif self.use_modal_endpoint:
            # Use Modal endpoint for generation
            output = await self._generate_with_modal_endpoint(
                conversation_messages, sampling_params, request_id
            )
        else:
            # Use traditional server_manager
            output = await self.server_manager.generate(
                request_id=request_id,
                prompt_ids=prompt_ids,
                sampling_params=sampling_params,
                image_data=image_data,
            )
            # For server_manager, we need to decode the tokens to get the text output
            if output.token_ids:
                response_text = self.tokenizer.decode(
                    output.token_ids, skip_special_tokens=True
                )
                save_llm_interaction(conversation_messages, response_text)

        elapsed = time.time() - gen_start
        logger.info(f"⏱️ PROFILE: Sequence generation took {elapsed:.3f}s")

        return output, elapsed

    async def _execute_single_code_block(
        self,
        client: httpx.AsyncClient,
        instance_id: str,
        run_id: str,
        notebook_id: str,
        code_block: str,
        use_oracle: bool = False,
        is_subleader: int = 0,  # Param kept for compatibility but not used
    ) -> Dict[str, Any]:
        """Execute a single code block via Modal API or oracle mode.

        Args:
            client: HTTP client
            instance_id: Instance ID
            run_id: Run ID
            notebook_id: Notebook ID
            code_block: Code to execute
            use_oracle: Whether to use oracle mode

        Returns:
            Execution data dict with keys: success, stdout, stderr, error, terminated
        """
        if use_oracle:
            logger.info(
                "🔮 Oracle mode: Executing code block via Modal API for validation"
            )

        # Add timeout and error handling for Modal API calls
        endpoint_url = self._endpoint("execute-cell")
        request_data = {
            "instance_id": instance_id,
            "run_id": run_id,
            "notebook_id": notebook_id,
            "cell_content": code_block.strip(),
        }

        logger.info(f"🔧 MODAL_API: Executing cell for {instance_id}")
        logger.info(f"🔧 MODAL_API: Endpoint: {endpoint_url}")
        logger.info(f"🔧 MODAL_API: Code length: {len(code_block)} chars")

        try:
            exec_response = await client.post(endpoint_url, json=request_data)
            logger.info(f"🔧 MODAL_API: Response status: {exec_response.status_code}")

            if exec_response.status_code != 200:
                logger.error(f"🔧 MODAL_API: HTTP error {exec_response.status_code}")
                logger.error(f"🔧 MODAL_API: Response text: {exec_response.text}")
                return {
                    "success": False,
                    "error": f"Modal API HTTP {exec_response.status_code}: {exec_response.text}",
                    "terminated": True,
                }

            exec_data = exec_response.json()
            logger.info(
                f"🔧 MODAL_API: Execution success: {exec_data.get('success', False)}"
            )

            if not exec_data.get("success", False):
                error_msg = exec_data.get("error", "Unknown execution error")
                logger.warning(f"🔧 MODAL_API: Cell execution failed: {error_msg}")

        except asyncio.TimeoutError:
            logger.error(f"🔧 MODAL_API: TIMEOUT executing cell for {instance_id}")
            logger.error(
                f"🔧 MODAL_API: This could explain why notebooks stop updating!"
            )
            return {
                "success": False,
                "error": "Modal API timeout - sandbox may be unresponsive",
                "terminated": True,
            }
        except Exception as e:
            logger.error(
                f"🔧 MODAL_API: EXCEPTION executing cell for {instance_id}: {e}"
            )
            logger.error(f"🔧 MODAL_API: Exception type: {type(e).__name__}")
            return {
                "success": False,
                "error": f"Modal API exception: {str(e)}",
                "terminated": True,
            }

        if use_oracle:
            # Log the actual execution result vs what oracle would have returned
            oracle_stdout = self._get_next_oracle_user_message()
            logger.info(f"🔮 Oracle mode comparison:")
            logger.info(f"   Actual execution success: {exec_data.get('success')}")
            logger.info(f"   Actual stdout length: {len(exec_data.get('stdout', ''))}")
            logger.info(f"   Oracle stdout length: {len(oracle_stdout)}")
            if not exec_data.get("success"):
                logger.warning(
                    f"   ⚠️ Oracle code failed to execute! Error: {exec_data.get('error', 'Unknown')}"
                )
                logger.warning(f"   Stderr: {exec_data.get('stderr', '')[:500]}")

        return exec_data

    def _truncate_output_text(self, output_text: str) -> str:
        """Truncate output text if it exceeds max length.

        Args:
            output_text: Text to potentially truncate

        Returns:
            Truncated text
        """
        if not output_text or len(output_text) <= self.max_tool_response_length:
            return output_text

        if self.tool_response_truncate_side == "left":
            return output_text[: self.max_tool_response_length] + "...(truncated)"
        elif self.tool_response_truncate_side == "right":
            return "(truncated)..." + output_text[-self.max_tool_response_length :]
        else:  # middle truncation
            length = self.max_tool_response_length // 2
            return output_text[:length] + "...(truncated)..." + output_text[-length:]

    def _tool_responses_to_messages(
        self, tool_responses: List[ToolResponse]
    ) -> List[Dict[str, str]]:
        """Convert tool responses to user messages.

        Args:
            tool_responses: List of tool responses

        Returns:
            List of message dicts with role='user'
        """
        tool_messages = []
        for tool_response in tool_responses:
            # Simplified message format for code outputs
            message = {"role": "user", "content": tool_response.text or ""}
            tool_messages.append(message)
        return tool_messages

    def _process_execution_result(
        self, exec_data: Dict[str, Any]
    ) -> Tuple[Optional[ToolResponse], Optional[Union[Exception, str]]]:
        """Process execution result and determine appropriate response.

        Args:
            exec_data: Execution data from Modal API or oracle

        Returns:
            Tuple of (tool_response, error_or_signal)
            - tool_response: ToolResponse if output should be added to conversation, None otherwise
            - error_or_signal: Exception for errors, "COMPLETION_SIGNAL" for completion, None otherwise
        """
        # Check for critical errors that should stop execution
        if exec_data.get("terminated", False):
            logger.error(f"Kernel terminated during execution")
            # Be more lenient like leader_agent - don't immediately terminate the whole loop
            return (
                ToolResponse(
                    text="Warning: Kernel terminated during execution. Attempting to continue..."
                ),
                Exception(
                    "Kernel terminated"
                ),  # Still mark as error but let the main loop decide
            )

        # Check execution result for termination condition ("-> Ending execution" in output)
        execution_model_output = self._extract_model_output_from_execution(exec_data)
        if execution_model_output:
            # Convert model output to string for checking
            output_str = str(execution_model_output)
            if "-> Ending execution" in output_str:
                logger.info(
                    f"Execution result contains '-> Ending execution', ending loop"
                )
                return (
                    ToolResponse(text=f"Task completed: {execution_model_output}"),
                    "COMPLETION_SIGNAL",
                )

        # Also check in stdout/stderr directly in case it's not in the parsed model output
        stdout = exec_data.get("stdout", "")
        stderr = exec_data.get("stderr", "")
        if "-> Ending execution" in stdout or "-> Ending execution" in stderr:
            logger.info(f"Found '-> Ending execution' in execution output, ending loop")
            return (
                ToolResponse(text="Task completed: Found ending execution signal"),
                "COMPLETION_SIGNAL",
            )

        # Process normal execution result
        if exec_data.get("success"):
            output_text = ""
            if exec_data.get("stdout"):
                output_text += exec_data["stdout"]
            if exec_data.get("stderr"):
                output_text += exec_data["stderr"]

            # Apply truncation if output is too long
            output_text = self._truncate_output_text(output_text)

            # Only create tool response if there's meaningful output
            if output_text and output_text.strip():
                return (ToolResponse(text=output_text.strip()), None)
            else:
                # No output, don't add any message to continue conversation
                return (None, None)
        else:
            # Execution failed
            error_msg = exec_data.get("error", "Unknown execution error")
            return (ToolResponse(text=f"Error: {error_msg}"), None)

    def _extract_model_output_from_execution(self, exec_data: dict) -> dict:
        """Extract model output from execution result stdout that contains 'LLM Response:\\n:{model_output}' format"""
        try:
            stdout = exec_data.get("stdout", "")
            stderr = exec_data.get("stderr", "")
            if not stdout or stderr:
                return None

            # Look for "LLM Response:" prefix and extract everything after it
            llm_prefix = "LLM Response:"
            if llm_prefix in stdout:
                # Extract everything after "LLM Response:"
                after_prefix = stdout.split(llm_prefix, 1)[1].strip()

                # Remove the leading ":" if present
                if after_prefix.startswith(":"):
                    after_prefix = after_prefix[1:].strip()

                # Stop at "Tool result message:" if it exists
                tool_result_prefix = "Tool result message:"
                if tool_result_prefix in after_prefix:
                    after_prefix = after_prefix.split(tool_result_prefix, 1)[0].strip()

                # Try to parse as JSON
                try:
                    import json

                    parsed = json.loads(after_prefix)
                    logger.info(f"Found model output in execution result: {parsed}")
                    return parsed
                except json.JSONDecodeError as e:
                    logger.warning(
                        f"Failed to parse execution result model output as JSON: {e}"
                    )
                    logger.warning(
                        f"Raw content after LLM Response: {repr(after_prefix)}"
                    )
                    return None

            return None

        except Exception as e:
            logger.error(f"Error extracting model output from execution: {e}")
            return None

    async def _extract_solution_and_cleanup(
        self, client: httpx.AsyncClient, instance_id: str, run_id: str, notebook_id: str
    ) -> Tuple[str, Dict[str, Any]]:
        """Extract solution patch and cleanup sandbox.

        Args:
            client: HTTP client
            instance_id: Instance ID
            run_id: Run ID
            notebook_id: Notebook ID

        Returns:
            Tuple of (solution_patch, solution_metadata)
        """
        solution_patch = ""
        solution_metadata = {}

        # Always extract solution from the actual sandbox
        logger.info(
            f"Attempting to extract solution and terminate sandbox: instance_id={instance_id}, run_id={run_id}, notebook_id={notebook_id}"
        )

        if self.use_oracle_generation:
            logger.info(
                f"Oracle mode: Will extract real solution from sandbox and compare with oracle"
            )

        # Call terminate-sandbox endpoint which both terminates and returns the file path
        try:
            endpoint_url = self._endpoint("terminate-sandbox")
            # Updated to match test_orchestrator_feature_parity.py - include both instance_id and run_id
            request_data = {"instance_id": instance_id, "run_id": run_id}

            logger.info(
                f"🔧 TERMINATE_API: Terminating sandbox and getting solution for {instance_id}"
            )
            logger.info(f"🔧 TERMINATE_API: Endpoint: {endpoint_url}")
            logger.info(
                f"🔧 TERMINATE_API: Request data: {json.dumps(request_data, indent=2)}"
            )

            # Call Modal endpoint to terminate sandbox and get the file path
            # For Excel tasks, this endpoint returns the GCP path to the generated Excel file
            terminate_response = await client.post(endpoint_url, json=request_data)
            logger.info(
                f"🔧 TERMINATE_API: Response status: {terminate_response.status_code}"
            )

            if terminate_response.status_code == 200:
                terminate_data = terminate_response.json()
                logger.info(
                    f"🔧 TERMINATE_API: Response data: {json.dumps(terminate_data, indent=2)}"
                )

                # Extract the file path from the response
                # The endpoint should return a field with the file path
                if terminate_data.get("success"):
                    # Try different possible field names for the file path
                    file_path = (
                        terminate_data.get("file_path")
                        or terminate_data.get("filepath")
                        or terminate_data.get("path")
                        or terminate_data.get("output_file")
                        or terminate_data.get("excel_file")
                        or terminate_data.get("solution_path")
                        or ""
                    )

                    solution_patch = file_path
                    solution_metadata = terminate_data.get("metadata", {})

                    logger.info(
                        f"Successfully terminated sandbox and extracted file path for {instance_id}"
                    )

                    # Log file path for Excel output
                    if solution_patch and solution_patch.strip():
                        logger.info(
                            f"🔧 SOLUTION_PATH: Successfully extracted Excel file path: {solution_patch}"
                        )
                        logger.info(
                            f"🔧 SOLUTION_PATH: Path length: {len(solution_patch)} chars"
                        )

                        # Basic validation that it looks like a file path
                        if solution_patch.endswith(".xlsx") or solution_patch.endswith(
                            ".xls"
                        ):
                            logger.info(
                                f"🔧 SOLUTION_PATH: ✅ Valid Excel file path detected"
                            )
                        else:
                            logger.warning(
                                f"🔧 SOLUTION_PATH: ⚠️ Path doesn't end with .xlsx or .xls"
                            )

                    else:
                        logger.warning(
                            f"🔧 SOLUTION_PATH: ❌ PATH IS EMPTY! This may indicate no Excel file was generated."
                        )
                        logger.warning(
                            f"🔧   This may result in 0 reward from Excel evaluation"
                        )
                        logger.warning(f"🔧   Full response data: {terminate_data}")

                    # In oracle mode, also log comparison with oracle solution
                    if self.use_oracle_generation:
                        oracle_solution = self._extract_solution_from_oracle_messages()
                        logger.info(f"🔮 Oracle mode solution comparison:")
                        logger.info(f"   Real solution length: {len(solution_patch)}")
                        logger.info(
                            f"   Oracle solution length: {len(oracle_solution)}"
                        )
                        solution_metadata["oracle_mode"] = True
                        solution_metadata["oracle_solution_length"] = len(
                            oracle_solution
                        )
                else:
                    logger.warning(
                        f"🔧 TERMINATE_API: Failed to terminate/get solution: {terminate_data}"
                    )
            else:
                logger.error(
                    f"🔧 TERMINATE_API: HTTP error {terminate_response.status_code}"
                )
                logger.error(
                    f"🔧 TERMINATE_API: Response text: {terminate_response.text}"
                )

        except asyncio.TimeoutError:
            logger.error(
                f"🔧 TERMINATE_API: TIMEOUT terminating sandbox for {instance_id}"
            )
            logger.error(
                f"🔧 TERMINATE_API: Sandbox may be unresponsive - this explains empty patches!"
            )
            # Continue with empty solution patch - reward computation will handle this
        except Exception as e:
            logger.error(
                f"🔧 TERMINATE_API: EXCEPTION terminating sandbox for {instance_id}: {e}"
            )
            logger.error(f"🔧 TERMINATE_API: Exception type: {type(e).__name__}")
            # Continue with empty solution patch - reward computation will handle this

        return solution_patch, solution_metadata

    async def _initialize_sandbox(
        self,
        client: httpx.AsyncClient,
        instance_id: str,
        run_id: str,
        notebook_id: str,
        dataset_name: str,
    ) -> Tuple[str, Optional[str], Optional[str]]:
        """Initialize Modal sandbox for the Excel agent.

        Args:
            client: HTTP client
            instance_id: Instance ID
            run_id: Run ID
            notebook_id: Notebook ID
            dataset_name: Dataset name

        Returns:
            Tuple of (sandbox_id, first_cell_code, first_cell_output)
        """
        # Initialize sandbox for Excel tasks
        if self.use_oracle_generation:
            logger.info(
                f"🔮 Oracle mode: Initializing real sandbox for code execution validation"
            )
            logger.info(f"🔮 Oracle mode details:")
            logger.info(f"   - instance_id: {instance_id}")
            logger.info(f"   - dataset_name: {dataset_name}")
            logger.info(f"   - notebook_id: {notebook_id}")

        logger.info(
            f"🔧 SANDBOX: Calling init-sandbox with instance_id={instance_id}, dataset={dataset_name}"
        )

        init_params = {
            "dataset": dataset_name,
            "instance_id": instance_id,
            "run_id": run_id,
            "notebook_id": notebook_id,
            "model_endpoint": "verl",  # TODO: Get from config if needed
            "truncation_strategy": self.truncation_strategy or "ast_llm_compaction",
            "max_tokens": self.truncation_max_tokens,
            # Excel tasks are self-contained - no external prompt needed
        }

        # Log init params for debugging
        logger.info(f"📋 Init params: {json.dumps(init_params, indent=2)}")

        # Initialize the sandbox for this agent (both oracle and normal modes)
        logger.info(
            f"Initializing sandbox: instance_id={instance_id}, run_id={run_id}, notebook_id={notebook_id}"
        )

        try:
            endpoint_url = self._endpoint("init-sandbox")
            logger.info(f"🔧 SANDBOX: Calling endpoint: {endpoint_url}")

            init_response = await client.post(
                endpoint_url,  # Modal function: init_sandbox
                json=init_params,
            )

            logger.info(f"🔧 SANDBOX: HTTP status: {init_response.status_code}")
            if init_response.status_code != 200:
                logger.error(
                    f"🔧 SANDBOX: HTTP error {init_response.status_code}: {init_response.text}"
                )
                raise RuntimeError(
                    f"Modal API HTTP {init_response.status_code}: {init_response.text}"
                )

            init_data = init_response.json()
            logger.info(f"🔧 SANDBOX: init-sandbox response: {init_data}")

            # Extract first cell data from init response
            first_cell_content = init_data.get("first_cell_code")
            first_cell_results = init_data.get("first_cell_output")

            if first_cell_content:
                logger.info(
                    f"🔧 SANDBOX: Extracted first cell content from init response (length: {len(first_cell_content)} chars)"
                )
            if first_cell_results:
                logger.info(
                    f"🔧 SANDBOX: Extracted first cell results from init response"
                )

        except Exception as e:
            logger.error(
                f"🔧 SANDBOX: Exception during init-sandbox call: {type(e).__name__}: {e}"
            )
            logger.error(
                f"🔧 SANDBOX: Endpoint URL was: {self._endpoint('init-sandbox')}"
            )
            raise

        # Additional validation for oracle mode
        if self.use_oracle_generation:
            if "error" in init_data:
                logger.error(
                    f"🔮 Oracle mode: Sandbox init error: {init_data['error']}"
                )
            elif init_data.get("status") == "exists":
                logger.info(f"🔮 Oracle mode: Using existing sandbox")
            elif init_data.get("success"):
                logger.info(f"🔮 Oracle mode: Sandbox created successfully")

        # if self.use_subleader_oracle:
        #     self.log_to_modal_volume(f"🔮 SUBLEADER: Init response: {json.dumps(init_data, indent=2)}", Path(f"{run_id}/{notebook_id}/main.log"))

        # Handle both successful creation and existing sandbox cases
        is_success = init_data.get("success") or init_data.get("status") == "exists"
        if not is_success:
            logger.error(f"Failed to initialize Modal sandbox: {init_data}")
            # if self.use_subleader_oracle:
            #     self.log_to_modal_volume(f"❌ SUBLEADER: Sandbox init failed: {init_data}", Path(f"{run_id}/{notebook_id}/main.log"))
            # TODO: Decide how to handle initialization failure
            raise RuntimeError(f"Failed to initialize Modal sandbox: {init_data}")

        # Log appropriate message based on response type
        if init_data.get("status") == "exists":
            logger.info(f"Using existing Modal sandbox: {init_data.get('sandbox_id')}")

        sandbox_id = init_data.get("sandbox_id")
        logger.info(f"Initialized Modal sandbox: {sandbox_id}")
        # if self.use_subleader_oracle:
        #     self.log_to_modal_volume(f"✅ SUBLEADER: Sandbox initialized: {sandbox_id}", Path(f"{run_id}/{notebook_id}/main.log"))

        return sandbox_id, first_cell_content, first_cell_results

    def _build_output(
        self,
        train_prompt_ids: List[int],
        prompt_ids: List[int],
        response_mask: List[int],
        response_logprobs: List[float],
        conversation_messages: List[Dict[str, Any]],
        metrics: Dict[str, Any],
        user_turns: int,
        assistant_turns: int,
    ) -> AgentLoopOutput:
        """Build an AgentLoopOutput with consistent structure.

        Args:
            train_prompt_ids: Training prompt IDs
            prompt_ids: Full prompt IDs
            response_mask: Response mask
            response_logprobs: Response log probabilities
            conversation_messages: Current conversation messages
            metrics: Current metrics
            user_turns: Number of user turns
            assistant_turns: Number of assistant turns

        Returns:
            AgentLoopOutput instance
        """
        # Ensure response_logprobs consistency: use None if empty, otherwise use the list
        # This prevents batch inconsistency where some outputs have empty lists and others have None
        consistent_response_logprobs = response_logprobs if response_logprobs else None

        # Debug logging for batch consistency
        if consistent_response_logprobs is None:
            logger.debug(
                f"_build_output: Setting response_logprobs to None (was empty list)"
            )
        else:
            logger.debug(
                f"_build_output: response_logprobs has {len(consistent_response_logprobs)} items"
            )

        return AgentLoopOutput(
            prompt_ids=train_prompt_ids,
            response_ids=prompt_ids[len(train_prompt_ids) :],
            response_mask=response_mask,
            multi_modal_data={},
            response_logprobs=consistent_response_logprobs,
            num_turns=user_turns + assistant_turns + 1,
            metrics=metrics.copy(),
            extra_fields={
                "conversation_messages": copy.deepcopy(conversation_messages),
            },
        )
