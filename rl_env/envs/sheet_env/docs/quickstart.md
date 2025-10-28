# Quick Start Guide

> 📍 **Part of:** Getting Started
> **See also:** [User Guide](user_guide.md) | [API Reference](api_reference.md) | [INDEX](INDEX.md)

---

## Installation

```bash
pip install -e .
```

## Basic Usage

### 1. Create and Use Environment

```python
import asyncio
from sheet_env_sdk import SpreadsheetEnv

async def main():
    # Create environment with initial file
    async with SpreadsheetEnv(initial_file_path="template.xlsx") as env:
        # Setup session
        await env.setup()

        # Execute JavaScript code
        code = """
        async function execute() {
            const sheet = await workbook.getActiveSheet();
            await sheet.getCell('A1').setValue('Hello World');
            return 'success';
        }
        """
        result = await env.execute_code(code)
        print(f"Status: {result.content.status}")

        # Get workbook summary
        summary = await env.get_workbook_summary()
        print(summary)

        # Cleanup
        await env.teardown()

asyncio.run(main())
```

### 2. Work with Benchmark Tasks

```python
from sheet_env_sdk import SpreadsheetEnv

async def run_task():
    # Create environment from task
    env, task_def = await SpreadsheetEnv.from_task("Task_3")

    print(f"Task: {task_def.user_query}")
    print(f"Initial file: {task_def.initial_file}")

    # Setup and execute
    await env.setup()

    # Your solution code
    code = """
    async function execute() {
        // Task solution here
        return 'completed';
    }
    """
    result = await env.execute_code(code)

    # Get output and verify
    checkpoint_bytes = await env.get_checkpoint(env.tool_call_sequence[-1])

    verification = await env.verify_with_bytes(
        task_id="Task_3",
        file_bytes=checkpoint_bytes
    )

    print(f"Score: {verification['score']:.2%}")
    print(f"Success: {verification['success']}")

    # Cleanup
    await env.teardown()
    await env.close()

asyncio.run(run_task())
```

### 3. Configuration

```python
from sheet_env_sdk import SpreadsheetEnv, Config

# Using environment variables
# Set SHEET_ENV_BEARER_TOKEN=your-token in .env file
env = SpreadsheetEnv(initial_file_path="data.xlsx")

# Using Config object
config = Config(
    bearer_token="custom-token",
    session_url="https://custom-session.example.com",
    default_timeout=120.0
)
env = SpreadsheetEnv(initial_file_path="data.xlsx", config=config)
```

## Key Methods

- `setup()` - Initialize session and wait for readiness
- `execute_code(code)` - Run JavaScript on spreadsheet
- `get_workbook_summary()` - Get current workbook state
- `get_checkpoint(checkpoint_id)` - Download checkpoint file
- `restore_checkpoint(checkpoint_id)` - Restore to previous state
- `verify_with_bytes(task_id, file_bytes)` - Verify output
- `teardown()` - Stop session and cleanup

## JavaScript API

Inside `execute_code()`, you have access to:

```javascript
async function execute() {
    // Get workbook summary
    const summary = await workbook.getSummary();

    // Get active sheet
    const sheet = await workbook.getActiveSheet();

    // Cell operations
    const value = await sheet.getCell('A1').getValue();
    await sheet.getCell('B1').setValue('Hello');
    await sheet.getCell('C1').setFormula('=SUM(A1:B1)');

    // Logging (appears in result.content.logs)
    console.log('Operation completed');

    return 'success';
}
```

## Next Steps

- Read the [User Guide](user_guide.md) for detailed examples
- Check the [API Reference](api_reference.md) for complete documentation
