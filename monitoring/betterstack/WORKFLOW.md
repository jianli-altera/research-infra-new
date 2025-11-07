# Better Stack Monitoring Workflow

## Setup

1. **Get API Key**: Get your Better Stack API key from https://betterstack.com/team/[team_id]/tokens

2. **Set Environment Variable**:
   ```bash
   export BETTERSTACK_API_KEY=your_key_here
   ```

   Or create `.env` file in `monitoring/betterstack/`:
   ```
   BETTERSTACK_API_KEY=your_key_here
   ```

## Workflow

### 1. Update Monitors (after changing endpoints.json)

```bash
# From the repository root (research-infra/)
PYTHONPATH=$(pwd) uv run python monitoring/betterstack/cli/update_monitors.py --force
```

This will:
- Sync all HTTP monitors from `monitoring/shared/endpoints.json` to Better Stack
- Sync all heartbeat monitors
- Export monitor IDs to `monitoring/shared/monitor_ids.json`
- Export heartbeat URLs to `monitoring/shared/heartbeat_urls.json`

### 2. Configure Status Page

```bash
# From the repository root (research-infra/)
PYTHONPATH=$(pwd) uv run python monitoring/betterstack/cli/configure_status_page.py
```

This will:
- Read monitor IDs from `monitoring/shared/monitor_ids.json`
- Create or update the Better Stack status page
- Add all monitors to the status page according to `monitoring/shared/endpoints.json` configuration

## Key Files

- `monitoring/shared/endpoints.json` - Single source of truth for all monitoring configuration
- `monitoring/shared/monitor_ids.json` - Generated mapping of config IDs to Better Stack IDs
- `monitoring/shared/heartbeat_urls.json` - Generated heartbeat URLs for Modal checks

## Troubleshooting

### "Skipping unknown resource" warnings

This happens when:
1. You haven't run `update_monitors.py` yet to generate `monitor_ids.json`
2. The `monitor_ids.json` file has stale/incorrect IDs (e.g., from a dry-run)

**Solution**: Run `update_monitors.py --force` with your API key to regenerate the correct IDs.

### Module import errors

Make sure to:
1. Run from the repository root directory (`research-infra/`)
2. Set `PYTHONPATH=$(pwd)` to use the current directory
3. Use `uv run python monitoring/betterstack/cli/...`

## What Got Fixed

The original issue was that the status page script tried to guess monitor IDs by converting Better Stack monitor names (like "Benchmark API - Test List") back to config IDs (like "benchmark_api_tests"). This name-to-ID conversion was unreliable.

The fix:
1. `update_monitors.py` now exports a mapping file (`monitor_ids.json`) with the correct config ID → Better Stack ID mappings
2. `configure_status_page.py` reads from this file instead of guessing
3. All changes to `endpoints.json` are now properly detected and synced to Better Stack
