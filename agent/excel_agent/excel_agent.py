"""Main Excel agent implementation that orchestrates all components."""

import asyncio
import copy
import logging
import time
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

# Import from verl (matching original)
from verl.experimental.agent_loop.agent_loop import AgentLoopBase, AgentLoopOutput, register

# Import our modular components (all use adapter/strategy pattern)
from .modal_client import ModalSandboxClient
from .json_file_oracle_manager import JsonFileOracleManager
from .generation_backend import MultiBackendGenerator
from .verl_tokenizer import VerlTokenizer
from .python_code_extractor import PythonCodeExtractor
from .truncation_strategy import ASTTruncationStrategy
from .filesystem_logging_manager import FileSystemLoggingManager
from .modal_notebook_execution_manager import ModalNotebookExecutionManager
from .interactive_notebook_session_manager import InteractiveNotebookSessionManager

logger = logging.getLogger(__name__)


@register("excel_agent")
class ExcelAgent(AgentLoopBase):
    """
    Modular Excel agent implementation.
    
    This is a refactored version of OrchestratorExcelAgentLoop that breaks
    the monolithic 2382-line file into clean, testable components.
    
    Original: orchestrator_excel_agent_loop.py lines 140-2382
    """
    
    @classmethod
    def init_class(cls, config, tokenizer, processor, **kwargs):
        """Class-level initialization (called once).
        
        Corresponds to lines 169-316 in orchestrator_excel_agent_loop.py
        """
        if cls._class_initialized:
            return
        cls._class_initialized = True
        
        # Store base components
        cls.base_tokenizer = tokenizer
        cls.base_processor = processor
        cls.config = config
        
        # Extract all configuration values
        # (Lines 182-316 in original)
        pass  # TODO: Implementation
    
    def __init__(self, trainer_config, server_manager, tokenizer, processor, **kwargs):
        """Initialize agent with all components.
        
        Corresponds to implicit initialization throughout orchestrator_excel_agent_loop.py
        """
        super().__init__(trainer_config, server_manager, tokenizer, processor, **kwargs)
        
        # Initialize all components
        self._init_components()
        
        # Set up instance state
        self._current_run_id = None
        self._loaded_oracle_instance_id = None
    
    def _init_components(self):
        """Initialize all modular components."""
        
        # 1. Modal sandbox client (lines 224-298, 2224-2332)
        self.sandbox_client = ModalSandboxClient(
            base_url=getattr(self, 'modal_base_url', ''),
            timeout=getattr(self, 'modal_timeout', 3000),
            truncation_strategy=getattr(self, 'truncation_strategy', None),
            truncation_max_tokens=getattr(self, 'truncation_max_tokens', 16000)
        )
        
        # 2. Oracle manager (lines 254-503, 757-845)
        # ADAPTER: JsonFileOracleManager adapts JSON file storage
        self.oracle_manager = JsonFileOracleManager(
            oracle_messages_file=getattr(self, 'oracle_messages_file', None),
            oracle_messages_dir=getattr(self, 'oracle_messages_dir', None)
        ) if getattr(self, 'use_oracle_generation', False) else None
        
        # 3. Verl tokenizer adapter (lines 179-181, 312-316, 1584-1623)
        # This adapts verl's tokenizer to our BaseTokenizer interface
        self.tokenizer_adapter = VerlTokenizer(
            tokenizer=self.tokenizer,
            processor=self.processor,
            enable_tokenization_cache=getattr(self, 'enable_tokenization_cache', True),
            apply_chat_template_kwargs=getattr(self, 'apply_chat_template_kwargs', {}),
            loop=self.loop  # For async operations
        )
        
        # 4. Generation backend (lines 230-243, 518-722, 1830-1882)
        self.generation_backend = MultiBackendGenerator(
            use_oracle_generation=getattr(self, 'use_oracle_generation', False),
            use_modal_endpoint=getattr(self, 'use_modal_endpoint', False),
            oracle_manager=self.oracle_manager,
            modal_chat_endpoint=getattr(self, 'modal_chat_endpoint', None),
            modal_model_name=getattr(self, 'modal_model_name', None),
            modal_timeout=getattr(self, 'modal_timeout', 3000),
            server_manager=self.server_manager,
            tokenizer=self.tokenizer
        )
        
        # 5. Code extractor (lines 194-196, 872-925)
        self.code_extractor = PythonCodeExtractor(
            strict_code_tags=getattr(self, 'strict_code_tags', False),
            auto_detect_code=getattr(self, 'auto_detect_code', True),
            code_pattern=getattr(self, 'code_pattern', None)
        )
        
        # 6. Truncation strategy (lines 300-309, 1511-1582)
        self.truncation_strategy = ASTTruncationStrategy(
            strategy=getattr(self, 'truncation_strategy', 'ast_llm_compaction'),
            max_tokens=getattr(self, 'truncation_max_tokens', 16000),
            tokenizer=self.tokenizer
        ) if getattr(self, 'enable_truncation', True) else None
        
        # 7. Logging manager (lines 66-117, 198-213, 1625-1742)
        # ADAPTER: FileSystemLoggingManager adapts filesystem/volume logging
        self.logging_manager = FileSystemLoggingManager(
            log_tokenized_messages=getattr(self, 'log_tokenized_messages', True),
            tokenization_logs_path=getattr(self, 'tokenization_logs_path', '/mnt/tokenization_logs')
        )
        
        # 8. Execution manager (lines 189-191, 1884-1971, 2009-2114)
        # ADAPTER: ModalNotebookExecutionManager adapts Modal notebook execution
        self.execution_manager = ModalNotebookExecutionManager(
            sandbox_client=self.sandbox_client,
            oracle_manager=self.oracle_manager,
            max_tool_response_length=getattr(self, 'max_tool_response_length', 4096),
            tool_response_truncate_side=getattr(self, 'tool_response_truncate_side', 'right')
        )
        
        # 9. Session manager (lines 947-1324)
        # STRATEGY: InteractiveNotebookSessionManager implements turn-based notebook sessions
        # Could be replaced with ChatSessionManager, BatchProcessingSessionManager, etc.
        self.session_manager = InteractiveNotebookSessionManager(
            tokenizer=self.tokenizer_adapter,  # BaseTokenizer interface
            code_extractor=self.code_extractor,
            execution_manager=self.execution_manager,
            generation_backend=self.generation_backend,
            truncation_strategy=self.truncation_strategy,
            logging_manager=self.logging_manager,
            max_assistant_turns=getattr(self, 'max_assistant_turns', 10),
            max_user_turns=getattr(self, 'max_user_turns', 10),
            max_response_length=getattr(self, 'max_response_length', 2048),
            enable_truncation=getattr(self, 'enable_truncation', True),
            truncation_max_tokens=getattr(self, 'truncation_max_tokens', 16000)
        )
    
    async def run(self, sampling_params: dict[str, Any], **kwargs) -> list[AgentLoopOutput]:
        """Run the Excel agent loop.
        
        Main entry point corresponding to lines 928-945 and 1326-1508 
        in orchestrator_excel_agent_loop.py
        """
        instance_id = kwargs.get("instance_id", "default_instance")
        
        # Log trajectory start (lines 929-934)
        logger.info(f"🚀 TRAJECTORY STARTED for instance: {instance_id}")
        logger.info(f"   Oracle generation: {self.generation_backend.use_oracle_generation}")
        logger.info(f"   Modal endpoint: {self.generation_backend.use_modal_endpoint}")
        
        # Call the main agent loop logic
        return await self._run_agent_loop_safe(sampling_params, **kwargs)
    
    async def _run_agent_loop_safe(self, sampling_params: dict[str, Any], **kwargs) -> list[AgentLoopOutput]:
        """Internal method that runs the actual agent loop logic.
        
        Corresponds to lines 1326-1508 in orchestrator_excel_agent_loop.py
        """
        instance_id = kwargs.get("instance_id", "default_instance")
        agent_loop_start = time.time()
        outputs: list[AgentLoopOutput] = []
        
        # Generate run_id (lines 1338-1340)
        request_id = str(uuid4().hex)[:12]
        run_id = f"run_{request_id}"
        self._current_run_id = run_id
        
        try:
            # Load oracle if needed (lines 1348-1355)
            if self.oracle_manager and self.generation_backend.use_oracle_generation:
                self.oracle_manager.load_oracle_messages(instance_id)
            
            # Initialize sandbox and get first cell data (lines 1386-1396)
            notebook_id = kwargs.get("notebook_id", "leader")
            dataset_name = kwargs.get("dataset_name", "excel-tasks")
            
            sandbox_id, first_cell_content, first_cell_results = await self.sandbox_client.initialize_sandbox(
                instance_id, run_id, notebook_id, dataset_name
            )
            
            # Run the notebook session (lines 1414-1427)
            outputs, sequence_gen_time, final_message = await self._run_notebook_session(
                instance_id=instance_id,
                run_id=run_id,
                notebook_id=notebook_id,
                sampling_params=sampling_params,
                request_id=request_id,
                first_cell_content=first_cell_content,
                first_cell_results=first_cell_results,
                **kwargs
            )
            
            # Extract solution and cleanup (lines 1433-1436)
            solution_patch, solution_metadata = await self.sandbox_client.terminate_sandbox(
                instance_id, run_id
            )
            
            # Update outputs with solution data (lines 1438-1460)
            complete_metrics = {
                "solution_patch": solution_patch,
                "solution_metadata": solution_metadata,
                "instance_id": instance_id,
                "run_id": run_id,
                "profile_sequence_generation_time": sequence_gen_time,
            }
            
            for output in outputs:
                if not hasattr(output, 'extra_fields') or output.extra_fields is None:
                    output.extra_fields = {}
                output.extra_fields.update(complete_metrics)
            
            # Log completion (lines 1467-1477)
            agent_loop_total_time = time.time() - agent_loop_start
            logger.info(f"🎯 TRAJECTORY COMPLETED for {instance_id} in {agent_loop_total_time:.2f}s")
            
            return outputs
            
        except Exception as e:
            # Error handling (lines 1481-1507)
            logger.error(f"🚨 TRAJECTORY FAILED for {instance_id}: {e}")
            return outputs
    
    async def _run_notebook_session(
        self,
        instance_id: str,
        run_id: str,
        notebook_id: str,
        sampling_params: Dict[str, Any],
        request_id: str,
        first_cell_content: Optional[str] = None,
        first_cell_results: Optional[str] = None,
        **kwargs
    ) -> Tuple[List[AgentLoopOutput], float, Dict[str, Any]]:
        """Run a notebook session using the session manager.
        
        Corresponds to lines 947-1324 in orchestrator_excel_agent_loop.py
        """
        # Initialize session state
        state = await self.session_manager.initialize_session(
            instance_id, run_id, sampling_params,
            first_cell_content=first_cell_content,
            first_cell_results=first_cell_results,
            **kwargs
        )
        
        outputs = []
        sequence_gen_time = 0.0
        
        # Main generation/execution loop (lines 1048-1269)
        while True:
            # Check for truncation need
            if self.session_manager.should_truncate(state):
                # Emit intermediate output before truncation
                output = self.session_manager.build_output(state)
                outputs.append(output)
                
                # Apply truncation
                state = await self.session_manager.apply_truncation(state)
            
            # Run a turn
            state, should_continue = await self.session_manager.run_turn(state, sampling_params)
            
            if not should_continue:
                break
            
            # Check turn limits
            if state.assistant_turns >= self.session_manager.max_assistant_turns:
                logger.info(f"Reached max assistant turns: {state.assistant_turns}")
                break
        
        # Create final output (lines 1280-1306)
        final_output = self.session_manager.build_output(state)
        outputs.append(final_output)
        
        # Extract final conversation message
        final_message = state.conversation_messages[-1] if state.conversation_messages else {"content": "", "role": "assistant"}
        
        # Log session completion (lines 1308-1323)
        logger.info(f"📝 NOTEBOOK SESSION COMPLETED for {instance_id}")
        logger.info(f"   Assistant turns: {state.assistant_turns}")
        logger.info(f"   User turns: {state.user_turns}")
        
        return outputs, sequence_gen_time, final_message
