# Production vs Training: What to Mock `(｡•̀ᴗ-)✧`

## Overview

The Excel agent has **two modes**:
1. **Training Mode** - For RL/PPO training (needs verl)
2. **Production Mode** - For actual Excel automation (NO verl needed)

---

## 🔴 Training-Specific Components (SAFE TO MOCK)

### 1. **VERL Base Classes**

```python
# ❌ ONLY FOR TRAINING
from verl.experimental.agent_loop.agent_loop import AgentLoopBase, AgentLoopOutput, register

class ExcelAgent(AgentLoopBase):  # ← Training integration
    pass
```

**Why needed in training:**
- `AgentLoopBase` - Integrates with verl's training loop
- `AgentLoopOutput` - Returns training-specific data
- `register` - Registers agent in verl's registry

**For production:** 
- Just use a regular class, no base class needed
- Return simple `ExcelTaskResult` instead

---

### 2. **Training-Specific Output Fields**

```python
class AgentLoopOutput(BaseModel):
    # ❌ TRAINING ONLY - PPO needs these
    response_mask: List[int]        # 1=LLM tokens, 0=tool tokens
    response_logprobs: List[float]  # Log probs for PPO gradients
    reward_score: float             # RL reward
    
    # ✅ PRODUCTION NEEDS - Actual results
    prompt_ids: List[int]           # For context tracking
    response_ids: List[int]         # Generated tokens
    extra_fields: Dict              # Conversation, metadata
```

**Why needed in training:**
- PPO needs `response_mask` to know which tokens to optimize
- PPO needs `response_logprobs` for gradient computation
- RL needs `reward_score` for policy updates

**For production:**
- You just care about: Did it work? Where's the file?

---

### 3. **VERL Utilities**

```python
# ❌ TRAINING ONLY
from verl.utils.profiler import simple_timer
from verl.utils.rollout_trace import rollout_trace_op

@rollout_trace_op  # Training profiling
async def run(self, ...):
    with simple_timer("generate_sequences", metrics):  # Training metrics
        ...
```

**Why needed in training:**
- Performance profiling for optimization
- Distributed training coordination

**For production:**
- Use regular `time.time()` or `logging`

---

### 4. **Server Manager (Distributed LLM)**

```python
# ❌ TRAINING ONLY
class ExcelAgent:
    def __init__(self, trainer_config, server_manager, ...):
        self.server_manager = server_manager  # VERL's distributed servers
    
    async def generate(self):
        output = await self.server_manager.generate(...)  # Multiple GPU servers
```

**Why needed in training:**
- Distributes LLM inference across multiple GPUs
- Load balancing for training efficiency
- Batched generation

**For production:**
- Just call OpenAI/Anthropic API directly
- Or use a single vLLM server

---

### 5. **Tokenizer/Processor (verl-specific)**

```python
# ❌ TRAINING ONLY - verl's tokenizer wrapper
from verl.experimental.agent_loop.agent_loop import AgentLoopBase

class ExcelAgent(AgentLoopBase):
    def __init__(self, trainer_config, server_manager, tokenizer, processor, ...):
        self.tokenizer = tokenizer    # verl's tokenizer
        self.processor = processor    # verl's processor (multimodal)
```

**Why needed in training:**
- verl has special tokenization for multi-modal training
- Consistent tokenization across distributed training

**For production:**
- Use HuggingFace tokenizer directly: `AutoTokenizer.from_pretrained(...)`
- Or let the API handle tokenization (OpenAI/Anthropic)

---

## 🟢 Core Components (MUST KEEP)

### 1. **LLM Generation** ✅

```python
# Production: Direct API calls
from openai import AsyncOpenAI
client = AsyncOpenAI(api_key="...")

response = await client.chat.completions.create(
    model="gpt-4",
    messages=conversation_messages
)
```

**OR use your own vLLM server:**
```python
import httpx
response = await httpx.post(
    "http://your-vllm-server/v1/chat/completions",
    json={"model": "...", "messages": [...]}
)
```

---

### 2. **Code Extraction** ✅

```python
from agent.excel_agent import PythonCodeExtractor

extractor = PythonCodeExtractor()
code_blocks = extractor.extract_code(llm_response)
# Returns: ["import pandas as pd\n...", "df.to_excel(...)"]
```

**Why needed:**
- Extract Python code from LLM responses
- Works with `<code>` tags or ```python blocks

---

### 3. **Code Execution (Sandbox)** ✅

```python
from agent.excel_agent import ModalSandboxClient

sandbox = ModalSandboxClient(
    base_url="https://your-modal-app",
    timeout=3000
)

# Initialize
sandbox_id, first_cell, output = await sandbox.initialize_sandbox(
    instance_id="task_001",
    run_id="run_abc",
    notebook_id="prod",
    dataset_name="production_tasks"
)

# Execute code
result = await sandbox.execute_code(
    instance_id="task_001",
    run_id="run_abc",
    notebook_id="prod",
    code="import pandas as pd\n..."
)

# Get Excel file
file_path, metadata = await sandbox.terminate_sandbox(
    instance_id="task_001",
    run_id="run_abc"
)
```

**Why needed:**
- Executes Python code safely in isolated environment
- Manages Excel file generation

---

### 4. **Session/Conversation Management** ✅

```python
# Track turns, manage conversation state
conversation_messages = [
    {"role": "system", "content": "You are an Excel assistant..."},
    {"role": "user", "content": "Create a sales report"},
    {"role": "assistant", "content": "<code>import pandas...</code>"},
    {"role": "user", "content": "Execution result: ..."}
]

# Stop after max turns
max_assistant_turns = 25
if assistant_turns >= max_assistant_turns:
    break
```

**Why needed:**
- Prevent infinite loops
- Track conversation history

---

### 5. **Logging (Optional but recommended)** ✅

```python
from agent.excel_agent import FileSystemLoggingManager

logger = FileSystemLoggingManager(
    log_dir="/var/log/excel_agent",
    enabled=True
)

logger.log_task_start(instance_id, task_description)
logger.log_task_complete(instance_id, success=True, excel_file_path=...)
```

**Why needed:**
- Audit trail
- Debugging production issues

---

## 📊 Comparison Table

| Component | Training | Production | Can Mock? |
|-----------|----------|------------|-----------|
| `AgentLoopBase` | ✅ Required | ❌ Not needed | ✅ YES |
| `AgentLoopOutput` | ✅ Required | ❌ Not needed | ✅ YES |
| `response_mask` | ✅ PPO needs | ❌ Not needed | ✅ YES |
| `response_logprobs` | ✅ PPO needs | ❌ Not needed | ✅ YES |
| `reward_score` | ✅ RL needs | ❌ Not needed | ✅ YES |
| `server_manager` | ✅ Distributed | ❌ Not needed | ✅ YES (use APIs) |
| `verl tokenizer` | ✅ Special | ❌ Not needed | ✅ YES (use HF) |
| `rollout_trace_op` | ✅ Profiling | ❌ Not needed | ✅ YES |
| **LLM generation** | ✅ Required | ✅ **Required** | ❌ NO |
| **Code extraction** | ✅ Required | ✅ **Required** | ❌ NO |
| **Code execution** | ✅ Required | ✅ **Required** | ❌ NO |
| **Sandbox client** | ✅ Required | ✅ **Required** | ❌ NO |
| **Conversation mgmt** | ✅ Required | ✅ **Required** | ❌ NO |

---

## 🎯 Quick Start: Production Agent

See `production_excel_agent.py` for a complete implementation:

```python
from agent.excel_agent import ProductionExcelAgent

# Initialize (no verl!)
agent = ProductionExcelAgent(
    llm_api_key="sk-...",
    llm_model="gpt-4",
    llm_provider="openai",  # or "anthropic"
    modal_base_url="https://your-modal-app"
)

# Run task
result = await agent.run_task(
    task_description="Create a sales report with charts",
    instance_id="report_001"
)

# Check result
if result.success:
    print(f"Excel file: {result.excel_file_path}")
else:
    print(f"Error: {result.error}")
```

**No verl, no training infrastructure, just pure Excel automation!** `(￣ω￣)`

---

## 🔄 Migration Path

### From Training to Production:

1. **Replace inheritance:**
   ```python
   # Before (training)
   class ExcelAgent(AgentLoopBase):
       pass
   
   # After (production)
   class ProductionExcelAgent:
       pass
   ```

2. **Replace output:**
   ```python
   # Before (training)
   return [AgentLoopOutput(
       prompt_ids=...,
       response_ids=...,
       response_mask=...,      # Training artifact
       response_logprobs=...,  # Training artifact
       ...
   )]
   
   # After (production)
   return ExcelTaskResult(
       success=True,
       excel_file_path="gs://...",
       conversation_messages=[...]
   )
   ```

3. **Replace LLM:**
   ```python
   # Before (training)
   output = await self.server_manager.generate(...)
   
   # After (production)
   from openai import AsyncOpenAI
   client = AsyncOpenAI(api_key="...")
   response = await client.chat.completions.create(...)
   ```

4. **Keep the good stuff:**
   - ModalSandboxClient ✅
   - PythonCodeExtractor ✅
   - Conversation management ✅

---

## 💡 Pro Tips

### 1. **You DON'T need verl's tokenizer for production**

```python
# Training needs exact token counts for PPO
from verl.tokenizer import VerlTokenizer
tokenizer = VerlTokenizer(...)

# Production just needs approximate length tracking
from transformers import AutoTokenizer
tokenizer = AutoTokenizer.from_pretrained("gpt2")  # Any tokenizer works
```

### 2. **Context window management**

Even in production, you need truncation for long conversations:

```python
from agent.excel_agent import ASTTruncationStrategy

if len(conversation_messages) > 50:  # Too long
    truncated = truncation_strategy.truncate(conversation_messages)
```

### 3. **Minimal dependencies**

Production agent only needs:
- `httpx` - API calls
- `pydantic` - Data validation
- `openai` or `anthropic` - LLM client (pick one)

**NO torch, NO ray, NO verl!** `(｡•̀ᴗ-)✧`

---

## 🚨 Common Mistakes

### ❌ Mistake 1: Keeping training artifacts

```python
# DON'T do this in production
result = {
    "response_mask": [1, 1, 1, 0, 0],  # Who cares in prod?
    "response_logprobs": [0.5, 0.3...], # PPO isn't running!
}
```

### ❌ Mistake 2: Using server_manager

```python
# DON'T do this in production
output = await self.server_manager.generate(...)  # Needs verl!

# DO this instead
response = await openai_client.chat.completions.create(...)
```

### ❌ Mistake 3: Complex tokenization

```python
# DON'T overcomplicate in production
from verl.tokenizer import VerlTokenizer  # Overkill!

# DO use simple tokenization
from transformers import AutoTokenizer  # Good enough
```

---

## ✅ Summary

**Mock/Remove for Production:**
- ❌ `AgentLoopBase`, `AgentLoopOutput`, `register`
- ❌ `response_mask`, `response_logprobs`, `reward_score`
- ❌ `server_manager` (distributed LLM servers)
- ❌ `verl` tokenizer/processor
- ❌ `rollout_trace_op`, training metrics

**Keep for Production:**
- ✅ LLM generation (via OpenAI/Anthropic APIs)
- ✅ Code extraction
- ✅ Code execution (Modal sandbox)
- ✅ Conversation management
- ✅ Logging

**The refactored structure makes this easy because components are modular!** `ψ(｀∇´)ψ`

---

See `production_excel_agent.py` for a complete working example that runs WITHOUT verl!
