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
import heapq
import json
import logging
import os
import random
import time
from datetime import datetime
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Optional

import hydra
import numpy as np
import ray
import torch
from cachetools import LRUCache
from omegaconf import DictConfig, OmegaConf
from pydantic import BaseModel, ConfigDict
from tensordict import TensorDict
from transformers import AutoProcessor, AutoTokenizer

from verl.protocol import DataProto
from verl.single_controller.ray.base import RayWorkerGroup
from verl.utils import hf_processor, hf_tokenizer
from verl.utils.fs import copy_to_local
from verl.utils.model import compute_position_id_with_mask
from verl.utils.rollout_trace import (
    RolloutTraceConfig,
    rollout_trace_attr,
    rollout_trace_op,
)
from verl.workers.rollout.async_server import TokenOutput, async_server_class

logger = logging.getLogger(__file__)
logger.setLevel(os.getenv("VERL_LOGGING_LEVEL", "WARN"))


class AsyncLLMServerManager:
    """
    A class to manage multiple OpenAI compatible LLM servers. This class provides
    - Load balance: least requests load balancing
    - Sticky session: send multi-turn chat completions to same server for automatic prefix caching
    """

    def __init__(
        self,
        config: DictConfig,
        server_handles: list[ray.actor.ActorHandle],
        max_cache_size: int = 10000,
    ):
        """Initialize the AsyncLLMServerManager.

        Args:
            config (DictConfig): YAML config.
            server_handles (List[ray.actor.ActorHandle]): OpenAI compatible LLM server actor handles.
            max_cache_size (int, optional): max cache size for request_id to server mapping. Defaults to 10000.
        """
        self.config = config
        self.server_handles = server_handles
        random.shuffle(self.server_handles)

        # Least requests load balancing
        self.weighted_serveres = [
            [0, (hash(server), server)] for server in server_handles
        ]
        heapq.heapify(self.weighted_serveres)

        # LRU cache to map request_id to server
        self.request_id_to_server = LRUCache(maxsize=max_cache_size)

    def _choose_server(self, request_id: str) -> ray.actor.ActorHandle:
        # TODO: implement server pressure awareness load balancing
        if request_id in self.request_id_to_server:
            return self.request_id_to_server[request_id]

        server = self.weighted_serveres[0][1][1]
        self.weighted_serveres[0][0] += 1
        heapq.heapreplace(self.weighted_serveres, self.weighted_serveres[0])
        self.request_id_to_server[request_id] = server
        return server

    @rollout_trace_op
    async def generate(
        self,
        request_id,
        *,
        prompt_ids: list[int],
        sampling_params: dict[str, Any],
        image_data: Optional[list[Any]] = None,
    ) -> TokenOutput:
        """Generate tokens from prompt ids.

        Args:
            request_id (str): request id for sticky session.
            prompt_ids (List[int]): List of prompt token ids.
            sampling_params (Dict[str, Any]): Sampling parameters for the chat completion.

        Returns:
            TokenOutput: token output
        """
        server = self._choose_server(request_id)
        output = await server.generate.remote(
            request_id=request_id,
            prompt_ids=prompt_ids,
            sampling_params=sampling_params,
            image_data=image_data,
        )
        return output


class AgentLoopMetrics(BaseModel):
    """Agent loop performance metrics."""

    generate_sequences: float = 0.0
    tool_calls: float = 0.0


class AgentLoopOutput(BaseModel):
    """Agent loop output."""

    prompt_ids: list[int]
    """Prompt token ids."""
    response_ids: list[int]
    """Response token ids including LLM generated token, tool response token."""
    response_mask: list[int]
    """Response mask, 1 for LLM generated token, 0 for tool response token."""
    response_logprobs: Optional[list[float]] = None
    """Log probabilities for the response tokens."""
    multi_modal_data: Optional[dict[str, Any]] = None
    """Multi-modal data for multi-modal tools."""
    reward_score: Optional[float] = None
    """Reward score for the trajectory."""
    num_turns: int = 0
    """Number of chat turns, including user, assistant, tool."""
    metrics: AgentLoopMetrics
    """Auxiliary performance metrics"""
    extra_fields: Optional[dict[str, Any]] = None
    """Extra fields for storing additional data like conversation messages."""


class _InternalAgentLoopOutput(AgentLoopOutput):
    """Internal agent loop output with padded sequences."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    prompt_ids: torch.Tensor
    """Padded prompt token ids."""
    response_ids: torch.Tensor
    """Padded response token ids."""
    input_ids: torch.Tensor
    """Padded input ids(prompt_ids + response_ids)."""
    position_ids: torch.Tensor
    """Padded position ids."""
    response_mask: torch.Tensor
    """Padded response mask."""
    attention_mask: torch.Tensor
    """Padded attention mask."""
    response_logprobs: Optional[torch.Tensor] = None
    """Padded log probabilities for the response tokens."""
    multi_modal_inputs: Optional[dict[str, torch.Tensor]] = None
    """Multi-modal inputs for processors (e.g., pixel_values, image_grid_thw)."""
    original_input_index: int = 0
    """Index of the original input that generated this output."""
    extra_fields: Optional[dict[str, Any]] = None
    """Extra fields for storing additional data like solution_patch."""


# make hydra.utils.instantiate happy
class _DummyConfig:
    def __init__(self, config: DictConfig) -> None:
        self.config = config


class AgentLoopBase(ABC):
    """An agent loop takes a input message, chat with OpenAI compatible LLM server and interact with various
    environments."""

    _class_initialized = False

    def __init__(
        self,
        trainer_config: _DummyConfig,
        server_manager: AsyncLLMServerManager,
        tokenizer: AutoTokenizer,
        processor: AutoProcessor,
        **kwargs,
    ):
        """Initialize agent loop, each sample will have its own loop instance.

        Args:
            trainer_config (_DummyConfig): trainer config.
            server_manager (AsyncLLMServerManager): OpenAI compatible LLM server manager.
            tokenizer (AutoTokenizer): Tokenizer for tokenize messages.
            processor (AutoProcessor): Processor for process messages.
        """
        self.init_class(
            config=trainer_config.config,
            tokenizer=tokenizer,
            processor=processor,
            **kwargs,
        )
        self.config = trainer_config.config
        self.server_manager = server_manager
        self.tokenizer = tokenizer
        self.processor = processor
        self.loop = asyncio.get_running_loop()

    @classmethod
    def init_class(
        cls,
        config: DictConfig,
        tokenizer: AutoTokenizer,
        processor: AutoProcessor,
        **kwargs,
    ):
        """This is used to do heavy initialization work that should shared across all instances. It's only called once.

        Args:
            config (DictConfig): trainer config.
            tokenizer (AutoTokenizer): Tokenizer for tokenize messages.
            processor (AutoProcessor): Processor for process multi_modal data.
            **kwargs: extra kwargs from config file passed in by `hydra.utils.instantiate`.
        """
        if cls._class_initialized:
            return
        cls._class_initialized = True

    @abstractmethod
    async def run(self, sampling_params: dict[str, Any], **kwargs) -> AgentLoopOutput:
        """Run agent loop to interact with LLM server and environment.

        Args:
            sampling_params (Dict[str, Any]): LLM sampling params.
            **kwargs: dataset fields from `verl.utils.dataset.RLHFDataset`.

        Returns:
            AgentLoopOutput: Agent loop output.
        """
        raise NotImplementedError


"""Agent loop registry: key is agent_name, value is a dict of agent loop config
used by hydra.utils.instantiate to initialize agent loop instance.

https://hydra.cc/docs/advanced/instantiate_objects/overview/
"""
_agent_loop_registry: dict[str, dict] = {}


def register(agent_name: str):
    """Register agent loop class."""

    def decorator(subclass: type[AgentLoopBase]) -> type[AgentLoopBase]:
        fqdn = f"{subclass.__module__}.{subclass.__qualname__}"
        _agent_loop_registry[agent_name] = {"_target_": fqdn}
        return subclass

    return decorator


# RewardManagerWorker removed - reward computation now handled in batch during training


@ray.remote
class AgentLoopWorker:
    """Agent loop worker takes a batch of messages and run each message in an agent loop."""

    def __init__(
        self,
        config: DictConfig,
        server_handles: list[ray.actor.ActorHandle],
        worker_id: int = 0,
    ):
        """Initialize agent loop manager.

        Args:
            config (DictConfig): YAML config.
            server_handles (List[ray.actor.ActorHandle]): OpenAI compatible LLM server actor handles.
            worker_id (int): Unique identifier for this worker (default: 0).
        """
        init_start = time.time()
        print(
            f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] 🚀 AgentLoopWorker {worker_id} initialization started"
        )

        self.config = config
        self.worker_id = worker_id
        t_start = time.time()
        self.server_manager = AsyncLLMServerManager(config, server_handles)
        print(
            f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] ⏱️  Server manager init: {time.time() - t_start:.3f}s"
        )

        model_path = config.actor_rollout_ref.model.path
        self.model_name = "/".join(model_path.split("/")[-2:])

        t_start = time.time()
        local_path = copy_to_local(config.actor_rollout_ref.model.path)
        print(
            f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] ⏱️  Copy model to local: {time.time() - t_start:.3f}s"
        )

        t_start = time.time()
        self.tokenizer = hf_tokenizer(local_path, trust_remote_code=True)
        print(
            f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] ⏱️  Load tokenizer: {time.time() - t_start:.3f}s"
        )

        t_start = time.time()
        self.processor = hf_processor(local_path, trust_remote_code=True)
        print(
            f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] ⏱️  Load processor: {time.time() - t_start:.3f}s"
        )

        agent_loop_config_path = (
            config.actor_rollout_ref.rollout.agent.agent_loop_config_path
        )
        if agent_loop_config_path:
            agent_loop_configs = OmegaConf.load(agent_loop_config_path)
            for agent_loop_config in agent_loop_configs:
                _agent_loop_registry[agent_loop_config.name] = agent_loop_config
        if (
            self.config.actor_rollout_ref.model.get("custom_chat_template", None)
            is not None
        ):
            if self.processor is not None:
                self.processor.chat_template = (
                    self.config.actor_rollout_ref.model.custom_chat_template
                )
            self.tokenizer.chat_template = (
                self.config.actor_rollout_ref.model.custom_chat_template
            )

        # RewardManagerWorker removed - reward computation now handled in batch during training

        t_start = time.time()
        trace_config = self.config.actor_rollout_ref.rollout.get("trace", {})
        RolloutTraceConfig.init(
            self.config.trainer.project_name,
            self.config.trainer.experiment_name,
            trace_config.get("backend"),
            trace_config.get("token2text", False),
        )
        print(
            f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] ⏱️  Trace config init: {time.time() - t_start:.3f}s"
        )

        total_init_time = time.time() - init_start
        print(
            f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] ✅ AgentLoopWorker {worker_id} initialization complete: {total_init_time:.3f}s total"
        )

    async def generate_sequences(self, batch: DataProto) -> DataProto:
        """Generate sequences from agent loop.

        Args:
            batch (DataProto): Input batch.

        Returns:
            DataProto: Output batch.
            - prompts: [bsz, prompt_length], prompt token ids from dataset.
            - responses: [bsz, response_length], output token ids include response tokens
              from LLM generation and observation tokens from tool_calls.
            - response_mask: [bsz, response_length], 1 for LLM generated tokens, 0 for observation/padding tokens.
            - input_ids: [bsz, prompt_length + response_length], whole sequence token ids, including prompt tokens
              and response tokens.
            - attention_mask: [bsz, prompt_length + response_length], 0 for padding tokens, 1 for other tokens.
            - position_ids: [bsz, prompt_length + response_length], incremental position ids.

            For multi-turn conversations:
            responses:     |<- LLM generation ->|<- tool_calls ->|<- LLM generation ->|<- padding ->|
            response_mask: | 1, 1, 1, ..., 1, 1 | 0, 0, .., 0, 0 | 1, 1, 1, ..., 1, 1 | 0, 0, ..., 0|
        """
        config = self.config.actor_rollout_ref.rollout
        sampling_params = dict(
            temperature=config.temperature,
            top_p=config.top_p,
            repetition_penalty=1.0,
            logprobs=config.calculate_log_probs,
        )

        # override sampling params for validation
        if batch.meta_info.get("validate", False):
            sampling_params["top_p"] = config.val_kwargs.top_p
            sampling_params["temperature"] = config.val_kwargs.temperature

        # by default, we assume it's a single turn agent
        if "agent_name" not in batch.non_tensor_batch:
            batch.non_tensor_batch["agent_name"] = np.array(
                ["single_turn_agent"] * len(batch), dtype=object
            )

        if "index" in batch.non_tensor_batch:
            index = batch.non_tensor_batch["index"]
        else:
            index = np.arange(len(batch))

        trajectory_info = await get_trajectory_info(
            batch.meta_info.get("global_steps", -1),
            index.tolist(),
            batch.meta_info.get("validate", False),
        )

        tasks = []
        input_metadata_list = []  # Track original metadata for each input
        for i in range(len(batch)):
            kwargs = {k: v[i] for k, v in batch.non_tensor_batch.items()}
            # Store the original metadata for this input
            input_metadata = {k: v[i] for k, v in batch.non_tensor_batch.items()}
            input_metadata_list.append(input_metadata)
            # Add input index to track which input this is
            kwargs["_original_input_index"] = i
            tasks.append(
                asyncio.create_task(
                    self._run_agent_loop(sampling_params, trajectory_info[i], **kwargs)
                )
            )
        outputs = await asyncio.gather(*tasks)

        # Unpack outputs and truncation stats
        internal_outputs_list = []
        worker_truncation_stats = {
            "prompt_truncations": 0,
            "response_truncations": 0,
            "total_original_prompt_tokens": 0,
            "total_truncated_prompt_tokens": 0,
            "total_original_response_tokens": 0,
            "total_truncated_response_tokens": 0,
            "max_prompt_length": 0,
            "max_response_length": 0,
        }

        for result in outputs:
            if isinstance(result, tuple) and len(result) == 2:
                internal_outputs, truncation_stats = result
                internal_outputs_list.append(internal_outputs)

                # Aggregate truncation stats from this task
                if truncation_stats:
                    worker_truncation_stats["prompt_truncations"] += truncation_stats[
                        "prompt_truncations"
                    ]
                    worker_truncation_stats["response_truncations"] += truncation_stats[
                        "response_truncations"
                    ]
                    worker_truncation_stats["total_original_prompt_tokens"] += (
                        truncation_stats["total_original_prompt_tokens"]
                    )
                    worker_truncation_stats["total_truncated_prompt_tokens"] += (
                        truncation_stats["total_truncated_prompt_tokens"]
                    )
                    worker_truncation_stats["total_original_response_tokens"] += (
                        truncation_stats["total_original_response_tokens"]
                    )
                    worker_truncation_stats["total_truncated_response_tokens"] += (
                        truncation_stats["total_truncated_response_tokens"]
                    )
                    worker_truncation_stats["max_prompt_length"] = max(
                        worker_truncation_stats["max_prompt_length"],
                        truncation_stats["max_prompt_length"],
                    )
                    worker_truncation_stats["max_response_length"] = max(
                        worker_truncation_stats["max_response_length"],
                        truncation_stats["max_response_length"],
                    )
            else:
                # Handle old format (shouldn't happen with new code)
                internal_outputs_list.append(result)

        output = self._postprocess(internal_outputs_list, original_batch=batch)

        # Add truncation stats to meta_info for manager aggregation
        if worker_truncation_stats and any(worker_truncation_stats.values()):
            if not hasattr(output, "meta_info"):
                output.meta_info = {}
            output.meta_info["truncation_stats"] = worker_truncation_stats

        return output

    async def _run_agent_loop(
        self,
        sampling_params: dict[str, Any],
        trajectory: dict[str, Any],
        *,
        agent_name: str,
        **kwargs,
    ) -> list[_InternalAgentLoopOutput]:
        with rollout_trace_attr(
            step=trajectory["step"],
            sample_index=trajectory["sample_index"],
            rollout_n=trajectory["rollout_n"],
            validate=trajectory["validate"],
            name="agent_loop",
        ):
            assert agent_name in _agent_loop_registry, (
                f"Agent loop {agent_name} not registered, registered agent loops: {_agent_loop_registry.keys()}"
            )

            agent_loop_config = _agent_loop_registry[agent_name]
            agent_loop = hydra.utils.instantiate(
                config=agent_loop_config,
                trainer_config=_DummyConfig(config=self.config),
                server_manager=self.server_manager,
                tokenizer=self.tokenizer,
                processor=self.processor,
            )
            outputs: list[AgentLoopOutput] = await agent_loop.run(
                sampling_params, worker_id=self.worker_id, **kwargs
            )
            internal_outputs = []  # Initialize the list to store internal outputs

            # Initialize batch-level truncation statistics
            batch_truncation_stats = {
                "prompt_truncations": 0,
                "response_truncations": 0,
                "total_original_prompt_tokens": 0,
                "total_truncated_prompt_tokens": 0,
                "total_original_response_tokens": 0,
                "total_truncated_response_tokens": 0,
                "max_prompt_length": 0,
                "max_response_length": 0,
            }

            for output in outputs:
                # Reward computation is now handled in batch during training, not individually

                # NOTE: consistent with batch version of generate_sequences in vllm_rollout_spmd.py
                # prompt_ids: left padded with zeros (e.g., [0,0,0,0,1,2,3,4])
                # response_ids: right padded with zeros (e.g., [5,6,7,8,0,0,0,0])
                # input_ids: concatenation of prompt + response
                # Mask:
                # For example, if the prompt is [1,2,3,4] and the response is [5,6,7,(tool start)8,9(tool end),10,11,12]
                # - prompt_attention_mask: 0s for padding, 1s for tokens
                #   e.g., [0,0,0,0,1,1,1,1]
                # - response_attention_mask: 0s for padding, 1s for tokens
                #   e.g., [1,1,1,1,1,1,1,1,1,1,1,0,0,0,0]
                # attention_mask: concatenation of prompt_attention_mask and response_attention_mask
                #   e.g., [0,0,0,0,1,1,1,1(prompt),1,1,1,1,1,1,1,1,1,1,1,0,0,0,0(response)]
                # - response_mask: 1s for LLM generated tokens, 0 for tool response/padding tokens
                #   e.g., [1,1,1,1,1,1,1,(tool start),0,0(tool end),1,1,0,0,0,0]
                # - position_ids: sequential positions for tokens, starting at 0
                #   e.g., [0,0,0,0,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,0,0,0,0]

                # Truncate prompt_ids if too long and accumulate statistics
                prompt_ids = output.prompt_ids
                max_prompt_length = self.config.actor_rollout_ref.rollout.prompt_length
                original_prompt_length = len(prompt_ids)

                # Update batch statistics
                batch_truncation_stats["total_original_prompt_tokens"] += (
                    original_prompt_length
                )
                batch_truncation_stats["max_prompt_length"] = max(
                    batch_truncation_stats["max_prompt_length"], original_prompt_length
                )

                if original_prompt_length > max_prompt_length:
                    logger.warning(
                        f"Truncating prompt_ids from {original_prompt_length} to {max_prompt_length} tokens"
                    )
                    batch_truncation_stats["prompt_truncations"] += 1
                    batch_truncation_stats["total_truncated_prompt_tokens"] += (
                        max_prompt_length
                    )

                    # Truncate from the left (keep the most recent tokens)
                    prompt_ids = prompt_ids[-max_prompt_length:]
                else:
                    batch_truncation_stats["total_truncated_prompt_tokens"] += (
                        original_prompt_length
                    )

                self.tokenizer.padding_side = "left"
                prompt_output = self.tokenizer.pad(
                    {"input_ids": prompt_ids},
                    padding="max_length",
                    max_length=max_prompt_length,
                    return_tensors="pt",
                    return_attention_mask=True,
                )
                if prompt_output["input_ids"].dim() == 1:
                    prompt_output["input_ids"] = prompt_output["input_ids"].unsqueeze(0)
                    prompt_output["attention_mask"] = prompt_output[
                        "attention_mask"
                    ].unsqueeze(0)

                # Truncate response_ids if too long and accumulate statistics
                response_ids = output.response_ids
                response_mask = output.response_mask
                response_logprobs = output.response_logprobs
                max_response_length = (
                    self.config.actor_rollout_ref.rollout.response_length
                )
                original_response_length = len(response_ids)

                # Update batch statistics
                batch_truncation_stats["total_original_response_tokens"] += (
                    original_response_length
                )
                batch_truncation_stats["max_response_length"] = max(
                    batch_truncation_stats["max_response_length"],
                    original_response_length,
                )

                if original_response_length > max_response_length:
                    logger.warning(
                        f"Truncating response_ids from {original_response_length} to {max_response_length} tokens"
                    )
                    batch_truncation_stats["response_truncations"] += 1
                    batch_truncation_stats["total_truncated_response_tokens"] += (
                        max_response_length
                    )

                    # Truncate from the right (keep the first tokens)
                    response_ids = response_ids[:max_response_length]
                    # Also truncate corresponding mask and logprobs
                    if response_mask and len(response_mask) > max_response_length:
                        response_mask = response_mask[:max_response_length]
                    if (
                        response_logprobs
                        and len(response_logprobs) > max_response_length
                    ):
                        response_logprobs = response_logprobs[:max_response_length]
                else:
                    batch_truncation_stats["total_truncated_response_tokens"] += (
                        original_response_length
                    )

                self.tokenizer.padding_side = "right"
                response_output = self.tokenizer.pad(
                    {"input_ids": response_ids},
                    padding="max_length",
                    max_length=max_response_length,
                    return_tensors="pt",
                    return_attention_mask=True,
                )
                if response_output["input_ids"].dim() == 1:
                    response_output["input_ids"] = response_output[
                        "input_ids"
                    ].unsqueeze(0)
                    response_output["attention_mask"] = response_output[
                        "attention_mask"
                    ].unsqueeze(0)

                response_mask_output = self.tokenizer.pad(
                    {"input_ids": response_mask},
                    padding="max_length",
                    max_length=max_response_length,
                    return_tensors="pt",
                    return_attention_mask=False,
                )
                if response_mask_output["input_ids"].dim() == 1:
                    response_mask_output["input_ids"] = response_mask_output[
                        "input_ids"
                    ].unsqueeze(0)

                padded_response_logprobs = None
                if response_logprobs is not None:
                    pad_size = max_response_length - len(response_logprobs)
                    padded_response_logprobs = torch.tensor(
                        response_logprobs + [0.0] * pad_size
                    ).unsqueeze(0)

                response_mask = (
                    response_mask_output["input_ids"]
                    * response_output["attention_mask"]
                )
                attention_mask = torch.cat(
                    [
                        prompt_output["attention_mask"],
                        response_output["attention_mask"],
                    ],
                    dim=1,
                )
                input_ids = torch.cat(
                    [prompt_output["input_ids"], response_output["input_ids"]], dim=1
                )

                # Handle multi-modal inputs and position_ids calculation
                # Only support Qwen2VLImageProcessor for multi-modal processing currently
                # TODO: support other multi-modal inputs
                # CRITICAL FIX: Use empty dict instead of None to prevent "NoneType is not iterable" errors
                multi_modal_inputs = {}
                if (
                    self.processor is not None
                    and "Qwen2VLImageProcessor"
                    in self.processor.image_processor.__class__.__name__
                ):
                    from verl.models.transformers.qwen2_vl import get_rope_index

                    images = output.multi_modal_data.get("image", None)
                    current_text = self.tokenizer.decode(
                        input_ids.squeeze(0), skip_special_tokens=True
                    )
                    multi_modal_inputs = self.processor(
                        text=[current_text], images=images, return_tensors="pt"
                    )
                    multi_modal_inputs.pop("input_ids", None)
                    multi_modal_inputs.pop("attention_mask", None)

                    # We must use dict(multi_modal_inputs) to convert BatchFeature values to a new dict
                    # because np.array() only keeps the keys for BatchFeature.
                    multi_modal_inputs = dict(multi_modal_inputs)

                    image_grid_thw = multi_modal_inputs.get("image_grid_thw")
                    video_grid_thw = multi_modal_inputs.get("video_grid_thw")
                    second_per_grid_ts = multi_modal_inputs.get("second_per_grid_ts")

                    position_ids = get_rope_index(
                        self.processor,
                        input_ids=input_ids.squeeze(0),
                        image_grid_thw=image_grid_thw,
                        video_grid_thw=video_grid_thw,
                        second_per_grid_ts=second_per_grid_ts,
                        attention_mask=attention_mask.squeeze(0),
                    ).unsqueeze(0)  # (1, 3, seq_len)
                else:
                    position_ids = compute_position_id_with_mask(
                        attention_mask
                    )  # (1, seq_len)

                internal_output = _InternalAgentLoopOutput(
                    prompt_ids=prompt_output["input_ids"],
                    response_ids=response_output["input_ids"],
                    input_ids=input_ids,
                    position_ids=position_ids,
                    response_mask=response_mask,
                    attention_mask=attention_mask,
                    response_logprobs=padded_response_logprobs,
                    multi_modal_inputs=multi_modal_inputs,
                    multi_modal_data=output.multi_modal_data,
                    reward_score=None,  # Rewards computed in batch during training
                    original_input_index=kwargs.get("_original_input_index", 0),
                    num_turns=output.num_turns,
                    metrics=output.metrics,
                    extra_fields=output.extra_fields,  # Keep extra_fields for solution_patch extraction
                )

                internal_outputs.append(internal_output)

            # Return both internal outputs and truncation stats for manager aggregation
            return internal_outputs, batch_truncation_stats

    def _postprocess(
        self,
        inputs_list: list[list[_InternalAgentLoopOutput]],
        original_batch: DataProto = None,
    ) -> DataProto:
        """Process the padded outputs from _run_agent_loop and combine them into a batch."""
        # Convert lists back to tensors and stack them to create a batch.
        inputs = [input for sublist in inputs_list for input in sublist]

        # Handle case where all agent loops returned empty lists
        if not inputs:
            logger.warning(
                "🚨 All agent loops returned empty outputs, creating minimal empty DataProto"
            )

            # Create minimal empty batch
            empty_batch = TensorDict(
                {
                    "prompts": torch.empty((0, 1), dtype=torch.long),
                    "responses": torch.empty((0, 1), dtype=torch.long),
                    "response_mask": torch.empty((0, 1), dtype=torch.long),
                    "input_ids": torch.empty((0, 2), dtype=torch.long),
                    "attention_mask": torch.empty((0, 2), dtype=torch.long),
                    "position_ids": torch.empty((0, 2), dtype=torch.long),
                },
                batch_size=0,
            )

            return DataProto(
                batch=empty_batch,
                non_tensor_batch={
                    "__num_turns__": np.array([], dtype=np.int32),
                    "original_input_index": np.array([], dtype=np.int32),
                    "solution_patch": np.array([], dtype=object),
                    "instance_id": np.array([], dtype=object),
                    "multi_modal_inputs": np.array([], dtype=object),
                },
                meta_info={"metrics": []},
            )
        prompt_ids = torch.cat([input.prompt_ids for input in inputs], dim=0)
        response_ids = torch.cat([input.response_ids for input in inputs], dim=0)
        response_mask = torch.cat([input.response_mask for input in inputs], dim=0)
        attention_mask = torch.cat([input.attention_mask for input in inputs], dim=0)
        input_ids = torch.cat([input.input_ids for input in inputs], dim=0)
        position_ids = torch.cat([input.position_ids for input in inputs], dim=0)
        optional_outputs = {}
        # CRITICAL FIX: Always include rollout_log_probs to ensure consistent tensor dict structure
        # across all workers, preventing DataProto.concat KeyError
        if inputs[0].response_logprobs is not None:
            optional_outputs["rollout_log_probs"] = torch.cat(
                [input.response_logprobs for input in inputs], dim=0
            )
        else:
            # Create dummy tensor with same batch size but zero values
            batch_size = len(inputs)
            response_length = inputs[0].response_ids.shape[1]
            optional_outputs["rollout_log_probs"] = torch.zeros(
                batch_size, response_length, dtype=torch.float32
            )

        batch = TensorDict(
            {
                "prompts": prompt_ids,  # [bsz, prompt_length]
                "responses": response_ids,  # [bsz, response_length]
                "response_mask": response_mask,  # [bsz, response_length]
                "input_ids": input_ids,  # [bsz, prompt_length + response_length]
                "attention_mask": attention_mask,  # [bsz, prompt_length + response_length]
                # position_ids: [bsz, 3, prompt_length + response_length] or [bsz, prompt_length + response_length]
                "position_ids": position_ids,
                **optional_outputs,
            },
            batch_size=len(inputs),
        )

        # Individual reward scores removed - rewards computed in batch during training

        non_tensor_batch = {
            "__num_turns__": np.array(
                [input.num_turns for input in inputs], dtype=np.int32
            ),
        }

        # Add original_input_index to track which input generated each output
        original_input_indices = [input.original_input_index for input in inputs]
        non_tensor_batch["original_input_index"] = np.array(
            original_input_indices, dtype=np.int32
        )

        # Add solution_patch and instance_id from extra_fields to non_tensor_batch
        # CRITICAL FIX: Always include these keys to ensure consistent non_tensor_batch structure
        # across all workers, preventing DataProto.concat assertion errors
        solution_patches = []
        instance_ids = []
        for input in inputs:
            if hasattr(input, "extra_fields") and input.extra_fields:
                solution_patches.append(input.extra_fields.get("solution_patch", ""))
                instance_ids.append(input.extra_fields.get("instance_id", "unknown"))
            else:
                solution_patches.append("")
                instance_ids.append("unknown")

        # Always add these keys to ensure consistent structure across workers
        non_tensor_batch["solution_patch"] = np.array(solution_patches, dtype=object)
        non_tensor_batch["instance_id"] = np.array(instance_ids, dtype=object)

        # Add multi_modal_inputs to non_tensor_batch
        # CRITICAL FIX: Always include this key to ensure consistent non_tensor_batch structure
        # across all workers, preventing DataProto.concat assertion errors
        # CRITICAL FIX: Replace None values with empty dict to prevent "NoneType is not iterable" errors
        multi_modal_inputs_list = [
            input.multi_modal_inputs if input.multi_modal_inputs is not None else {}
            for input in inputs
        ]
        non_tensor_batch["multi_modal_inputs"] = np.array(
            multi_modal_inputs_list, dtype=object
        )

        # CRITICAL FIX: Preserve original input metadata for variable-length outputs
        # Each output needs to know which input it came from
        if original_batch is not None and original_batch.non_tensor_batch:
            # Properly map each output to its original input metadata
            # We track which input generated which outputs using _original_input_index

            for key, original_values in original_batch.non_tensor_batch.items():
                if (
                    key not in non_tensor_batch and key != "_original_input_index"
                ):  # Don't override existing keys
                    if isinstance(original_values, np.ndarray):
                        # Create metadata array for outputs based on which input generated them
                        output_metadata = []
                        for input_output in inputs:
                            # Get the original input index for this output
                            if hasattr(input_output, "original_input_index"):
                                input_idx = input_output.original_input_index
                            else:
                                # Fallback: use first input's metadata
                                input_idx = 0

                            # Use the metadata from the original input
                            if input_idx < len(original_values):
                                output_metadata.append(original_values[input_idx])
                            else:
                                output_metadata.append(
                                    original_values[0]
                                    if len(original_values) > 0
                                    else None
                                )

                        non_tensor_batch[key] = np.array(
                            output_metadata, dtype=original_values.dtype
                        )

        metrics = [input.metrics.model_dump() for input in inputs]

        return DataProto(
            batch=batch,
            non_tensor_batch=non_tensor_batch,
            meta_info={"metrics": metrics},
        )


async def get_trajectory_info(step, index, validate):
    """Get trajectory info.

    Args:
        step (int): global steps in the trainer.
        index (list): form datastore extra_info.index column.
        validate (bool): whether is a validate step.

    Returns:
        list: trajectory.
    """
    trajectory_info = []
    rollout_n = 0
    for i in range(len(index)):
        if i > 0 and index[i - 1] == index[i]:
            rollout_n += 1
        else:
            rollout_n = 0
        trajectory_info.append(
            {
                "step": step,
                "sample_index": index[i],
                "rollout_n": rollout_n,
                "validate": validate,
            }
        )
    return trajectory_info


class AgentLoopManager:
    """Agent loop manager that manages a group of agent loop workers."""

    def __init__(self, config: DictConfig, worker_group: RayWorkerGroup):
        """Initialize agent loop manager.

        Args:
            config (DictConfig): trainer config.
            worker_group (RayWorkerGroup): ActorRolloutRef worker group.
        """
        self.config = config
        self.worker_group = worker_group

        # Initialize global inference step counter
        self.global_inference_step = 0

        # Set up output directory for agent loop outputs
        self.run_name = config.trainer.experiment_name
        # Use local directory instead of gcs_view to avoid permission issues
        self.output_dir = Path(f"/tmp/verl_outputs/{self.run_name}")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.output_file = self.output_dir / "all_agentloopoutputs.jsonl"

        logger.info(f"Agent loop outputs will be saved to: {self.output_file}")

        self._initialize_llm_servers()
        self._init_agent_loop_workers()

        # Initially we're in sleep mode.
        self.sleep()

    def _initialize_llm_servers(self):
        init_start = time.time()
        print(
            f"\n[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] 🔧 Initializing LLM servers..."
        )

        self.rollout_tp_size = (
            self.config.actor_rollout_ref.rollout.tensor_model_parallel_size
        )
        self.rollout_dp_size = self.worker_group.world_size // self.rollout_tp_size
        print(
            f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}]   TP size: {self.rollout_tp_size}, DP size: {self.rollout_dp_size}"
        )

        workers_info = ray.get(
            [
                worker.__ray_call__.remote(
                    lambda self: ray.get_runtime_context().get_node_id()
                )
                for worker in self.worker_group.workers
            ]
        )
        assert len(workers_info) == self.worker_group.world_size

        self.async_llm_servers = [None] * self.rollout_dp_size
        self.server_addresses = [None] * self.rollout_dp_size

        if self.config.actor_rollout_ref.rollout.agent.custom_async_server:
            server_class = async_server_class(
                rollout_backend=self.config.actor_rollout_ref.rollout.name,
                rollout_backend_module=self.config.actor_rollout_ref.rollout.agent.custom_async_server.path,
                rollout_backend_class=self.config.actor_rollout_ref.rollout.agent.custom_async_server.name,
            )
        else:
            server_class = async_server_class(
                rollout_backend=self.config.actor_rollout_ref.rollout.name
            )

        # Start all server instances, restart if address already in use.
        unready_dp_ranks = set(range(self.rollout_dp_size))
        while len(unready_dp_ranks) > 0:
            servers = {
                rollout_dp_rank: server_class.options(
                    # make sure AsyncvLLMServer colocates with its corresponding workers
                    scheduling_strategy=ray.util.scheduling_strategies.NodeAffinitySchedulingStrategy(
                        node_id=workers_info[rollout_dp_rank * self.rollout_tp_size],
                        soft=False,
                    ),
                    name=f"async_llm_server_{rollout_dp_rank}",
                ).remote(
                    self.config,
                    self.rollout_dp_size,
                    rollout_dp_rank,
                    self.worker_group.name_prefix,
                )
                for rollout_dp_rank in unready_dp_ranks
            }

            for rollout_dp_rank, server in servers.items():
                try:
                    address = ray.get(server.get_server_address.remote())
                    self.server_addresses[rollout_dp_rank] = address
                    self.async_llm_servers[rollout_dp_rank] = server
                    unready_dp_ranks.remove(rollout_dp_rank)
                except Exception:
                    ray.kill(server)
                    print(
                        f"rollout server {rollout_dp_rank} failed, maybe address already in use, restarting..."
                    )

        # All server instances are ready, init AsyncLLM engine.
        t_start = time.time()
        ray.get([server.init_engine.remote() for server in self.async_llm_servers])
        print(
            f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] ⏱️  AsyncLLM engine init: {time.time() - t_start:.3f}s"
        )

        total_server_time = time.time() - init_start
        print(
            f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] ✅ LLM servers initialized: {total_server_time:.3f}s total"
        )

    def _init_agent_loop_workers(self):
        init_start = time.time()
        print(
            f"\n[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] 👥 Initializing agent loop workers..."
        )

        self.agent_loop_workers = []
        num_workers = self.config.actor_rollout_ref.rollout.agent.num_workers
        print(
            f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}]   Creating {num_workers} workers..."
        )

        node_ids = [
            node["NodeID"]
            for node in ray.nodes()
            if node["Alive"] and node["Resources"].get("CPU", 0) > 0
        ]
        for i in range(num_workers):
            # Round-robin scheduling over the all nodes
            node_id = node_ids[i % len(node_ids)]
            self.agent_loop_workers.append(
                AgentLoopWorker.options(
                    name=f"agent_loop_worker_{i}",
                    scheduling_strategy=ray.util.scheduling_strategies.NodeAffinitySchedulingStrategy(
                        node_id=node_id, soft=True
                    ),
                ).remote(self.config, self.async_llm_servers, worker_id=i)
            )

        total_worker_time = time.time() - init_start
        print(
            f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] ✅ Agent loop workers created: {total_worker_time:.3f}s total"
        )

    def generate_sequences(self, prompts: DataProto) -> DataProto:
        """Split input batch and dispatch to agent loop workers.

        Args:
            prompts (DataProto): Input batch.

        Returns:
            DataProto: Output batch.
        """
        if self.config.actor_rollout_ref.rollout.free_cache_engine:
            self.wake_up()
        chunkes = prompts.chunk(len(self.agent_loop_workers))
        outputs = ray.get(
            [
                worker.generate_sequences.remote(chunk)
                for worker, chunk in zip(self.agent_loop_workers, chunkes, strict=True)
            ]
        )

        # Save agent loop outputs to jsonl file
        self._save_agent_loop_outputs(outputs)

        output = DataProto.concat(outputs)
        if self.config.actor_rollout_ref.rollout.free_cache_engine:
            self.sleep()

        # calculate performance metrics
        metrics = [
            output.meta_info["metrics"] for output in outputs
        ]  # List[List[Dict[str, str]]]
        timing = self._performance_metrics(metrics, output)

        # Aggregate truncation statistics from all workers
        truncation_stats = self._aggregate_truncation_stats(outputs)
        if truncation_stats:
            timing.update(truncation_stats)

        output.meta_info = {"timing": timing}
        return output

    def _performance_metrics(
        self, metrics: list[list[dict[str, str]]], output: DataProto
    ) -> dict[str, float]:
        timing = {}
        t_generate_sequences = np.array(
            [metric["generate_sequences"] for chunk in metrics for metric in chunk]
        )
        t_tool_calls = np.array(
            [metric["tool_calls"] for chunk in metrics for metric in chunk]
        )

        # Handle empty arrays to prevent "zero-size array to reduction operation minimum" error
        if len(t_generate_sequences) > 0:
            timing["agent_loop/generate_sequences/min"] = t_generate_sequences.min()
            timing["agent_loop/generate_sequences/max"] = t_generate_sequences.max()
            timing["agent_loop/generate_sequences/mean"] = t_generate_sequences.mean()
        else:
            logger.warning("No generate_sequences metrics found - using default values")
            timing["agent_loop/generate_sequences/min"] = 0.0
            timing["agent_loop/generate_sequences/max"] = 0.0
            timing["agent_loop/generate_sequences/mean"] = 0.0

        if len(t_tool_calls) > 0:
            timing["agent_loop/tool_calls/min"] = t_tool_calls.min()
            timing["agent_loop/tool_calls/max"] = t_tool_calls.max()
            timing["agent_loop/tool_calls/mean"] = t_tool_calls.mean()
        else:
            logger.warning("No tool_calls metrics found - using default values")
            timing["agent_loop/tool_calls/min"] = 0.0
            timing["agent_loop/tool_calls/max"] = 0.0
            timing["agent_loop/tool_calls/mean"] = 0.0

        # batch sequence generation is bounded by the slowest sample
        if len(t_generate_sequences) > 0 and len(t_tool_calls) > 0:
            slowest = np.argmax(t_generate_sequences + t_tool_calls)
            attention_mask = output.batch["attention_mask"][slowest]
            prompt_length = output.batch["prompts"].shape[1]
            timing["agent_loop/slowest/generate_sequences"] = t_generate_sequences[
                slowest
            ]
            timing["agent_loop/slowest/tool_calls"] = t_tool_calls[slowest]
            timing["agent_loop/slowest/prompt_length"] = (
                attention_mask[:prompt_length].sum().item()
            )
            timing["agent_loop/slowest/response_length"] = (
                attention_mask[prompt_length:].sum().item()
            )
        else:
            # Use default values when no metrics are available
            timing["agent_loop/slowest/generate_sequences"] = 0.0
            timing["agent_loop/slowest/tool_calls"] = 0.0
            timing["agent_loop/slowest/prompt_length"] = 0
            timing["agent_loop/slowest/response_length"] = 0

        return timing

    def _aggregate_truncation_stats(self, outputs: list[DataProto]) -> dict[str, float]:
        """Aggregate truncation statistics from all workers and log to wandb."""
        # Initialize aggregated stats
        aggregated_stats = {
            "prompt_truncations": 0,
            "response_truncations": 0,
            "total_original_prompt_tokens": 0,
            "total_truncated_prompt_tokens": 0,
            "total_original_response_tokens": 0,
            "total_truncated_response_tokens": 0,
            "max_prompt_length": 0,
            "max_response_length": 0,
            "total_samples": 0,
        }

        # Collect stats from all worker outputs
        for output in outputs:
            # Look for truncation stats in the output meta_info
            if hasattr(output, "meta_info") and "truncation_stats" in output.meta_info:
                stats = output.meta_info["truncation_stats"]
                aggregated_stats["prompt_truncations"] += stats["prompt_truncations"]
                aggregated_stats["response_truncations"] += stats[
                    "response_truncations"
                ]
                aggregated_stats["total_original_prompt_tokens"] += stats[
                    "total_original_prompt_tokens"
                ]
                aggregated_stats["total_truncated_prompt_tokens"] += stats[
                    "total_truncated_prompt_tokens"
                ]
                aggregated_stats["total_original_response_tokens"] += stats[
                    "total_original_response_tokens"
                ]
                aggregated_stats["total_truncated_response_tokens"] += stats[
                    "total_truncated_response_tokens"
                ]
                aggregated_stats["max_prompt_length"] = max(
                    aggregated_stats["max_prompt_length"], stats["max_prompt_length"]
                )
                aggregated_stats["max_response_length"] = max(
                    aggregated_stats["max_response_length"],
                    stats["max_response_length"],
                )
                # Count samples from the worker's batch size
                worker_batch_size = (
                    output.batch_size
                    if hasattr(output, "batch_size")
                    else len(output.batch["input_ids"])
                    if hasattr(output, "batch")
                    else 1
                )
                aggregated_stats["total_samples"] += worker_batch_size

        # If no truncation stats found, return empty dict
        if aggregated_stats["total_samples"] == 0:
            return {}

        # Calculate aggregated metrics
        total_samples = aggregated_stats["total_samples"]
        avg_original_prompt_tokens = (
            aggregated_stats["total_original_prompt_tokens"] / total_samples
        )
        avg_truncated_prompt_tokens = (
            aggregated_stats["total_truncated_prompt_tokens"] / total_samples
        )
        avg_original_response_tokens = (
            aggregated_stats["total_original_response_tokens"] / total_samples
        )
        avg_truncated_response_tokens = (
            aggregated_stats["total_truncated_response_tokens"] / total_samples
        )

        prompt_truncation_rate = aggregated_stats["prompt_truncations"] / total_samples
        response_truncation_rate = (
            aggregated_stats["response_truncations"] / total_samples
        )

        prompt_tokens_saved = (
            aggregated_stats["total_original_prompt_tokens"]
            - aggregated_stats["total_truncated_prompt_tokens"]
        )
        response_tokens_saved = (
            aggregated_stats["total_original_response_tokens"]
            - aggregated_stats["total_truncated_response_tokens"]
        )

        # Create final stats dict for logging
        final_stats = {
            # Batch-level counts (aggregated across all workers)
            "agent_loop_manager/total_samples": total_samples,
            "agent_loop_manager/prompt_truncations": aggregated_stats[
                "prompt_truncations"
            ],
            "agent_loop_manager/response_truncations": aggregated_stats[
                "response_truncations"
            ],
            # Truncation rates
            "agent_loop_manager/prompt_truncation_rate": prompt_truncation_rate,
            "agent_loop_manager/response_truncation_rate": response_truncation_rate,
            # Average token lengths
            "agent_loop_manager/avg_original_prompt_tokens": avg_original_prompt_tokens,
            "agent_loop_manager/avg_truncated_prompt_tokens": avg_truncated_prompt_tokens,
            "agent_loop_manager/avg_original_response_tokens": avg_original_response_tokens,
            "agent_loop_manager/avg_truncated_response_tokens": avg_truncated_response_tokens,
            # Maximum lengths across all workers
            "agent_loop_manager/max_prompt_length": aggregated_stats[
                "max_prompt_length"
            ],
            "agent_loop_manager/max_response_length": aggregated_stats[
                "max_response_length"
            ],
            # Tokens saved by truncation
            "agent_loop_manager/prompt_tokens_saved": prompt_tokens_saved,
            "agent_loop_manager/response_tokens_saved": response_tokens_saved,
            "agent_loop_manager/total_tokens_saved": prompt_tokens_saved
            + response_tokens_saved,
        }

        # Log to wandb if available
        try:
            import wandb

            if wandb.run is not None:
                wandb.log(final_stats)
                logger.info(f"Manager truncation summary: {final_stats}")
                # Log summary if any truncations occurred
                if (
                    aggregated_stats["prompt_truncations"] > 0
                    or aggregated_stats["response_truncations"] > 0
                ):
                    logger.info(
                        f"Manager truncation summary: "
                        f"prompt_truncations={aggregated_stats['prompt_truncations']}/{total_samples}, "
                        f"response_truncations={aggregated_stats['response_truncations']}/{total_samples}, "
                        f"total_tokens_saved={prompt_tokens_saved + response_tokens_saved}"
                    )

        except (ImportError, AttributeError):
            pass  # wandb not available

        return final_stats

    def _save_agent_loop_outputs(self, outputs: list[DataProto]):
        """Save agent loop outputs to jsonl file.

        Args:
            outputs: List of DataProto outputs from agent loop workers
        """
        try:
            # Increment global inference step
            self.global_inference_step += 1

            # Convert outputs to serializable format
            serializable_outputs = []
            for output in outputs:
                output_dict = {
                    "batch_size": output.batch_size
                    if hasattr(output, "batch_size")
                    else len(output.batch["input_ids"])
                    if hasattr(output, "batch")
                    else 0,
                    "non_tensor_batch_keys": list(output.non_tensor_batch.keys())
                    if hasattr(output, "non_tensor_batch")
                    else [],
                    "meta_info": output.meta_info
                    if hasattr(output, "meta_info")
                    else {},
                }

                # Add sample-specific information from non_tensor_batch
                if hasattr(output, "non_tensor_batch"):
                    # Extract instance_id and solution_patch if available
                    if "instance_id" in output.non_tensor_batch:
                        output_dict["instance_ids"] = (
                            output.non_tensor_batch["instance_id"].tolist()
                            if hasattr(output.non_tensor_batch["instance_id"], "tolist")
                            else list(output.non_tensor_batch["instance_id"])
                        )
                    if "solution_patch" in output.non_tensor_batch:
                        output_dict["solution_patches"] = (
                            output.non_tensor_batch["solution_patch"].tolist()
                            if hasattr(
                                output.non_tensor_batch["solution_patch"], "tolist"
                            )
                            else list(output.non_tensor_batch["solution_patch"])
                        )
                    if "__num_turns__" in output.non_tensor_batch:
                        output_dict["num_turns"] = (
                            output.non_tensor_batch["__num_turns__"].tolist()
                            if hasattr(
                                output.non_tensor_batch["__num_turns__"], "tolist"
                            )
                            else list(output.non_tensor_batch["__num_turns__"])
                        )

                serializable_outputs.append(output_dict)

            # Create the record to save
            record = {
                "inference_step": self.global_inference_step,
                "timestamp": datetime.now().isoformat(),
                "run_name": self.run_name,
                "agentloopoutputs": serializable_outputs,
            }

            # Append to jsonl file
            with open(self.output_file, "a", encoding="utf-8") as f:
                json.dump(record, f, ensure_ascii=False)
                f.write("\n")

            logger.info(
                f"Saved agent loop outputs for inference step {self.global_inference_step} to {self.output_file}"
            )

        except Exception as e:
            logger.error(f"Failed to save agent loop outputs: {e}")
            # Don't raise - this shouldn't break training

    def wake_up(self):
        """Wake up all rollout server instances."""
        ray.get([server.wake_up.remote() for server in self.async_llm_servers])

    def sleep(self):
        """Sleep all rollout server instances."""
        ray.get([server.sleep.remote() for server in self.async_llm_servers])
