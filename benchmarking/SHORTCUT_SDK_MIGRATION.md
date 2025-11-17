# Migration Plan: Benchmarking to Python SDK

## Overview
Migrate from Playwright browser automation to the Python SDK for running Shortcut benchmarks on the legacy `start-benchmark` route. This will improve performance, reduce costs, and simplify maintenance.

## Current Architecture
- **Approach**: Playwright-based browser automation (`PlaywrightRunner`)
- **Flow**: Launch Chromium ’ Navigate to `/benchmark` ’ Upload files ’ Submit query ’ Download results
- **Concurrency**: Modal Queue limits 300 concurrent Playwright instances
- **Timeout**: 45-minute query timeout, 100-minute Modal timeout
- **Observability**: Console logs, network traces, video recording, message history, share links
- **Location**: `benchmarking/runners/playwright_runner.py`
- **Entry Point**: `benchmarking/service/routes/start_benchmark.py`

## Target Architecture
- **Approach**: Direct HTTP API via Python SDK (`SdkRunner`)
- **Flow**: Create session ’ Upload files ’ Execute query ’ Download results
- **SDK Location**: `shortcut_sdk/` with `WorkbookClient`
- **Authentication**: API token from Modal secret `executor-secret`
- **Endpoints**:
  - `SPREADJS_EXECUTOR_ENDPOINT` from Modal secret `executor-secret` for client
  - Default agent URL: `https://staging-agent.fundamentalresearch.ai`
- **Scope**: Legacy `start-benchmark` route only

## Migration Benefits
1. **Performance**: No browser overhead, 30-50% faster execution
2. **Cost**: 20-40% reduction in Modal compute (no Chromium instances)
3. **Simplicity**: Cleaner code, easier maintenance
4. **Reliability**: Fewer moving parts, less flaky

## Implementation Plan

### Phase 1: Create SDK Runner (2-3 hours)
**Create**: `benchmarking/runners/sdk_runner.py`

Implement `SdkRunner` class with:
- Same interface as `ShortcutRunner` (returns `ShortcutRunnerResult`)
- Use SDK's `run_agent_with_file()` or `WorkbookClient` directly
- Configuration:
  - `executor_url`: From Modal secret `executor-secret.SPREADJS_EXECUTOR_ENDPOINT`
  - `agent_url`: Default to `https://staging-agent.fundamentalresearch.ai`
  - `timeout`: 45 minutes (match current timeout)

Return structure (`ShortcutRunnerResult`):
- Output file path (Excel file)
- Execution timing data
- Message history via `get_query_data()`
- Share links via `get_query_data()`
- Console logs (if available in API response)

**Key SDK Operations**:
```python
from shortcut_sdk import WorkbookClient, run_agent_with_file

# Initialize client with executor endpoint
client = WorkbookClient(
    executor_url=executor_endpoint,  # from Modal secret
    agent_url="https://staging-agent.fundamentalresearch.ai",
    timeout=45 * 60  # 45 minutes
)

# Run query with file
result = run_agent_with_file(
    client=client,
    file_path=input_file_path,
    query=user_query,
    supplementary_files=supplementary_files
)

# Get additional data (share links, message history)
query_data = client.get_query_data(session_id, query_id)
```

### Phase 2: Update start-benchmark Route (1-2 hours)
**Modify**: `benchmarking/service/routes/start_benchmark.py`

Replace `PlaywrightRunner` instantiation with `SdkRunner`:
- Remove Playwright queue acquisition
- Update Modal secret imports to include `executor-secret`
- Pass `SPREADJS_EXECUTOR_ENDPOINT` to `SdkRunner`
- Remove Playwright-specific configurations

**Modify**: `benchmarking/service/run_benchmark_task.py`

Update task orchestration:
- Replace `PlaywrightRunner` with `SdkRunner`
- Remove Playwright queue management
- Keep same return structure for verification pipeline compatibility
- Adjust timeout settings if needed (SDK should be faster)

### Phase 3: Update Modal Configuration (30 mins)
**Modify**: `benchmarking/service/main.py`

- Remove Playwright queue creation
- Add `executor-secret` to Modal secrets list
- Update Modal image dependencies (ensure SDK is included)
- Remove Playwright-specific Modal configurations

**Environment variables**:
- Use existing Modal secret: `executor-secret.SPREADJS_EXECUTOR_ENDPOINT`
- Default agent URL: `https://staging-agent.fundamentalresearch.ai`

### Phase 4: Observability Adaptation (1 hour)
Adapt current observability features to SDK:

-  **Message history**: Extract from `get_query_data()`
-  **Share links**: Use SDK's `get_query_data()` operation
-  **Timing data**: Use SDK timing information
-  **Console logs**: Extract from API response (if available)
- L **Video recording**: Remove (not applicable)
- L **Network traces**: Remove (not applicable)

Ensure `ShortcutRunnerResult` structure works with:
- Verification pipeline (`programmatic_verification/`)
- Database tracking (`benchmarking/service/database.py`)
- Result visualization routes

### Phase 5: Cleanup (1 hour)
**Remove deprecated code**:
- `benchmarking/runners/playwright_runner.py`
- `benchmarking/runners/browser_utils.py`
- `benchmarking/runners/playwright_handlers.py`
- Playwright queue management code in `main.py`
- Cookie authentication logic (`/data/metadata/cookie/cookie.json` references)

**Update documentation**:
- `benchmarking/docs/task_running/shortcut_details.md`
- Architecture documentation
- Update README if needed

## Key Files

### Create
- `benchmarking/runners/sdk_runner.py` - New SDK-based runner

### Modify
- `benchmarking/service/routes/start_benchmark.py` - Replace Playwright with SDK
- `benchmarking/service/run_benchmark_task.py` - Update runner instantiation
- `benchmarking/service/main.py` - Remove Playwright queue, add executor secret

### Remove
- `benchmarking/runners/playwright_runner.py`
- `benchmarking/runners/browser_utils.py`
- `benchmarking/runners/playwright_handlers.py`

## Implementation Checklist

- [ ] Create `SdkRunner` class with SDK integration
- [ ] Update `start_benchmark.py` to use `SdkRunner`
- [ ] Update `run_benchmark_task.py` to use `SdkRunner`
- [ ] Add `executor-secret` to Modal configuration
- [ ] Remove Playwright queue from `main.py`
- [ ] Test SDK runner with sample benchmarks
- [ ] Validate verification pipeline works with SDK results
- [ ] Remove Playwright runner files
- [ ] Remove Playwright dependencies from Modal image
- [ ] Update documentation

## Risk Mitigation

1. **Observability Loss**: SDK may not provide same debugging info
   - Enhance SDK to expose more internal data if needed
   - Log additional debug information in `SdkRunner`

2. **Breaking Changes**: SDK API might differ from browser behavior
   - Validate output file format matches expectations
   - Test with existing benchmark tasks

3. **Authentication**: API token management
   - Secure Modal secret configuration
   - Test authentication failure scenarios

4. **Verification Pipeline**: Ensure compatibility
   - Validate programmatic verification works with SDK outputs
   - Check database tracking captures all necessary data

## Success Metrics

- **Performance**: 30-50% reduction in execution time
- **Cost**: 20-40% reduction in Modal compute costs
- **Reliability**: e95% success rate (match or exceed Playwright)
- **Maintenance**: Reduced code complexity, easier debugging

## Timeline

- **Development**: 5-7 hours
- **Validation**: 1-2 hours manual testing
- **Total**: 1-2 days for complete migration

## SDK Reference

### Key SDK Components
- `WorkbookClient` - Main client for API communication
- `run_agent_with_file()` - Convenience function for full workflow
- `run_agent_query()` - Execute query on existing session
- `get_query_data()` - Retrieve share links, message history
- `WorkbookClientConfig` - Client configuration

### Example Usage
```python
from shortcut_sdk import WorkbookClient

# Initialize client
client = WorkbookClient(
    executor_url=os.environ["SPREADJS_EXECUTOR_ENDPOINT"],
    agent_url="https://staging-agent.fundamentalresearch.ai",
    timeout=2700  # 45 minutes in seconds
)

# Create session and upload file
session_id = client.create_session()
client.upload_file(session_id, file_path)

# Run query
query_id = client.run_query(session_id, user_query)

# Wait for completion and download
output_path = client.download_output(session_id, query_id)

# Get additional data
query_data = client.get_query_data(session_id, query_id)
share_link = query_data.get("share_link")
messages = query_data.get("messages", [])
```

## Notes

- This migration targets **only** the legacy `start-benchmark` route
- No backward compatibility with Playwright needed
- No test writing required - manual validation only
- Focus on clean, straightforward SDK implementation
