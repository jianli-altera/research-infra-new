# Example Files for orch-replay Commands

This directory contains example files to demonstrate different ways to use the `orch-replay run` commands.

## 📄 Text File Example

**File:** `code_snippets.txt`

Use with:

```bash
orch-replay run code-list Task_3 --file examples/code_snippets.txt
```

Contains simple Python code snippets, one per line:

- Basic print statements
- Pandas DataFrame operations
- NumPy array operations
- Simple loops

## 📋 JSON File Example

**File:** `code_snippets.json`

Use with:

```bash
orch-replay run code-list Task_3 --json examples/code_snippets.json
```

Contains more complex multi-line code blocks in JSON format:

- Matplotlib plotting
- Data analysis examples
- Dictionary operations
- List comprehensions

## 🐍 Custom Generator Example

**File:** `custom_generator.py`

Use with:

```bash
# ML Training Generator (default)
orch-replay run custom Task_3 examples/custom_generator.py MLTrainingGenerator

# With custom parameters
orch-replay run custom Task_3 examples/custom_generator.py MLTrainingGenerator --args '{"epochs": 10, "learning_rate": 0.001}'

# Simple Data Analysis Generator
orch-replay run custom Task_3 examples/custom_generator.py SimpleDataAnalysisGenerator --args '{"data_points": 500}'
```

### Available Generators:

#### `MLTrainingGenerator`

Simulates a complete machine learning training workflow:

- Library imports and setup
- Synthetic dataset generation
- Iterative model training with progress tracking
- Final evaluation and visualization
- Early stopping based on accuracy

**Parameters:**

- `dataset_size` (int): Size of synthetic dataset (default: 1000)
- `epochs` (int): Number of training epochs (default: 5)
- `learning_rate` (float): Learning rate (default: 0.01)

#### `SimpleDataAnalysisGenerator`

Performs basic data analysis:

- Generate random data
- Calculate basic statistics
- Create histogram visualization

**Parameters:**

- `data_points` (int): Number of data points to generate (default: 100)

## 🚀 Usage Examples

### Complete Workflow Examples:

```bash
# 1. Simple code execution from text file
orch-replay run code-list Task_3 --file examples/code_snippets.txt --keep-session

# 2. Complex code execution from JSON, take run-id from the first step
orch-replay run code-list Task_3 --json examples/code_snippets.json --run-id $RUN_ID

# 3. Custom ML training workflow
orch-replay run custom Task_3 examples/custom_generator.py MLTrainingGenerator --args '{"epochs": 8, "dataset_size": 2000}'

# 4. Quick data analysis
orch-replay run custom Task_3 examples/custom_generator.py SimpleDataAnalysisGenerator --args '{"data_points": 1000}'
```

### Session Reuse Examples:

```bash
# Start with custom generator and keep session alive
orch-replay run custom Task_3 examples/custom_generator.py MLTrainingGenerator --keep-session
# tihs will give you a run-id, use that run-id in the subsequent work.

# Continue with more code in the same session, assume run-id is custom_1759514831_26c0137b
orch-replay run code-list Task_3 --code "print('Additional analysis...')" --run-id custom_1759514831_26c0137b  --keep-session

# Run notebook in the same session
orch-replay run notebook Task_3 my_notebook.ipynb --run-id custom_1759514831_26c0137b
```

## 📝 Creating Your Own Custom Generators

To create your own custom generator:

1. **Inherit from `ExecutionGenerator`:**

```python
from tools.orchestrator_replay.generators.base import ExecutionGenerator

class MyCustomGenerator(ExecutionGenerator):
    def __init__(self, my_param: str = "default"):
        self.my_param = my_param
```

2. **Implement required methods:**

```python
def generate_steps(self, context):
    # Your execution logic here
    yield ExecutionStep(...)

def on_start(self, context):
    # Optional: setup logic
    pass

def on_finish(self, context, success):
    # Optional: cleanup logic
    pass
```

3. **Use with the CLI:**

```bash
orch-replay run custom task_id path/to/your_generator.py MyCustomGenerator --args '{"my_param": "custom_value"}'
```
