# Orchestrator Replay (Archived)

This directory has been archived and its contents removed.

## What was this?

Orchestrator Replay was a comprehensive tool for managing and replaying Jupyter notebook executions in the orchestrator environment. It provided both a Python library and CLI tool for:

- Managing replay sessions (start, stop, status)
- Running notebook replays with flexible execution control
- Downloading artifacts from Modal volumes and GCS
- Verifying notebook execution results

## History

If you need to access the historical implementation, you can:

1. Check out the git history to find when it was removed:
   ```bash
   git log -- tools/orchestrator_replay
   ```

2. Restore the files from before the removal:
   ```bash
   # First, find the commit hash from the log above
   git checkout <commit-hash>^ -- tools/orchestrator_replay
   ```

3. View the files at a specific point in time:
   ```bash
   git show <commit-hash>^:tools/orchestrator_replay/
   ```

For questions about this change, please refer to the pull request that removed this directory.
