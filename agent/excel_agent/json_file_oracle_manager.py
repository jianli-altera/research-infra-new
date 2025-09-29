"""JSON file-based oracle manager implementation.

This adapter loads oracle/ground-truth data from JSON files on the filesystem.
"""

import logging
import os
import re
from functools import lru_cache
from typing import Any, Dict, List, Optional

from agent.abstract import BaseOracleManager

logger = logging.getLogger(__name__)


class JsonFileOracleManager(BaseOracleManager):
    """Manages oracle/ground-truth data from JSON files.
    
    ADAPTER PATTERN: Adapts JSON file storage to BaseOracleManager interface.
    
    Design:
    -------
    This implementation loads oracle messages from JSON files stored on disk.
    It supports both single-file and directory-based configurations.
    
    Could be replaced with:
    - DatabaseOracleManager: Loads from PostgreSQL/MongoDB
    - ApiOracleManager: Fetches from REST API
    - S3OracleManager: Loads from S3 bucket
    
    Usage:
    ------
    ```python
    # Single file mode
    oracle = JsonFileOracleManager(oracle_messages_file="path/to/file.json")
    
    # Directory mode (finds files by instance_id)
    oracle = JsonFileOracleManager(oracle_messages_dir="path/to/dir/")
    oracle.load_oracle_messages("instance_123")
    ```
    
    Corresponds to lines 254-263, 319-420, 422-503, 646-755, 757-845
    in orchestrator_excel_agent_loop.py
    """
    
    def __init__(
        self,
        oracle_messages_file: Optional[str] = None,
        oracle_messages_dir: Optional[str] = None
    ):
        """Initialize JSON file oracle manager.
        
        Args:
            oracle_messages_file: Path to single oracle JSON file
            oracle_messages_dir: Directory containing oracle JSON files
                                 (will search by instance_id)
        """
        self.oracle_messages_file = oracle_messages_file
        self.oracle_messages_dir = oracle_messages_dir
        self.oracle_messages = None
        self.oracle_assistant_index = 0
        self.oracle_user_index = 0
        self._loaded_oracle_instance_id = None
        self._last_loaded_oracle_file = None
    
    def load_oracle_messages(self, instance_id: str) -> None:
        """Load oracle messages for a specific instance from JSON file.
        
        Corresponds to lines 422-503 in orchestrator_excel_agent_loop.py
        
        Args:
            instance_id: Instance identifier to load oracle data for
            
        Raises:
            FileNotFoundError: If oracle file cannot be found
        """
        # Check if already loaded
        if self._loaded_oracle_instance_id == instance_id and self.oracle_messages:
            logger.info(f"✅ Oracle already loaded for {instance_id}")
            return
        
        # Find the oracle file
        selected_file = None
        if self.oracle_messages_dir:
            logger.info(f"🔍 Searching for oracle file in directory: {self.oracle_messages_dir}")
            selected_file = self._find_oracle_file(self.oracle_messages_dir, instance_id)
            if selected_file:
                logger.info(f"✅ Found oracle file in directory: {selected_file}")
        
        if not selected_file and self.oracle_messages_file and os.path.isfile(self.oracle_messages_file):
            selected_file = self.oracle_messages_file
            logger.info(f"📄 Using configured oracle file: {selected_file}")
        
        if not selected_file:
            raise FileNotFoundError(
                f"Oracle file not found for instance {instance_id}. "
                f"Searched directory: {self.oracle_messages_dir}, "
                f"Configured file: {self.oracle_messages_file}"
            )
        
        # Load the file
        try:
            logger.info(f"📥 Loading oracle file: {selected_file}")
            with open(selected_file, 'r', encoding='utf-8') as f:
                import json
                data = json.load(f)
                self.oracle_messages = data.get("messages", [])
                self.oracle_assistant_index = 0
                self.oracle_user_index = 0
                self._loaded_oracle_instance_id = instance_id
                self._last_loaded_oracle_file = selected_file
                
                # Log breakdown
                assistant_msgs = [msg for msg in self.oracle_messages if msg.get("role") == "assistant"]
                user_msgs = [msg for msg in self.oracle_messages if msg.get("role") == "user"]
                
                logger.info(f"✅ Loaded oracle for {instance_id}")
                logger.info(f"   Total: {len(self.oracle_messages)}, Assistant: {len(assistant_msgs)}, User: {len(user_msgs)}")
                
        except Exception as e:
            logger.error(f"❌ Failed to load oracle file {selected_file}: {e}")
            raise
    
    @staticmethod
    @lru_cache(maxsize=2048)
    def _find_oracle_file(oracle_dir: str, instance_id: str) -> Optional[str]:
        """Find oracle JSON file for a given instance_id.
        
        Corresponds to lines 341-420 in orchestrator_excel_agent_loop.py
        
        Args:
            oracle_dir: Base directory to search
            instance_id: Instance identifier
            
        Returns:
            Path to oracle file or None if not found
        """
        if not oracle_dir or not os.path.isdir(oracle_dir) or not instance_id:
            return None
        
        logger.info(f"🔍 Looking for oracle file for instance: {instance_id}")
        
        # Try expected path structure first
        expected_dir = os.path.join(oracle_dir, instance_id, "ipynbs_subleader")
        if os.path.isdir(expected_dir):
            try:
                files = os.listdir(expected_dir)
                sweb_files = [
                    os.path.join(expected_dir, f)
                    for f in files
                    if re.match(r"^SWEB_.*_main_messages\.json$", f)
                ]
                if sweb_files:
                    return sorted(sweb_files)[0]
            except Exception as e:
                logger.error(f"❌ Error reading directory {expected_dir}: {e}")
        
        # Fallback: recursive search
        logger.info(f"Falling back to recursive search...")
        try:
            for root, dirs, files in os.walk(oracle_dir):
                if instance_id in root:
                    for fname in files:
                        if re.match(r"^SWEB_.*_main_messages\.json$", fname):
                            full_path = os.path.join(root, fname)
                            if "ipynbs_subleader" in root:
                                logger.info(f"✅ Found oracle file: {full_path}")
                                return full_path
        except Exception as e:
            logger.error(f"❌ Error during recursive search: {e}")
        
        logger.warning(f"⚠️ No oracle file found for {instance_id}")
        return None
    
    def get_next_assistant_message(self) -> Optional[Dict[str, Any]]:
        """Get the next assistant message from oracle data.
        
        Used by generation backends for replaying oracle responses.
        Corresponds to lines 646-722 in orchestrator_excel_agent_loop.py
        
        Returns:
            Next assistant message dict or None if exhausted
        """
        if not self.oracle_messages:
            return None
        
        assistant_messages = [msg for msg in self.oracle_messages if msg.get("role") == "assistant"]
        
        if self.oracle_assistant_index >= len(assistant_messages):
            return None
        
        msg = assistant_messages[self.oracle_assistant_index]
        self.oracle_assistant_index += 1
        return msg
    
    def get_next_user_message(self) -> Optional[str]:
        """Get the next user message from oracle data.
        
        Used for fake execution results in oracle mode.
        Corresponds to lines 724-755 in orchestrator_excel_agent_loop.py
        
        Returns:
            User message content or None if exhausted
        """
        if not self.oracle_messages:
            return None
        
        user_messages = [msg for msg in self.oracle_messages if msg.get("role") == "user"]
        
        if self.oracle_user_index >= len(user_messages):
            return None
        
        msg = user_messages[self.oracle_user_index]
        self.oracle_user_index += 1
        
        # Extract content
        content = msg.get("content", "")
        if isinstance(content, list):
            text_content = ""
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text":
                    text_content += item.get("text", "")
                elif isinstance(item, str):
                    text_content += item
            content = text_content
        
        return content
    
    def extract_solution(self) -> str:
        """Extract solution/ground-truth from oracle data.
        
        Looks for solution.patch file or extracts from messages.
        Corresponds to lines 757-845 in orchestrator_excel_agent_loop.py
        
        Returns:
            Solution patch content
        """
        # Try to find solution.patch file first
        if self._last_loaded_oracle_file and self._loaded_oracle_instance_id:
            instance_id = self._loaded_oracle_instance_id
            possible_paths = []
            
            if self.oracle_messages_dir:
                base_dir = self.oracle_messages_dir
                possible_paths.extend([
                    os.path.join(base_dir, "noninteractive_results_swe_gym_train_rest", instance_id, "solution.patch"),
                    os.path.join(base_dir, instance_id, "solution.patch"),
                ])
                
                # Same directory as oracle file
                oracle_dir = os.path.dirname(self._last_loaded_oracle_file)
                if "ipynbs_subleader" in oracle_dir:
                    instance_dir = os.path.dirname(oracle_dir)
                    possible_paths.append(os.path.join(instance_dir, "solution.patch"))
            
            # Try each path
            for patch_path in possible_paths:
                if os.path.exists(patch_path):
                    try:
                        with open(patch_path, 'r', encoding='utf-8') as f:
                            return f.read()
                    except Exception as e:
                        logger.error(f"❌ Error reading {patch_path}: {e}")
        
        # Fallback: extract from oracle messages
        if not self.oracle_messages:
            return "No oracle messages loaded"
        
        for message in self.oracle_messages:
            if message.get("role") == "assistant":
                content = message.get("content", "")
                if isinstance(content, list):
                    content = "".join(
                        item.get("text", "") if isinstance(item, dict) else str(item)
                        for item in content
                    )
                
                if content and ("diff --git" in content or "\n@@" in content):
                    return content
        
        return "No solution patch found"
    
    @property
    def is_loaded(self) -> bool:
        """Check if oracle data is loaded."""
        return self.oracle_messages is not None
    
    @property
    def message_count(self) -> int:
        """Get total number of oracle messages."""
        return len(self.oracle_messages) if self.oracle_messages else 0
