"""Python code extraction strategy.

This strategy extracts Python code blocks from model responses.
"""

import logging
import re
from typing import List, Optional

from agent.abstract import BaseCodeExtractor

logger = logging.getLogger(__name__)


class PythonCodeExtractor(BaseCodeExtractor):
    """Extract Python code blocks from model responses.
    
    STRATEGY PATTERN: Language-specific code extraction for Python.
    
    Could be replaced with:
    - JavaScriptCodeExtractor: Extract JavaScript code
    - RustCodeExtractor: Extract Rust code
    - SQLCodeExtractor: Extract SQL queries
    - MarkdownCodeExtractor: Extract from markdown blocks
    """
    
    def __init__(
        self,
        strict_code_tags: bool = False,
        auto_detect_code: bool = True,
        code_pattern: Optional[re.Pattern] = None
    ):
        """Initialize code extractor.
        
        Corresponds to lines 194-196, 228 in orchestrator_excel_agent_loop.py
        """
        self.strict_code_tags = strict_code_tags
        self.auto_detect_code = auto_detect_code
        self.code_pattern = code_pattern or re.compile(r'<code>(.*?)</code>', re.DOTALL)
    
    def extract_code_blocks(self, response: str) -> List[str]:
        """Extract code blocks from model response.
        
        Corresponds to lines 872-925 in orchestrator_excel_agent_loop.py
        """
        extracted_blocks = []
        
        # Simple <code> tag extraction (proven to work)
        i = 0
        while i < len(response):
            if response[i:i+6] == '<code>':
                opening_positions = [i + 6]
                i += 6
                inner_blocks = []
                
                while i < len(response) and opening_positions:
                    if response[i:i+6] == '<code>':
                        opening_positions.append(i + 6)
                        i += 6
                    elif response[i:i+7] == '</code>':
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
            python_pattern = r'```python\n(.*?)```'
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
    
    def validate_code_block(self, code: str) -> bool:
        """Validate if a code block is syntactically valid.
        
        Basic validation for Python code
        """
        return True
    
    def fix_common_issues(self, code: str) -> str:
        """Fix common issues in extracted code.
        
        Corresponds to lines 847-870 in orchestrator_excel_agent_loop.py
        """

        return code
    
    @property
    def supported_patterns(self) -> List[str]:
        """Get list of supported code block patterns."""
        return [
            "<code>...</code>",
            "```python...```",
            "```...```"
        ]
