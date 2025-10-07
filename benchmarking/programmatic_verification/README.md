# Programmatic Verification System

This system provides automated testing for Excel/spreadsheet outputs by comparing agent-generated files against golden (expected) outputs.

## Argument Ordering Convention

Throughout the programmatic verification system, all functions follow a consistent argument ordering:
**`input` → `golden` → `agent`**

This logical flow represents: 
- **input**: The original/source data
- **golden**: The expected/reference output
- **agent**: The actual output produced by the agent

## Components

### Core Files

- **`run_test.py`** - Main test runner that orchestrates the entire testing process
- **`load_test_by_id.py`** - Dynamically loads test definitions by test_id
- **`download_file.py`** - Utility for downloading files from URLs
- **`spreadjs_to_ooxml.py`** - Converts Excel files to OOXML-compliant format for compatibility
- **`programmatic_verifier.py`** - Defines the function type/protocol that all verifier functions must follow
- **`excel_address_utils.py`** - Utilities for parsing Excel addresses and ranges
- **`generic_comparison.py`** / **`compare_range.py`** - Simple utilities for reading Excel cell values

### Test Definitions

Test definitions are stored in the `verifier_definitions/` directory. Each test is a Python file that:
1. Has a filename matching the test_id (e.g., `lone_peak_medium_2.py` for test_id "lone_peak_medium_2")
2. Contains a `verify` function with the signature: `verify(input_workbook: Workbook, golden_workbook: Workbook, agent_workbook: Workbook) -> float`
3. Returns a score between 0.0 and 10.0

## Usage

### Running a Test

```bash
python run_test.py <input_file_url> <golden_file_url> <agent_output_url> <test_id>
```

Example:
```bash
python run_test.py \
    https://example.com/input.xlsx \
    https://example.com/golden.xlsx \
    https://example.com/agent_output.xlsx \
    lone_peak_medium_2
```

### Creating a New Test

1. Create a new Python file in `verifier_definitions/` with your test_id as the filename
2. Copy `verifier_definitions/example_test.py` as a template
3. Implement a `verify` function that:
   - Takes `input_workbook`, `golden_workbook`, and `agent_workbook` as Workbook parameters
   - Defines the Excel ranges you want to verify
   - Implements custom comparison logic
   - Returns a score between 0.0 and 10.0

Example test structure:
```python
from openpyxl import Workbook

def verify(input_workbook: Workbook, golden_workbook: Workbook, agent_workbook: Workbook) -> float:
    """Verify that agent output matches golden output.
    
    Args:
        input_workbook: Input workbook
        golden_workbook: Golden/expected output workbook
        agent_workbook: Agent's output workbook
    
    Returns:
        Score between 0.0 and 10.0
    """
    # Define the ranges to check
    ranges_to_check = ['A1:D10', 'F1:F5', 'B15']
    
    # Your test logic here
    # Compare golden_workbook vs agent_workbook
    # Calculate matching percentage
    
    # Return score scaled to 0-10
    return score
```

## Test Flow

1. **Load Test Definition**: Dynamically loads the `verify` function from `verifier_definitions/{test_id}.py` using `load_test_by_id`
2. **Download & Prepare Files**: Downloads input, golden, and agent output files from provided URLs
3. **OOXML Conversion**: Ensures files are OOXML-compliant for compatibility with openpyxl
4. **Load Workbooks**: Opens all files as openpyxl Workbook objects
5. **Run Test**: Calls the `verify` function with input, golden, and agent workbooks
6. **Return Score**: Returns a score (0.0-10.0) indicating test success
7. **Cleanup**: Closes workbooks and removes temporary files

## File Formats

- Supports standard Excel files (.xlsx)
- Files are automatically converted to OOXML-compliant format if needed
- Both local files and remote URLs are supported

## Error Handling

- Missing test definitions will raise a `FileNotFoundError`
- Download failures will be logged with appropriate error messages
- OOXML conversion issues are handled gracefully with fallback to original file
- All temporary files are cleaned up even if errors occur

## Logging

The system uses Python's logging module. Set logging level as needed:
```python
import logging
logging.basicConfig(level=logging.DEBUG)  # For verbose output
```

## Requirements

- Python 3.7+
- openpyxl
- lxml
- Standard library modules (urllib, tempfile, etc.)