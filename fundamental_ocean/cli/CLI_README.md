# CLI Package Structure

This directory contains the refactored CLI for querying the shortcut benchmark database.

## Structure

```
cli/
├── __init__.py          # Package initialization
├── __main__.py          # Module entry point
├── main.py              # Main CLI logic and argument parsing
├── query_cli.py         # Core QueryCLI class with database operations
├── examples.py          # Example queries and usage documentation
└── README.md           # This file
```

## Key Features

### 1. Modular Design
- **`query_cli.py`**: Core database query functionality
- **`main.py`**: CLI argument parsing and command routing
- **`examples.py`**: Help and documentation
- **`__main__.py`**: Enables `python -m cli` usage

### 2. Enhanced JSON Output
When using `--format json`, the CLI provides:
- **Full agent trace content**: Complete conversation history, tools, model info
- **Complete verification details**: Including verifier agent traces
- **Rich metadata**: All timing, scoring, and context information

### 3. Smart Query Processing
- **Automatic WHERE/HAVING detection**: `--filter` automatically determines the correct SQL clause
- **Manual control**: Use `--where` and `--having` for complex queries
- **Aggregate function support**: Handles AVG, COUNT, MIN, MAX with proper HAVING clauses

### 4. Multiple Output Formats
- **Table**: Human-readable grid format (default)
- **JSON**: Rich structured data with full details
- **CSV**: Spreadsheet-compatible format

## Usage Examples

```bash
# Basic usage
python -m cli executions --filter "avg_verification_score > 9" --limit 10

# Rich JSON output
python -m cli executions --filter "t.task_id = 'Task_35'" --format json

# Complex filtering
python -m cli executions --where "t.code_execution_environment = 'spreadjs'" --having "AVG(vr.score) > 8"

# Schema exploration
python -m cli schema traces
```

## Installation

From the project root:
```bash
# Install as package (recommended)
pip install -e .

# Or just install dependencies
pip install -r requirements.txt
```

## Backward Compatibility

The old `query_cli.py` has been backed up as `query_cli.py.backup`, and a new `query.py` wrapper script provides compatibility for existing workflows.
