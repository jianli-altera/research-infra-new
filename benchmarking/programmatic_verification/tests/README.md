# Verify Benchmark Run

This script downloads and verifies benchmark run outputs from the Modal API, comparing them against golden reference files.

## What It Does

The `verify_benchmark_run.py` script:
1. Downloads benchmark run outputs from the Modal API (if not already cached locally)
2. Downloads corresponding golden reference files and initial files
3. Runs verification on each task in the benchmark run
4. Outputs scores for each verified task

## Prerequisites

Ensure you have `uv` installed and are in the project root directory with the proper Python environment.

## Usage

### Basic Command Structure

```bash
uv run -m bg_agent.programmatic_verification.tests.verify_benchmark_run <RUN_ID>
```

### Arguments

- `id` (positional, optional): The ID of the benchmark run to verify
  - Default: `benchmark_20250925_183520_b1d4f2e3`
  - Format: Usually `benchmark_YYYYMMDD_HHMMSS_<hash>`

- `--color-accuracy` (optional): Enable colored output for accuracy verifier
- `--color-hardcodes` (optional): Enable colored output for hardcodes verifier
- `--color-overwrite` (optional): Enable colored output for overwriting verifier
- `--color-placement` (optional): Enable colored output for placement verifier
- `--color-root-cause` (optional): Enable root cause verifier with colored output 
- `--run-id` (optional): Process only a single run with this ID (e.g., `Simple_AccDil_Classroom_run_1`)

### Examples

#### Basic verification (no colored output):
```bash
uv run -m bg_agent.programmatic_verification.tests.verify_benchmark_run benchmark_20250929_001311_c3bd8457
```

#### Full verification with all colored output:
```bash
uv run -m bg_agent.programmatic_verification.tests.verify_benchmark_run benchmark_20250929_001311_c3bd8457 --color-accuracy --color-hardcodes --color-overwrite --color-placement --color-root-cause
```

#### Verify a single task (single run ID):
```bash
uv run -m bg_agent.programmatic_verification.tests.verify_benchmark_run benchmark_20250925_183520_b1d4f2e3 --run-id Simple_AccDil_Classroom_run_1
```

#### View help information:
```bash
uv run -m bg_agent.programmatic_verification.tests.verify_benchmark_run --help
```

## Verifier Categories

The script uses three categories of verifiers:

1. **Standard Verifiers**: Run on all non-SpreadsheetBench tasks
   - `accuracy` - Compares cell values for accuracy
   - `hardcodes` - Checks if formulas were replaced with hardcoded values
   - `overwrite` - Detects cells that were incorrectly modified
   - `placement` - Verifies correct placement of values

2. **Debug Verifiers**: Only run when explicitly requested via --color-* arguments
   - `root_cause` - Marks cells as incorrect only if BOTH formula and value are wrong
     - Special handling: If both cells lack formulas, only values are compared
     - Helps identify whether errors are in formulas, values, or both
     - Only runs when `--color-root-cause` is passed

3. **SpreadsheetBench Verifier**: Specialized for SpreadsheetBench tasks
   - `spreadsheetbench` - Uses task-specific metadata for verification

## How It Works

1. **Check Local Cache**: The script first checks if the run exists in the `runs/<RUN_ID>` directory
2. **Download from API** (if needed) using `download_benchmark_run_tasks` module:
   - Fetches test definitions from the Modal API
   - Downloads all tasks for the specified run with automatic retry on failures
   - Validates each downloaded Excel file to ensure it can be opened
   - For each task, downloads:
     - Output file (agent's result)
     - Golden file (expected reference)
     - Initial file (starting point)
   - Retries failed downloads up to 3 times with a 2-second delay between attempts
3. **Run Verifications**: For each task in the run:
   - Loads the three Excel files (initial, golden, output)
   - Runs the task verifier to compare output against golden reference
   - Reports the verification score

## Output Structure

Downloaded files are organized as:
```
runs/
└── <RUN_ID>/
    └── <TASK_ID>/
        ├── initial.xlsx  # Starting Excel file
        ├── golden.xlsx   # Expected output reference
        └── output.xlsx   # Agent's actual output
```

## API Endpoints Used

- `GET /tests` - Retrieves test definitions
- `GET /runs/{run_id}` - Gets all tasks for a specific run
- `GET /files/{file_path}` - Downloads output files
- `GET /files/benchmarks/{file_path}` - Downloads benchmark reference files

## Download Module

The `download_benchmark_run_tasks.py` module provides robust download functionality with:

### Features
- **Automatic Retry Logic**: Retries failed downloads up to 3 times with configurable delays
- **Excel File Validation**: Validates that downloaded `.xlsx` files can be opened and read
- **Progress Tracking**: Detailed logging of download progress and any issues
- **Resume Support**: Skips already downloaded files when re-running
- **Error Recovery**: Cleans up partial downloads and provides detailed error reporting

### Standalone Usage

You can use the download module directly:

```bash
# Download a specific run
uv run -m bg_agent.programmatic_verification.tests.download_benchmark_run_tasks benchmark_20250925_183520_b1d4f2e3

# Specify output directory
uv run -m bg_agent.programmatic_verification.tests.download_benchmark_run_tasks benchmark_20250925_183520_b1d4f2e3 --output-dir ./my_runs
```

### Configuration

The module uses these default settings:
- **Max Retries**: 3 attempts per file
- **Retry Delay**: 2 seconds between attempts
- **Timeout**: 30 seconds per download request
- **Validation**: Enabled by default (checks Excel file integrity)

## Troubleshooting

If you encounter import errors like `ModuleNotFoundError: No module named 'bg_agent'`, ensure you're:
- Running the scripts as modules using the `-m` flag (e.g., `uv run -m bg_agent.programmatic_verification.tests.verify_benchmark_run`)
- Executing from the project root directory
- Have all dependencies properly installed in your environment

If downloads fail, check:
- Network connectivity to the Modal API
- That the run ID exists in the system
- File permissions in the `runs/` directory

For persistent download failures:
- The module will automatically retry up to 3 times
- Failed downloads are cleaned up to prevent corruption
- Check the logs for specific error messages
- Verify that `openpyxl` is installed for Excel validation
