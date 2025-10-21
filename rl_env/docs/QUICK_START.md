# RL_ENV Quick Start Guide

> **Last Updated**: 2025-10-20
> **Version**: 1.0
> **Estimated Time**: 10 minutes

## Table of Contents

1. [Installation](#installation)
2. [5-Minute Tutorial](#5-minute-tutorial)
3. [Common Workflows](#common-workflows)
4. [Examples](#examples)
5. [Troubleshooting](#troubleshooting)

---

## Installation

### Prerequisites

- Python 3.12+
- Modal account (for orchestrator environment)
- Access to internal Modal services

### Install Package

```bash
# From repository root
cd research-infra
pip install -e rl_env
```

### Verify Installation

```python
python -c "from rl_env.envs.sheet_env import SpreadsheetEnv; print('✅ Installation successful')"
```

---

## 5-Minute Tutorial

### Step 1: Import and Initialize

```python
import asyncio
from rl_env.envs.sheet_env import SpreadsheetEnv

async def main():
    # Load task from benchmark service
    env, task_def = await SpreadsheetEnv.from_task("Task_3")

    print(f"Task: {task_def['user_query']}")
    print(f"Initial file: {task_def['initial_file']}")

    return env, task_def

env, task_def = asyncio.run(main())
```

**Output**:
```
Task: Calculate monthly sales totals
Initial file: gs://bucket/tasks/task_003/input.xlsx
```

---

### Step 2: Setup Session

```python
async def setup_session(env):
    print("Setting up session...")
    success = await env.setup(timeout_seconds=120)

    if not success:
        raise RuntimeError("Session setup failed")

    print("✅ Session ready!")
    return success

asyncio.run(setup_session(env))
```

**What happens**:
1. Creates Excel VM session
2. Uploads initial file
3. Waits for VM to be ready (polls every 5s with exponential backoff)
4. Returns True when `status=="active"` and `is_alive==True`

---

### Step 3: Execute Code

```python
async def execute_solution(env):
    code = """
    async function execute() {
        const sheet = context.workbook.worksheets.getActiveWorksheet();
        const range = sheet.getRange("A1:C10");
        const values = await range.load("values");

        // Calculate sum
        let total = 0;
        for (let row of values.values) {
            total += row[2] || 0;  // Sum column C
        }

        // Write result
        const resultRange = sheet.getRange("D1");
        resultRange.values = [[total]];

        console.log(`Total: ${total}`);
        return `Successfully calculated total: ${total}`;
    }
    """

    result = await env.execute_code(
        code=code,
        description="Calculating sales totals"
    )

    print(f"Status: {result['content']['status']}")
    print(f"Logs: {result['content']['logs']}")
    print(f"Details: {result['content']['details']}")

    return result

asyncio.run(execute_solution(env))
```

**Output**:
```
Status: success
Logs: Total: 15000
Details: Successfully calculated total: 15000
```

---

### Step 4: Get Output and Verify

```python
async def verify_solution(env):
    # Get latest output
    checkpoint_id = env.tool_call_sequence[-1]
    output_bytes = await env.get_checkpoint(checkpoint_id)

    # Verify against golden file
    verification = await env.verify_with_bytes(
        task_id="Task_3",
        file_bytes=output_bytes,
        summarize=True
    )

    print(f"✅ Verification complete")
    print(f"Score: {verification['score']:.1f}/10.0")
    print(f"Type: {verification['verification_type']}")

    if verification.get('reasoning'):
        print(f"Reasoning: {verification['reasoning']}")

    return verification

asyncio.run(verify_solution(env))
```

**Output**:
```
✅ Verification complete
Score: 9.5/10.0
Type: accuracy
Reasoning: 95% of cells match expected values. Minor formatting difference in header row.
```

---

### Step 5: Cleanup

```python
async def cleanup(env):
    await env.teardown()
    print("✅ Session cleaned up")

asyncio.run(cleanup(env))
```

---

### Complete Example

```python
import asyncio
from rl_env.envs.sheet_env import SpreadsheetEnv

async def run_complete_workflow():
    # 1. Initialize
    env, task_def = await SpreadsheetEnv.from_task("Task_3")

    try:
        # 2. Setup
        success = await env.setup(timeout_seconds=120)
        if not success:
            raise RuntimeError("Setup failed")

        # 3. Execute
        code = """
        async function execute() {
            const sheet = context.workbook.worksheets.getActiveWorksheet();
            sheet.getRange("A1").values = [["Hello, World!"]];
            return "Success";
        }
        """
        result = await env.execute_code(code)

        # 4. Verify
        checkpoint_id = env.tool_call_sequence[-1]
        output_bytes = await env.get_checkpoint(checkpoint_id)
        verification = await env.verify_with_bytes(
            task_id="Task_3",
            file_bytes=output_bytes
        )

        print(f"Score: {verification['score']}")

    finally:
        # 5. Cleanup
        await env.teardown()

# Run
asyncio.run(run_complete_workflow())
```

---

## Common Workflows

### Workflow 1: Task-Based Evaluation

**Use Case**: Evaluate agent performance on benchmark task

```python
async def evaluate_agent_on_task(task_id: str, agent_solution_code: str):
    """
    Evaluate agent solution on a benchmark task.

    Args:
        task_id: Benchmark task identifier
        agent_solution_code: JavaScript solution code

    Returns:
        dict: Evaluation results with score
    """
    # Load task
    env, task_def = await SpreadsheetEnv.from_task(task_id)

    try:
        # Setup
        success = await env.setup(timeout_seconds=180)
        if not success:
            return {"error": "Setup failed", "score": 0.0}

        # Execute solution
        result = await env.execute_code(
            code=agent_solution_code,
            description="Executing agent solution"
        )

        if result["content"]["status"] == "error":
            return {
                "error": result["content"]["details"],
                "score": 0.0
            }

        # Get output
        checkpoint_id = env.tool_call_sequence[-1]
        output_bytes = await env.get_checkpoint(checkpoint_id)

        # Verify
        verification = await env.verify_with_bytes(
            task_id=task_id,
            file_bytes=output_bytes,
            summarize=True
        )

        return {
            "task_id": task_id,
            "score": verification["score"],
            "verification_type": verification["verification_type"],
            "reasoning": verification.get("reasoning"),
            "success": True
        }

    finally:
        await env.teardown()

# Usage
result = asyncio.run(evaluate_agent_on_task("Task_3", solution_code))
print(f"Score: {result['score']}")
```

---

### Workflow 2: Iterative Development

**Use Case**: Test multiple solution approaches with checkpoints

```python
async def test_multiple_approaches(task_id: str):
    """
    Test multiple solution approaches and compare results.
    """
    env, task_def = await SpreadsheetEnv.from_task(task_id)

    try:
        await env.setup(timeout_seconds=120)

        approaches = [
            ("Approach A: Formula-based", approach_a_code),
            ("Approach B: Iteration-based", approach_b_code),
            ("Approach C: Array operations", approach_c_code),
        ]

        results = []

        for name, code in approaches:
            print(f"\nTesting {name}...")

            # Reset to initial state
            await env.reset_session()

            # Execute approach
            result = await env.execute_code(code, description=name)

            if result["content"]["status"] == "success":
                # Get output
                checkpoint_id = env.tool_call_sequence[-1]
                output_bytes = await env.get_checkpoint(checkpoint_id)

                # Verify
                verification = await env.verify_with_bytes(
                    task_id=task_id,
                    file_bytes=output_bytes
                )

                results.append({
                    "name": name,
                    "score": verification["score"],
                    "checkpoint_id": checkpoint_id
                })

                print(f"  Score: {verification['score']:.1f}/10.0")
            else:
                print(f"  Error: {result['content']['details']}")

        # Select best approach
        best = max(results, key=lambda r: r["score"])
        print(f"\n✅ Best approach: {best['name']} (score: {best['score']:.1f})")

        return results

    finally:
        await env.teardown()

# Usage
results = asyncio.run(test_multiple_approaches("Task_3"))
```

---

### Workflow 3: Multi-Step Solution with Checkpointing

**Use Case**: Complex task requiring multiple operations

```python
async def multi_step_solution(task_id: str):
    """
    Execute multi-step solution with checkpointing.
    """
    env, task_def = await SpreadsheetEnv.from_task(task_id)

    try:
        await env.setup(timeout_seconds=120)

        # Step 1: Load and clean data
        step1_code = """
        async function execute() {
            const sheet = context.workbook.worksheets.getActiveWorksheet();
            // Clean data...
            return "Step 1 complete";
        }
        """
        result1 = await env.execute_code(step1_code, description="Cleaning data")
        checkpoint1 = env.tool_call_sequence[-1]
        print(f"✅ Step 1 complete (checkpoint: {checkpoint1})")

        # Step 2: Calculate aggregates
        step2_code = """
        async function execute() {
            // Calculate aggregates...
            return "Step 2 complete";
        }
        """
        result2 = await env.execute_code(step2_code, description="Calculating aggregates")
        checkpoint2 = env.tool_call_sequence[-1]
        print(f"✅ Step 2 complete (checkpoint: {checkpoint2})")

        # Step 3: Format output
        step3_code = """
        async function execute() {
            // Format output...
            return "Step 3 complete";
        }
        """
        result3 = await env.execute_code(step3_code, description="Formatting output")
        checkpoint3 = env.tool_call_sequence[-1]
        print(f"✅ Step 3 complete (checkpoint: {checkpoint3})")

        # Verify final output
        output_bytes = await env.get_checkpoint(checkpoint3)
        verification = await env.verify_with_bytes(
            task_id=task_id,
            file_bytes=output_bytes
        )

        print(f"\n✅ Final score: {verification['score']:.1f}/10.0")

        # If score low, can restore to earlier checkpoint and try different approach
        if verification["score"] < 7.0:
            print("Score too low, restoring to checkpoint 2 and trying alternative...")
            await env.restore_checkpoint(checkpoint2)
            # Try alternative step 3...

        return {
            "checkpoints": [checkpoint1, checkpoint2, checkpoint3],
            "score": verification["score"]
        }

    finally:
        await env.teardown()

# Usage
result = asyncio.run(multi_step_solution("Task_3"))
```

---

### Workflow 4: LangGraph Agent Integration

**Use Case**: Let LLM agent solve task autonomously

```python
from rl_env.envs.sheet_env import SpreadsheetEnv
from rl_env.agent_tool_patch.execute_code import execute_code_tool
from langgraph.prebuilt import create_react_agent
from langchain_anthropic import ChatAnthropic

async def agent_solve_task(task_id: str):
    """
    Use LangGraph agent to solve task autonomously.
    """
    # Setup environment
    env, task_def = await SpreadsheetEnv.from_task(task_id)
    await env.setup(timeout_seconds=120)

    try:
        # Create agent
        llm = ChatAnthropic(model="claude-sonnet-4-20250514")
        agent = create_react_agent(
            model=llm,
            tools=[execute_code_tool],
        )

        # Inject environment into config
        config = {"configurable": {"spreadsheet_env": env}}

        # Run agent
        result = await agent.ainvoke(
            {
                "messages": [
                    {
                        "role": "user",
                        "content": f"""
                        Task: {task_def['user_query']}

                        The spreadsheet is already loaded. Use the execute_code tool
                        to manipulate the spreadsheet and complete the task.
                        """
                    }
                ]
            },
            config=config
        )

        print(f"Agent completed task in {len(result['messages'])} steps")

        # Verify result
        checkpoint_id = env.tool_call_sequence[-1]
        output_bytes = await env.get_checkpoint(checkpoint_id)
        verification = await env.verify_with_bytes(
            task_id=task_id,
            file_bytes=output_bytes
        )

        return {
            "score": verification["score"],
            "steps": len(result['messages']),
            "checkpoints": env.tool_call_sequence.copy()
        }

    finally:
        await env.teardown()

# Usage
result = asyncio.run(agent_solve_task("Task_3"))
print(f"Agent score: {result['score']:.1f}/10.0 in {result['steps']} steps")
```

---

### Workflow 5: Batch Task Evaluation

**Use Case**: Evaluate agent on multiple tasks in parallel

```python
import asyncio
from typing import List

async def evaluate_batch(task_ids: List[str], agent_code: str):
    """
    Evaluate agent on multiple tasks concurrently.
    """
    async def evaluate_single(task_id: str):
        env, task_def = await SpreadsheetEnv.from_task(task_id)

        try:
            success = await env.setup(timeout_seconds=180)
            if not success:
                return {"task_id": task_id, "error": "Setup failed", "score": 0.0}

            result = await env.execute_code(agent_code)

            if result["content"]["status"] == "error":
                return {
                    "task_id": task_id,
                    "error": result["content"]["details"],
                    "score": 0.0
                }

            checkpoint_id = env.tool_call_sequence[-1]
            output_bytes = await env.get_checkpoint(checkpoint_id)
            verification = await env.verify_with_bytes(
                task_id=task_id,
                file_bytes=output_bytes
            )

            return {
                "task_id": task_id,
                "score": verification["score"],
                "success": True
            }

        except Exception as e:
            return {"task_id": task_id, "error": str(e), "score": 0.0}
        finally:
            await env.teardown()

    # Run in parallel
    results = await asyncio.gather(*[
        evaluate_single(task_id) for task_id in task_ids
    ])

    # Calculate statistics
    scores = [r["score"] for r in results if r.get("success")]
    avg_score = sum(scores) / len(scores) if scores else 0.0

    print(f"\n📊 Batch Evaluation Results:")
    print(f"Tasks evaluated: {len(task_ids)}")
    print(f"Successful: {len(scores)}")
    print(f"Failed: {len(task_ids) - len(scores)}")
    print(f"Average score: {avg_score:.2f}/10.0")

    for result in results:
        status = "✅" if result.get("success") else "❌"
        print(f"{status} {result['task_id']}: {result['score']:.1f}")

    return results

# Usage
task_ids = ["Task_1", "Task_2", "Task_3", "Task_4", "Task_5"]
results = asyncio.run(evaluate_batch(task_ids, solution_code))
```

---

## Examples

All examples are located in `rl_env/envs/sheet_env/examples/`:

### example_basic.py

**Purpose**: Basic initialization and code execution

```bash
python -m rl_env.envs.sheet_env.examples.example_basic
```

**What it demonstrates**:
- Environment creation
- Session setup
- Simple code execution
- Getting workbook summary
- Cleanup

---

### example_from_task.py

**Purpose**: Load task from benchmark service

```bash
python -m rl_env.envs.sheet_env.examples.example_from_task
```

**What it demonstrates**:
- `from_task()` factory method
- Task definition structure
- Automatic file loading

---

### example_verification.py

**Purpose**: Complete workflow with verification

```bash
python -m rl_env.envs.sheet_env.examples.example_verification
```

**What it demonstrates**:
- Task loading
- Solution execution
- Checkpoint retrieval
- Output verification
- Score interpretation

---

### example_benchmark.py

**Purpose**: Performance benchmarking

```bash
python -m rl_env.envs.sheet_env.examples.example_benchmark
```

**What it demonstrates**:
- Latency measurement
- Multiple execution runs
- Statistics calculation

---

## Troubleshooting

### Issue: Session Setup Times Out

**Symptom**:
```python
success = await env.setup(timeout_seconds=120)
# Returns False after 120 seconds
```

**Solutions**:

1. **Increase timeout**:
```python
success = await env.setup(timeout_seconds=300)
```

2. **Check service availability**:
```python
import httpx

response = await httpx.get(
    "https://fairies-training2--multicut-server-multicut-server.modal.run/health"
)
print(response.status_code)  # Should be 200
```

3. **Pre-allocate VM**:
```python
# Contact ops team for dedicated VM
success = await env.setup(vm_id="vm-dedicated-001")
```

---

### Issue: Code Execution Fails

**Symptom**:
```python
result = await env.execute_code(code)
# result["content"]["status"] == "error"
```

**Solutions**:

1. **Check error details**:
```python
print(result["content"]["details"])
# Shows JavaScript error message
```

2. **Add debugging logs**:
```python
code = """
async function execute() {
    console.log("Starting execution...");
    console.log("Context:", JSON.stringify(context, null, 2));
    // ... your code ...
    console.log("Execution complete");
}
"""
result = await env.execute_code(code)
print(result["content"]["logs"])
```

3. **Test code incrementally**:
```python
# Test step 1
await env.execute_code(step1_code)

# Test step 2
await env.execute_code(step2_code)

# Combine if both work
await env.execute_code(combined_code)
```

---

### Issue: Low Verification Score

**Symptom**:
```python
verification = await env.verify_with_bytes(task_id, file_bytes)
# verification["score"] < 5.0
```

**Solutions**:

1. **Get AI summary**:
```python
verification = await env.verify_with_bytes(
    task_id=task_id,
    file_bytes=file_bytes,
    summarize=True  # Add AI analysis
)
print(verification.get("reasoning"))
# Explains what's wrong
```

2. **Download annotated comparison**:
```python
verification = await env.verify_with_bytes(
    task_id=task_id,
    file_bytes=file_bytes,
    annotate_file_path="comparison.xlsx"
)
# Open comparison.xlsx to see differences highlighted
```

3. **Compare with golden file directly**:
```python
# Get golden file
golden_url = task_def["golden_file"]  # If available
# Download and manually compare
```

---

### Issue: HTTP Timeout

**Symptom**:
```python
# httpx.TimeoutException after 30 seconds
```

**Solutions**:

1. **Increase timeout**:
```python
env = SpreadsheetEnv(
    initial_file_path="input.xlsx",
    timeout_seconds=60  # Increase from 30
)
```

2. **Check network**:
```bash
curl -I https://fairies-training2--multicut-server-multicut-server.modal.run/health
```

3. **Retry with exponential backoff**:
```python
import asyncio

async def execute_with_retry(env, code, max_retries=3):
    for attempt in range(max_retries):
        try:
            return await env.execute_code(code)
        except httpx.TimeoutException:
            if attempt < max_retries - 1:
                wait_time = 2 ** attempt  # 1s, 2s, 4s
                print(f"Timeout, retrying in {wait_time}s...")
                await asyncio.sleep(wait_time)
            else:
                raise
```

---

### Issue: Checkpoint Not Found

**Symptom**:
```python
output_bytes = await env.get_checkpoint("call_code_xyz")
# HTTP 404 error
```

**Solutions**:

1. **Use correct checkpoint ID**:
```python
# Always use from tool_call_sequence
checkpoint_id = env.tool_call_sequence[-1]  # Latest
output_bytes = await env.get_checkpoint(checkpoint_id)
```

2. **Check sequence length**:
```python
if len(env.tool_call_sequence) == 0:
    print("No code executed yet")
else:
    checkpoint_id = env.tool_call_sequence[-1]
```

3. **List all checkpoints**:
```python
print(f"Available checkpoints: {env.tool_call_sequence}")
```

---

### Issue: Memory/Resource Errors

**Symptom**:
```python
# Error: "Out of memory" or "Resource exhausted"
```

**Solutions**:

1. **Process data in chunks**:
```python
code = """
async function execute() {
    const sheet = context.workbook.worksheets.getActiveWorksheet();

    // Instead of loading all data
    // const allData = await sheet.getUsedRange().load("values");

    // Load in chunks
    for (let i = 0; i < 1000; i += 100) {
        const range = sheet.getRangeByIndexes(i, 0, 100, 10);
        const values = await range.load("values");
        // Process chunk...
    }
}
"""
```

2. **Cleanup resources**:
```python
# Always cleanup when done
try:
    result = await env.execute_code(code)
finally:
    await env.teardown()
```

3. **Use orchestrator for Python code**:
```python
# If JavaScript memory insufficient, use orchestrator_env for Python
# (see Deployment Guide for orchestrator usage)
```

---

## Next Steps

- **[API Reference](API_REFERENCE.md)** - Detailed API documentation
- **[Architecture Guide](ARCHITECTURE.md)** - System design overview
- **[Deployment Guide](DEPLOYMENT.md)** - Production deployment
- **[Production Gaps](PRODUCTION_GAPS.md)** - Known issues and fixes

---

**Need Help?**
- Check examples in `rl_env/envs/sheet_env/examples/`
- Review API Reference for method details
- Contact Engineering Infrastructure team
- Open GitHub issue for bugs

**Happy coding!** 🚀
