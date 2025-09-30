"""Production Excel agent - NO verl dependencies.

This is a standalone version that can run in production without
any training infrastructure.
"""

import asyncio
import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4
from dataclasses import dataclass

# NO verl imports! Pure production dependencies
from .modal_sandbox_client import ModalSandboxClient
from .python_code_extractor import PythonCodeExtractor
from .interactive_notebook_session_manager import InteractiveNotebookSessionManager
from .filesystem_logging_manager import FileSystemLoggingManager

logger = logging.getLogger(__name__)


@dataclass
class ExcelTaskResult:
    """Production output - NO training fields.
    
    This is what you actually care about in production:
    - Did it succeed?
    - What's the output file?
    - What was the conversation?
    """
    success: bool
    excel_file_path: str
    conversation_messages: List[Dict[str, str]]
    error: Optional[str] = None
    execution_time_seconds: float = 0.0
    assistant_turns: int = 0
    user_turns: int = 0


class ProductionExcelAgent:
    """Excel automation agent for PRODUCTION use.
    
    Key differences from training version:
    - No AgentLoopBase inheritance
    - No response_mask, response_logprobs (training artifacts)
    - Direct API calls instead of server_manager
    - Simple output format (just: success, file_path, conversation)
    - Can use OpenAI/Anthropic/Claude directly
    
    Example:
        agent = ProductionExcelAgent(
            llm_api_key="sk-...",
            llm_model="gpt-4",
            modal_base_url="https://..."
        )
        
        result = await agent.run_task(
            task_description="Create a sales report with charts",
            instance_id="report_001"
        )
        
        if result.success:
            print(f"Excel file: {result.excel_file_path}")
    """
    
    def __init__(
        self,
        llm_api_key: str,
        llm_model: str = "gpt-4",
        llm_provider: str = "openai",  # or "anthropic"
        modal_base_url: str = "",
        modal_timeout: int = 3000,
        max_assistant_turns: int = 25,
        enable_logging: bool = True,
        log_directory: str = "/tmp/excel_agent_logs"
    ):
        """Initialize production Excel agent.
        
        Args:
            llm_api_key: API key for LLM provider
            llm_model: Model name (e.g., "gpt-4", "claude-3-opus")
            llm_provider: "openai" or "anthropic"
            modal_base_url: Modal API base URL for sandbox execution
            modal_timeout: Timeout for Modal API calls
            max_assistant_turns: Max turns before stopping
            enable_logging: Whether to log conversations
            log_directory: Where to save logs
        """
        self.llm_api_key = llm_api_key
        self.llm_model = llm_model
        self.llm_provider = llm_provider
        self.max_assistant_turns = max_assistant_turns
        
        # Initialize components (same as training, but simpler config)
        self.sandbox_client = ModalSandboxClient(
            base_url=modal_base_url,
            timeout=modal_timeout
        )
        
        self.code_extractor = PythonCodeExtractor()
        
        self.logging_manager = FileSystemLoggingManager(
            log_dir=log_directory,
            enabled=enable_logging
        ) if enable_logging else None
        
        # Initialize LLM client based on provider
        self._init_llm_client()
    
    def _init_llm_client(self):
        """Initialize the appropriate LLM client."""
        if self.llm_provider == "openai":
            from openai import AsyncOpenAI
            self.llm_client = AsyncOpenAI(api_key=self.llm_api_key)
        elif self.llm_provider == "anthropic":
            from anthropic import AsyncAnthropic
            self.llm_client = AsyncAnthropic(api_key=self.llm_api_key)
        else:
            raise ValueError(f"Unsupported LLM provider: {self.llm_provider}")
    
    async def _generate_response(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7
    ) -> str:
        """Generate LLM response.
        
        This replaces the complex verl server_manager with direct API calls.
        """
        if self.llm_provider == "openai":
            response = await self.llm_client.chat.completions.create(
                model=self.llm_model,
                messages=messages,
                temperature=temperature
            )
            return response.choices[0].message.content
        
        elif self.llm_provider == "anthropic":
            response = await self.llm_client.messages.create(
                model=self.llm_model,
                messages=messages,
                temperature=temperature,
                max_tokens=4096
            )
            return response.content[0].text
        
        raise ValueError(f"Unsupported provider: {self.llm_provider}")
    
    async def run_task(
        self,
        task_description: str,
        instance_id: str,
        initial_data: Optional[Dict[str, Any]] = None,
        temperature: float = 0.7
    ) -> ExcelTaskResult:
        """Run an Excel automation task.
        
        Args:
            task_description: What to do (e.g., "Create a sales report")
            instance_id: Unique ID for this task
            initial_data: Optional initial data/context
            temperature: LLM sampling temperature
            
        Returns:
            ExcelTaskResult with success status and file path
        """
        import time
        start_time = time.time()
        
        run_id = str(uuid4().hex)[:12]
        notebook_id = "production"
        
        # Initialize conversation
        conversation_messages = [
            {
                "role": "system",
                "content": "You are an Excel automation assistant. Generate Python code to complete tasks."
            },
            {
                "role": "user",
                "content": task_description
            }
        ]
        
        # Log task start
        if self.logging_manager:
            self.logging_manager.log_task_start(instance_id, task_description)
        
        try:
            # Initialize sandbox
            sandbox_id, first_cell_code, first_cell_output = \
                await self.sandbox_client.initialize_sandbox(
                    instance_id=instance_id,
                    run_id=run_id,
                    notebook_id=notebook_id,
                    dataset_name="production_tasks"
                )
            
            # Add first cell results to conversation if available
            if first_cell_code:
                conversation_messages.append({
                    "role": "assistant",
                    "content": first_cell_code
                })
            if first_cell_output:
                conversation_messages.append({
                    "role": "user",
                    "content": first_cell_output
                })
            
            # Main interaction loop
            assistant_turns = 0
            user_turns = 0
            
            while assistant_turns < self.max_assistant_turns:
                # Generate response
                response_text = await self._generate_response(
                    conversation_messages,
                    temperature=temperature
                )
                
                conversation_messages.append({
                    "role": "assistant",
                    "content": response_text
                })
                assistant_turns += 1
                
                # Extract and execute code
                code_blocks = self.code_extractor.extract_code(response_text)
                
                if not code_blocks:
                    # No code - ask for clarification
                    conversation_messages.append({
                        "role": "user",
                        "content": "Please provide executable Python code."
                    })
                    user_turns += 1
                    continue
                
                # Execute code blocks
                execution_results = []
                for code in code_blocks:
                    exec_result = await self.sandbox_client.execute_code(
                        instance_id=instance_id,
                        run_id=run_id,
                        notebook_id=notebook_id,
                        code=code
                    )
                    execution_results.append(exec_result)
                    
                    # Check for completion signal
                    if "-> Ending execution" in exec_result.get("stdout", ""):
                        logger.info("Task completion detected")
                        break
                
                # Add execution results to conversation
                for result in execution_results:
                    if result.get("success"):
                        output_text = result.get("stdout", "") + result.get("stderr", "")
                        if output_text.strip():
                            conversation_messages.append({
                                "role": "user",
                                "content": output_text.strip()
                            })
                            user_turns += 1
                
                # Check if done
                if any("-> Ending execution" in r.get("stdout", "") for r in execution_results):
                    break
            
            # Get final Excel file path
            excel_file_path, metadata = await self.sandbox_client.terminate_sandbox(
                instance_id=instance_id,
                run_id=run_id
            )
            
            execution_time = time.time() - start_time
            
            # Log success
            if self.logging_manager:
                self.logging_manager.log_task_complete(
                    instance_id,
                    success=True,
                    excel_file_path=excel_file_path
                )
            
            return ExcelTaskResult(
                success=True,
                excel_file_path=excel_file_path,
                conversation_messages=conversation_messages,
                execution_time_seconds=execution_time,
                assistant_turns=assistant_turns,
                user_turns=user_turns
            )
        
        except Exception as e:
            logger.error(f"Task failed for {instance_id}: {e}")
            
            # Log failure
            if self.logging_manager:
                self.logging_manager.log_task_complete(
                    instance_id,
                    success=False,
                    error=str(e)
                )
            
            return ExcelTaskResult(
                success=False,
                excel_file_path="",
                conversation_messages=conversation_messages,
                error=str(e),
                execution_time_seconds=time.time() - start_time,
                assistant_turns=assistant_turns,
                user_turns=user_turns
            )


# Example usage
async def main():
    """Example production usage."""
    agent = ProductionExcelAgent(
        llm_api_key="sk-...",  # Your OpenAI/Anthropic API key
        llm_model="gpt-4",
        llm_provider="openai",
        modal_base_url="https://fairies--incremental-leader-agent-api",
        enable_logging=True
    )
    
    result = await agent.run_task(
        task_description="Create a sales report with monthly trends chart",
        instance_id="sales_report_001"
    )
    
    if result.success:
        print(f"✅ Task completed!")
        print(f"Excel file: {result.excel_file_path}")
        print(f"Turns: {result.assistant_turns} assistant, {result.user_turns} user")
        print(f"Time: {result.execution_time_seconds:.2f}s")
    else:
        print(f"❌ Task failed: {result.error}")


if __name__ == "__main__":
    asyncio.run(main())
