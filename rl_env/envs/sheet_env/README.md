# Spreadsheet Environment SDK (Archived)

This directory has been archived and its contents removed as of commit `135c9694`.

## What was this?

The Spreadsheet Environment SDK was a standalone Python SDK for interacting with spreadsheet environments through multiple backend services. It provided:

- **Session Management** - Create and manage spreadsheet sessions
- **Code Execution** - Execute JavaScript code on spreadsheets
- **Task Integration** - Work with benchmark tasks
- **Verification** - Verify outputs against golden files
- **Checkpoint Management** - Save and restore spreadsheet states

## History

If you need to access the historical implementation, you can:

1. Restore the sheet_env files:
   ```bash
   git checkout 135c9694 -- rl_env/envs/sheet_env
   ```

2. View the files at the last commit before removal:
   ```bash
   git show 135c9694:rl_env/envs/sheet_env/
   ```

3. Check the full git history:
   ```bash
   git log -- rl_env/envs/sheet_env
   ```
