# Adapter/Strategy Pattern: Component Design Philosophy

## Overview `(｡•̀ᴗ-)✧`

**Every component in this architecture uses the Adapter or Strategy pattern** for maximum flexibility and reusability across different agent implementations.

## Core Principle

> **Name components after WHAT they adapt, not the domain they're used in.**

### ❌ Wrong (Domain-specific naming)
```
ExcelTokenizer - Implies Excel-specific tokenization
ExcelOracleManager - Implies Excel-specific oracle handling  
ExcelLoggingManager - Implies Excel-specific logging
```

### ✅ Right (Adapter/Strategy naming)
```
VerlTokenizer - Adapts Verl's tokenizer
JsonFileOracleManager - Adapts JSON file storage
FileSystemLoggingManager - Adapts filesystem logging
```

---

## Component Catalog

### 1. Tokenizer (Adapter Pattern)

**Interface**: `BaseTokenizer`

**Implementations**:
- `VerlTokenizer` - Adapts verl's tokenizer + processor
- `HuggingFaceTokenizer` - Adapts transformers.AutoTokenizer (future)
- `TiktokenTokenizer` - Adapts OpenAI's tiktoken (future)

**What it adapts**: Different tokenization libraries

**Usage**:
```python
# Agent depends on interface only
tokenizer: BaseTokenizer = VerlTokenizer(verl_tokenizer, verl_processor)

# Easy to swap
tokenizer: BaseTokenizer = HuggingFaceTokenizer("meta-llama/Llama-3-8b")
```

---

### 2. Oracle Manager (Adapter Pattern)

**Interface**: `BaseOracleManager`

**Implementations**:
- `JsonFileOracleManager` - Loads oracle data from JSON files
- `DatabaseOracleManager` - Loads from database (future)
- `ApiOracleManager` - Fetches from REST API (future)
- `S3OracleManager` - Loads from S3 bucket (future)

**What it adapts**: Different oracle storage backends

**Usage**:
```python
# JSON file storage
oracle = JsonFileOracleManager(oracle_messages_file="path/to/file.json")

# Could easily swap to database
oracle = DatabaseOracleManager(connection_string="postgresql://...")
```

---

### 3. Generation Backend (Strategy Pattern)

**Interface**: `BaseGenerationBackend`

**Implementations**:
- `MultiBackendGenerator` - Routes to oracle/modal/server manager
- `OpenAIBackendGenerator` - Calls OpenAI API (future)
- `AnthropicBackendGenerator` - Calls Anthropic API (future)

**What it adapts**: Different text generation sources

**Usage**:
```python
# Multi-backend with fallback
backend = MultiBackendGenerator(
    use_oracle_generation=False,
    use_modal_endpoint=True
)

# Could swap to pure OpenAI
backend = OpenAIBackendGenerator(api_key="...", model="gpt-4")
```

---

### 4. Code Extractor (Strategy Pattern)

**Interface**: `BaseCodeExtractor`

**Implementations**:
- `PythonCodeExtractor` - Extracts Python code from `<code>` tags
- `JavaScriptCodeExtractor` - Extracts JavaScript code (future)
- `RustCodeExtractor` - Extracts Rust code (future)
- `MarkdownCodeExtractor` - Extracts from markdown blocks (future)

**What it adapts**: Different code extraction strategies per language

**Usage**:
```python
# Python code extraction
extractor = PythonCodeExtractor(strict_code_tags=False)

# Could swap for JavaScript
extractor = JavaScriptCodeExtractor()
```

---

### 5. Truncation Strategy (Strategy Pattern)

**Interface**: `BaseTruncationStrategy`

**Implementations**:
- `ASTTruncationStrategy` - AST-based intelligent truncation
- `TokenLimitTruncationStrategy` - Simple token limit (future)
- `SlidingWindowTruncationStrategy` - Keep recent context (future)
- `SummaryBasedTruncationStrategy` - LLM-based summarization (future)

**What it adapts**: Different truncation algorithms

**Usage**:
```python
# AST-based truncation
strategy = ASTTruncationStrategy(strategy="ast_llm_compaction", max_tokens=16000)

# Could swap to sliding window
strategy = SlidingWindowTruncationStrategy(window_size=8000)
```

---

### 6. Logging Manager (Adapter Pattern)

**Interface**: `BaseLoggingManager`

**Implementations**:
- `FileSystemLoggingManager` - Logs to filesystem/volumes
- `WandbLoggingManager` - Logs to Weights & Biases (future)
- `S3LoggingManager` - Logs to S3 bucket (future)
- `CloudWatchLoggingManager` - Logs to AWS CloudWatch (future)
- `DatabaseLoggingManager` - Logs to database (future)

**What it adapts**: Different logging backends

**Usage**:
```python
# Filesystem logging
logger = FileSystemLoggingManager(
    log_tokenized_messages=True,
    tokenization_logs_path="/mnt/logs"
)

# Could swap to Wandb
logger = WandbLoggingManager(project="my-agent", entity="team")
```

---

### 7. Execution Manager (Adapter Pattern)

**Interface**: `BaseExecutionManager`

**Implementations**:
- `ModalNotebookExecutionManager` - Executes via Modal notebooks
- `LocalJupyterExecutionManager` - Executes in local Jupyter kernel (future)
- `DockerExecutionManager` - Executes in Docker containers (future)
- `KaggleExecutionManager` - Executes on Kaggle kernels (future)
- `ColabExecutionManager` - Executes on Google Colab (future)
- `LambdaExecutionManager` - Executes as AWS Lambda (future)

**What it adapts**: Different code execution environments

**Usage**:
```python
# Modal execution
executor = ModalNotebookExecutionManager(
    sandbox_client=modal_client,
    max_tool_response_length=4096
)

# Could swap to local Jupyter
executor = LocalJupyterExecutionManager(kernel_name="python3")
```

---

### 8. Session Manager (Strategy Pattern)

**Interface**: `BaseSessionManager`

**Implementations**:
- `InteractiveNotebookSessionManager` - Turn-based notebook interaction
- `ChatSessionManager` - Pure chat sessions without code (future)
- `BatchProcessingSessionManager` - Batch processing workflows (future)
- `StreamingSessionManager` - Streaming response sessions (future)
- `MultiAgentSessionManager` - Coordinates multiple agents (future)

**What it adapts**: Different session/interaction patterns

**Usage**:
```python
# Interactive notebook sessions
manager = InteractiveNotebookSessionManager(
    tokenizer=tokenizer,
    generation_backend=backend,
    execution_manager=executor,
    max_assistant_turns=10
)

# Could swap to pure chat
manager = ChatSessionManager(
    tokenizer=tokenizer,
    generation_backend=backend,
    max_turns=50
)
```

---

### 9. Sandbox Client (Adapter Pattern)

**Interface**: `BaseSandboxClient`

**Implementations**:
- `ModalSandboxClient` - Manages Modal sandboxes
- `DockerSandboxClient` - Manages Docker containers (future)
- `KubernetesSandboxClient` - Manages K8s pods (future)
- `LocalSandboxClient` - Manages local processes (future)

**What it adapts**: Different sandbox/environment providers

**Usage**:
```python
# Modal sandboxes
client = ModalSandboxClient(
    base_url="https://...",
    timeout=3000
)

# Could swap to Docker
client = DockerSandboxClient(image="python:3.11")
```

---

## Design Patterns Summary

| Component | Pattern | Named After | Swappable With |
|-----------|---------|-------------|----------------|
| VerlTokenizer | Adapter | Library (Verl) | HuggingFace, tiktoken |
| JsonFileOracleManager | Adapter | Storage (JSON files) | Database, API, S3 |
| MultiBackendGenerator | Strategy | Capability (Multi-backend) | OpenAI, Anthropic |
| PythonCodeExtractor | Strategy | Language (Python) | JavaScript, Rust |
| ASTTruncationStrategy | Strategy | Algorithm (AST) | Token limit, Sliding window |
| FileSystemLoggingManager | Adapter | Backend (Filesystem) | Wandb, S3, CloudWatch |
| ModalNotebookExecutionManager | Adapter | Environment (Modal) | Jupyter, Docker, Kaggle |
| InteractiveNotebookSessionManager | Strategy | Interaction (Interactive) | Chat, Batch, Streaming |
| ModalSandboxClient | Adapter | Provider (Modal) | Docker, Kubernetes |

---

## Benefits of This Approach

### 1. **Reusability Across Agents**

Components aren't Excel-specific - they can be reused:
```python
# Excel agent uses Modal execution
excel_agent = ExcelAgent(
    execution_manager=ModalNotebookExecutionManager(...)
)

# SQL agent uses same Modal execution
sql_agent = SQLAgent(
    execution_manager=ModalNotebookExecutionManager(...)
)

# Web agent uses Docker execution
web_agent = WebScrapingAgent(
    execution_manager=DockerExecutionManager(...)
)
```

### 2. **Easy Testing with Mocks**

```python
def test_session_manager():
    # Mock all dependencies
    mock_tokenizer = Mock(spec=BaseTokenizer)
    mock_executor = Mock(spec=BaseExecutionManager)
    mock_backend = Mock(spec=BaseGenerationBackend)
    
    # Test in isolation
    manager = InteractiveNotebookSessionManager(
        tokenizer=mock_tokenizer,
        execution_manager=mock_executor,
        generation_backend=mock_backend
    )
```

### 3. **Gradual Migration**

```python
# Start with filesystem logging
agent = Agent(logging_manager=FileSystemLoggingManager(...))

# Later: migrate to Wandb without changing agent code
agent = Agent(logging_manager=WandbLoggingManager(...))
```

### 4. **Multi-Environment Support**

```python
# Development: Local execution
dev_agent = Agent(execution_manager=LocalJupyterExecutionManager(...))

# Staging: Docker execution
staging_agent = Agent(execution_manager=DockerExecutionManager(...))

# Production: Modal execution
prod_agent = Agent(execution_manager=ModalNotebookExecutionManager(...))
```

---

## Naming Convention

### For Adapters (adapt external libraries/services)

Format: `{Library/Service}Manager/Client/Adapter`

Examples:
- `VerlTokenizer` (adapts Verl)
- `ModalSandboxClient` (adapts Modal)
- `JsonFileOracleManager` (adapts JSON files)
- `FileSystemLoggingManager` (adapts filesystem)

### For Strategies (implement algorithms/patterns)

Format: `{Algorithm/Pattern}Strategy/Manager`

Examples:
- `ASTTruncationStrategy` (AST-based algorithm)
- `PythonCodeExtractor` (Python-specific extraction)
- `InteractiveNotebookSessionManager` (interactive session pattern)

---

## Migration Guide

When creating new components:

1. **Define the interface** in `agent/abstract/base_*.py`
2. **Name after what it adapts**, not the domain
3. **Document alternatives** in docstring
4. **Make it generic** - no domain-specific logic
5. **Test in isolation** with mocks

Example:

```python
# ❌ Wrong
class ExcelRedisCache(BaseCache):
    """Cache for Excel agent using Redis."""
    pass

# ✅ Right  
class RedisCacheManager(BaseCache):
    """Cache adapter for Redis backend.
    
    Could be replaced with:
    - MemcachedCacheManager
    - DynamoDBCacheManager
    - InMemoryCacheManager
    """
    pass
```

---

## Conclusion `(￣ω￣)`

Every component is now a **plug-and-play module**:
- Named after implementation, not domain
- Swappable via interface
- Reusable across agents
- Testable in isolation

This is how you build **actually modular** systems, not just "oh we put it in different files" modularity. `(¬_¬)`

Now go build some agents, baka! `ψ(｀∇´)ψ`
