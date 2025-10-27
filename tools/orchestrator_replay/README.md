# Orchestrator Replay (Archived)

This directory has been archived and its contents removed as of commit `5a0fab3e`.

## What was this?

Orchestrator Replay was a comprehensive tool for managing and replaying Jupyter notebook executions in the orchestrator environment. It provided both a Python library and CLI tool for:

- Managing replay sessions (start, stop, status)
- Running notebook replays with flexible execution control
- Downloading artifacts from Modal volumes and GCS
- Verifying notebook execution results

## History

If you need to access the historical implementation, you can:

1. Restore the files from before the removal:
   ```bash
   git checkout 5a0fab3e^ -- tools/orchestrator_replay
   ```

2. View the files at the last commit before removal:
   ```bash
   git show 5a0fab3e^:tools/orchestrator_replay/
   ```

3. Check the full git history:
   ```bash
   git log -- tools/orchestrator_replay
   ```

For questions about this change, please refer to PR #345.
