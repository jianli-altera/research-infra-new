"""Modular Excel agent implementation.

This package contains a clean, component-based refactoring of the original
OrchestratorExcelAgentLoop from orchestrator_excel_agent_loop.py
"""

from .excel_agent import ExcelAgent
from .modal_sandbox_client import ModalSandboxClient
from .json_file_oracle_manager import JsonFileOracleManager  # Adapter for JSON files
from .generation_backend import MultiBackendGenerator
from .verl_tokenizer import VerlTokenizer  # Adapter for verl
from .python_code_extractor import PythonCodeExtractor  # Language-specific strategy
from .truncation_strategy import ASTTruncationStrategy  # Algorithm-specific strategy
from .filesystem_logging_manager import FileSystemLoggingManager  # Adapter for filesystem
from .modal_notebook_execution_manager import ModalNotebookExecutionManager  # Adapter for Modal
from .interactive_notebook_session_manager import InteractiveNotebookSessionManager  # Session type strategy

__all__ = [
    'ExcelAgent',
    'ModalSandboxClient',
    'JsonFileOracleManager',  # Renamed: Oracle from JSON files
    'MultiBackendGenerator',
    'VerlTokenizer',  # Renamed: Verl tokenizer adapter
    'PythonCodeExtractor',  # Language-specific
    'ASTTruncationStrategy',  # Algorithm-specific
    'FileSystemLoggingManager',  # Renamed: Logs to filesystem
    'ModalNotebookExecutionManager',  # Renamed: Executes via Modal
    'InteractiveNotebookSessionManager',  # Renamed: Interactive sessions
]
