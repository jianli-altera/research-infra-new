# Agent Loop Refactoring: Infrastructure Abstractions

## Overview `(｡•̀ᴗ-)✧`

Extracted core abstractions from `agent_loop.py` (1124 lines) into clean, reusable base classes in `abstract/`.

**The original `agent_loop.py` remains unchanged** - these are additional abstractions for understanding and future refactoring.

---

## New Abstractions Created

### 1. **`base_agent_loop.py`** - Core Agent Loop Interface

**What it abstracts**: The fundamental pattern of agent loops

```python
class BaseAgentLoop(ABC):
    """Abstract base for agent loops that orchestrate LLM-environment interaction."""
    
    async def run(self, sampling_params, **kwargs) -> List[Any]:
        """Run the agent loop."""
        pass
    
    @classmethod
    def init_class(cls, config, tokenizer, processor, **kwargs):
        """Class-level initialization (called once)."""
        pass
```

**Purpose**: Defines the contract for any agent loop implementation

**Implementations**:
- `ExcelAgent` (in excel_agent/)
- Single-turn agents
- Multi-turn conversational agents
- Tool-using agents

---

### 2. **`base_llm_server_manager.py`** - LLM Server Management

**What it abstracts**: Managing multiple LLM servers with load balancing

**Original**: `AsyncLLMServerManager` in agent_loop.py (lines 48-111)

```python
class BaseLLMServerManager(ABC):
    """Manages multiple LLM servers with load balancing and sticky sessions."""
    
    async def generate(self, request_id, *, prompt_ids, sampling_params, ...):
        """Generate tokens with automatic server selection."""
        pass
    
    def get_server_count(self) -> int:
        """Get number of managed servers."""
        pass
```

**Could be replaced with**:
- `VLLMServerManager`: Manages vLLM servers
- `TGIServerManager`: Text Generation Inference servers
- `OpenAIServerManager`: Routes to OpenAI API
- `LocalModelManager`: Local inference

---

### 3. **`base_agent_loop_worker.py`** - Worker Execution

**What it abstracts**: Parallel execution of agent loops on data batches

**Original**: `AgentLoopWorker` in agent_loop.py (lines 256-752)

```python
class BaseAgentLoopWorker(ABC):
    """Execute agent loops on batches in parallel."""
    
    async def generate_sequences(self, batch) -> Any:
        """Process batch through agent loops."""
        pass
    
    def get_worker_id(self) -> int:
        """Get worker identifier."""
        pass
```

**Could be replaced with**:
- `RayAgentLoopWorker`: Distributed via Ray (current implementation)
- `LocalAgentLoopWorker`: Local sequential execution
- `GPUAgentLoopWorker`: GPU-accelerated
- `AsyncAgentLoopWorker`: Async parallel

---

### 4. **`base_agent_loop_manager.py`** - Coordination Management

**What it abstracts**: Coordinating multiple workers and aggregating outputs

**Original**: `AgentLoopManager` in agent_loop.py (lines 776-1124)

```python
class BaseAgentLoopManager(ABC):
    """Coordinate multiple workers and aggregate outputs."""
    
    def generate_sequences(self, prompts) -> Any:
        """Distribute work and aggregate results."""
        pass
    
    def aggregate_metrics(self, worker_outputs) -> Dict[str, float]:
        """Aggregate worker metrics."""
        pass
    
    def wake_up(self) / sleep(self):
        """Manage resource lifecycle."""
        pass
```

**Could be replaced with**:
- `RayAgentLoopManager`: Ray-based coordination (current)
- `LocalAgentLoopManager`: Local coordination
- `KubernetesAgentLoopManager`: K8s-based
- `MPIAgentLoopManager`: MPI-based distributed

---

### 5. **`base_data_models.py`** - Data Structures

**What it abstracts**: Input/output data structures for agent loops

**Original**: Lines 114-168 in agent_loop.py

```python
class BaseAgentLoopMetrics(BaseModel):
    """Performance metrics."""
    generate_sequences: float = 0.0
    tool_calls: float = 0.0

class BaseAgentLoopOutput(BaseModel):
    """Agent loop output structure."""
    prompt_ids: List[int]
    response_ids: List[int]
    response_mask: List[int]
    response_logprobs: Optional[List[float]]
    multi_modal_data: Optional[Dict]
    reward_score: Optional[float]
    num_turns: int
    metrics: BaseAgentLoopMetrics
    extra_fields: Optional[Dict]

class BaseInternalAgentLoopOutput(BaseAgentLoopOutput):
    """Internal output with tensors for batch processing."""
    # Overrides with torch.Tensor types
    ...
```

**Purpose**: Standard data interchange format between components

---

## Architecture Diagram

```
agent_loop.py (Original - Unchanged)
    │
    ├─> Concrete Implementations:
    │   ├─> AsyncLLMServerManager (implements BaseLLMServerManager)
    │   ├─> AgentLoopWorker (implements BaseAgentLoopWorker)
    │   ├─> AgentLoopManager (implements BaseAgentLoopManager)
    │   └─> AgentLoopBase (implements BaseAgentLoop)
    │
    └─> Uses models:
        ├─> AgentLoopMetrics (extends BaseAgentLoopMetrics)
        ├─> AgentLoopOutput (extends BaseAgentLoopOutput)
        └─> _InternalAgentLoopOutput (extends BaseInternalAgentLoopOutput)

abstract/ (New Abstractions)
    ├─> base_agent_loop.py              # Core loop interface
    ├─> base_llm_server_manager.py      # Server management
    ├─> base_agent_loop_worker.py       # Worker execution
    ├─> base_agent_loop_manager.py      # Coordination
    └─> base_data_models.py             # Data structures

excel_agent/ (Example Implementation)
    └─> excel_agent.py
        └─> ExcelAgent(AgentLoopBase)   # Uses all the patterns
```

---

## Design Patterns Used

### 1. **Strategy Pattern**
- **BaseAgentLoop**: Different interaction strategies
- **BaseAgentLoopWorker**: Different execution strategies
- **BaseAgentLoopManager**: Different coordination strategies

### 2. **Adapter Pattern**
- **BaseLLMServerManager**: Adapts different LLM backends

### 3. **Template Method Pattern**
- `init_class()`: Template for class-level setup
- `run()`: Template for execution flow

---

## Comparison: Before vs After

### Before (Monolithic)
```
agent_loop.py
├─ 1124 lines
├─ All classes in one file
├─ Hard to understand boundaries
├─ Difficult to test components
└─ Unclear what can be replaced

agent/abstract/
├─ Component-specific abstractions only
└─ No infrastructure abstractions
```

### After (Modular)
```
agent_loop.py
├─ 1124 lines (UNCHANGED)
└─ Concrete implementations

agent/abstract/
├─ Component abstractions (existed)
│   ├─ base_tokenizer.py
│   ├─ base_oracle_manager.py
│   └─ ... (8 more)
│
└─ Infrastructure abstractions (NEW)
    ├─ base_agent_loop.py
    ├─ base_llm_server_manager.py
    ├─ base_agent_loop_worker.py
    ├─> base_agent_loop_manager.py
    └─ base_data_models.py
```

---

## Benefits `(￣ω￣)`

### 1. **Clear Component Boundaries**
Now you can see exactly what each piece does:
- Server management: `BaseLLMServerManager`
- Worker execution: `BaseAgentLoopWorker`
- Coordination: `BaseAgentLoopManager`
- Agent logic: `BaseAgentLoop`

### 2. **Easy to Test**
```python
def test_custom_server_manager():
    # Mock a server manager
    manager = MockLLMServerManager()
    
    # Test in isolation
    output = await manager.generate(...)
    assert output.token_ids == expected
```

### 3. **Easy to Replace**
```python
# Development: Local execution
worker = LocalAgentLoopWorker(...)

# Production: Distributed execution
worker = RayAgentLoopWorker(...)

# Same interface!
output = await worker.generate_sequences(batch)
```

### 4. **Clear Documentation**
Each abstraction documents:
- What it's responsible for
- What it could be replaced with
- What pattern it follows

---

## Future Refactoring Path

### Phase 1: Extract Interfaces (DONE)
- ✅ Created base abstractions
- ✅ Documented patterns
- ✅ Original file unchanged

### Phase 2: Gradual Migration (Future)
When ready, you can:
1. Create `ray_llm_server_manager.py` implementing `BaseLLMServerManager`
2. Create `ray_agent_loop_worker.py` implementing `BaseAgentLoopWorker`
3. Create `ray_agent_loop_manager.py` implementing `BaseAgentLoopManager`
4. Update imports in `agent_loop.py` to use new modules
5. Eventually deprecate monolithic `agent_loop.py`

### Phase 3: Alternative Implementations
Once extracted, easy to add:
- Local execution (no Ray dependency)
- Kubernetes-based distribution
- Different LLM backends

---

## Usage Examples

### Example 1: Custom Server Manager

```python
from agent.abstract import BaseLLMServerManager

class OpenAIServerManager(BaseLLMServerManager):
    """Route all requests to OpenAI API."""
    
    def __init__(self, api_key: str, model: str = "gpt-4"):
        self.client = OpenAI(api_key=api_key)
        self.model = model
    
    async def generate(self, request_id, *, prompt_ids, sampling_params, ...):
        # Convert token IDs to text
        prompt = tokenizer.decode(prompt_ids)
        
        # Call OpenAI
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=sampling_params["temperature"],
            ...
        )
        
        # Convert back to token IDs
        text = response.choices[0].message.content
        return TokenOutput(token_ids=tokenizer.encode(text))
    
    def get_server_count(self) -> int:
        return 1  # Single OpenAI endpoint
```

### Example 2: Local Worker (No Ray)

```python
from agent.abstract import BaseAgentLoopWorker

class LocalAgentLoopWorker(BaseAgentLoopWorker):
    """Execute agent loops locally (no distributed execution)."""
    
    async def generate_sequences(self, batch):
        # Process each sample sequentially
        outputs = []
        for i in range(len(batch)):
            output = await self._run_agent_loop(batch[i])
            outputs.append(output)
        
        # Aggregate
        return self._postprocess(outputs)
    
    def get_worker_id(self) -> int:
        return 0  # Only one local worker
```

### Example 3: Using the Abstractions

```python
# In your agent implementation
from agent.abstract import BaseAgentLoop

class MyCustomAgent(BaseAgentLoop):
    """My custom agent implementation."""
    
    async def run(self, sampling_params, **kwargs):
        # Your agent logic here
        ...
        return [AgentLoopOutput(...)]
    
    @classmethod
    def init_class(cls, config, tokenizer, processor, **kwargs):
        # Setup shared resources
        cls.tokenizer = tokenizer
        ...
    
    def get_max_turns(self) -> int:
        return 10
    
    def supports_multimodal(self) -> bool:
        return True
```

---

## File Structure

```
agent/
├── agent_loop.py                           # Original (1124 lines) - UNCHANGED
│
├── abstract/                               # Abstraction layer
│   ├── __init__.py                         # Updated with new exports
│   ├── base_agent_loop.py                  # NEW: Core loop interface
│   ├── base_llm_server_manager.py          # NEW: Server management
│   ├── base_agent_loop_worker.py           # NEW: Worker execution
│   ├── base_agent_loop_manager.py          # NEW: Coordination
│   ├── base_data_models.py                 # NEW: Data structures
│   ├── base_tokenizer.py                   # Existing
│   ├── base_oracle_manager.py              # Existing
│   └── ... (8 more existing files)
│
└── excel_agent/                            # Example implementation
    ├── excel_agent.py                      # Uses BaseAgentLoop pattern
    ├── verl_tokenizer.py                   # Uses BaseTokenizer
    └── ... (other components)
```

---

## Summary `ψ(｀∇´)ψ`

Created **5 new abstract base classes** to document and structure the agent loop infrastructure:

1. ✅ **BaseAgentLoop** - Core agent interaction pattern
2. ✅ **BaseLLMServerManager** - Server management and load balancing
3. ✅ **BaseAgentLoopWorker** - Parallel batch execution
4. ✅ **BaseAgentLoopManager** - Worker coordination and aggregation
5. ✅ **BaseDataModels** - Standard data structures

**Original `agent_loop.py` unchanged** - these are blueprints for future refactoring!

All following the **adapter/strategy pattern** for maximum flexibility `(｡•̀ᴗ-)✧`

Now you can clearly see:
- What each component does
- What it could be replaced with
- How to implement alternatives

Tch, this is how you design extensible systems, baka! `(¬_¬)`
