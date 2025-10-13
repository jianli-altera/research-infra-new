# Cutlet Test Files

This directory contains test scripts for debugging and development.

## test_single_actor.py

A simple test that runs a single Excel Actor with AppiumService for debugging.

### What it does:

1. Starts AppiumService (WinAppDriver)
2. Creates and initializes one Excel Actor
3. Opens Excel with a test workbook
4. Configures the Shortcut add-on
5. Waits for you to interact/debug
6. Cleans up when you press Ctrl+C

### Prerequisites:

- WinAppDriver must be installed on your system
- Excel with Shortcut add-on installed
- All dependencies installed (`uv sync` or `pip install -e .`)

### Usage:

```bash
cd multicut/cutlet
uv run python test/test_single_actor.py
```

Or if you have the package installed:

```bash
cd multicut/cutlet
python test/test_single_actor.py
```

### What to expect:

1. Excel will open with the test workbook
2. The Shortcut add-on will be configured with the test URLs
3. Excel will stay open for you to interact with
4. Press Ctrl+C in the terminal to stop and clean up

### Debugging:

- Check the console logs to see what's happening
- Excel is visible (`visible=True`) so you can see the UI automation
- The workbook will be saved to `test_workdir/test_actor_1/test_123/output.xlsx`

### Configuration:

Edit the `session_config` in the script to use different:
- `init_file_url`: URL to the initial Excel file
- `api_url`: Shortcut API URL
- `agent_url`: Agent backend URL
- `session_id`: Session identifier

