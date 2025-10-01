# Validation System

This directory contains all data validators for the fundamental-ocean database. The validation system is designed to be modular and easily extensible.

## Structure

The validation system follows the same pattern as the modal_cron_jobs:
- Each validator is a standalone Python file with its core logic
- Each validator has a Modal cron job function that can be scheduled independently
- All validators are registered to the same Modal app in `modal_app.py`

## Validators

### 1. Excel Trace Validator (`excel_trace_validators.py`)
- Validates that all Excel executions have corresponding longcut agent traces with LangGraph data
- Runs hourly at minute 15
- Function: `run_excel_validation_cron()`

### 2. LangGraph Validator (`langgraph_validators.py`)
- Validates LangGraph trace structure and content for longcut agent
- Runs hourly at minute 30
- Function: `run_langgraph_validation_cron()`

### 3. Orphan Cleanup (`remove_orphans_validator.py`)
- Finds and optionally removes orphaned database records
- Runs daily at 2 AM
- Function: `run_orphan_cleanup_cron()`

### 4. Combined Validator (`validate_data.py`)
- Runs all validators together
- Runs hourly at minute 45
- Function: `run_all_validators()`

## Adding a New Validator

To add a new validator:

1. Create a new Python file with your validation logic:
```python
# my_validator.py
def validate_my_data(connection_string: Optional[str] = None, delete_invalid: bool = False) -> Dict[str, Any]:
    """Core validation logic"""
    # Your validation code here
    pass

def run_my_validation_cron(delete_invalid: bool = True) -> Dict[str, Any]:
    """Modal cron job entry point"""
    from datetime import datetime
    
    start_time = datetime.now()
    print(f"🚀 Starting my validation at {start_time}")
    
    try:
        summary = validate_my_data(delete_invalid=delete_invalid)
        # Print results
        return summary
    except Exception as e:
        print(f"❌ Validation failed: {e}")
        raise
```

2. Add the Modal function to `modal_app.py`:
```python
from fundamental_ocean.validation.my_validator import run_my_validation_cron

@app.function(
    schedule=modal.Cron("0 * * * *"),  # Your schedule
    secrets=[POSTGRES_SECRET],
    timeout=1800,
    retries=modal.Retries(max_retries=2, backoff_coefficient=2.0, initial_delay=60),
)
def my_validation_cron():
    """Run my validation hourly."""
    return run_my_validation_cron(delete_invalid=True)
```

3. (Optional) Add to the combined validator in `validate_data.py` if it should run with all validations

## Running Validators

### Locally
```bash
# Run all validators
modal run fundamental_ocean/validation/modal_app.py

# Run specific validator
modal run fundamental_ocean/validation/modal_app.py --validator excel
modal run fundamental_ocean/validation/modal_app.py --validator langgraph
modal run fundamental_ocean/validation/modal_app.py --validator orphans

# Run validator script directly
uv run python fundamental_ocean/validation/excel_trace_validators.py
uv run python fundamental_ocean/validation/langgraph_validators.py --delete-invalid
uv run python fundamental_ocean/validation/remove_orphans_validator.py --delete
```

### Deploy to Modal
```bash
# Deploy all validators
modal deploy fundamental_ocean/validation/modal_app.py

# View logs
modal app logs fundamental-ocean-validation-cron
```

## Environment Variables

- `DATABASE_URL`: PostgreSQL connection string (automatically set by Modal from postgres secret)
- `MODAL_ENVIRONMENT`: Set to "production" to enable deletion in orphan cleanup

## Best Practices

1. **Modular Design**: Keep validators independent and focused on a single validation task
2. **Safe Defaults**: Default to NOT deleting data unless explicitly enabled
3. **Detailed Logging**: Include timestamps, counts, and error rates in output
4. **Error Handling**: Use proper retry logic and handle database connection errors
5. **Testing**: Test validators locally before deploying to Modal