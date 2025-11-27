# Status Management Refactor

## Problem

The system was experiencing a data consistency bug where `status_by_execution_id` in the `ocean_benchmark_runs` table became out of sync with the `executions` table (the source of truth). This caused:

- Scale-down webhooks not firing when benchmarks completed
- Incorrect status displayed in UI
- Status calculations based on stale cached data

**Example**: The executions table correctly showed all executions as "completed", but `status_by_execution_id` map still showed 7 as "agent_running" and 16 as "verifying", preventing the benchmark from being marked as completed.

## Phase 1: Hybrid Approach (Current Implementation)

**Status**: ✅ Completed

**Approach**: Query the `executions` table as the source of truth for all status calculations, while maintaining the `status_by_execution_id` map for backward compatibility.

### Key Changes

1. **New Method**: `_get_execution_statuses_from_db(benchmark_run_id)`
   - Queries `executions` table directly
   - Returns fresh status map: `{execution_id: status}`
   - This is now the PRIMARY source of truth

2. **Updated**: `update_execution_status()`
   - After updating `executions` table, queries fresh statuses via `_get_execution_statuses_from_db()`
   - Calculates overall status using fresh data (not cached map)
   - Writes computed map to `status_by_execution_id` for UI compatibility

3. **Updated**: `bulk_update_execution_status()`
   - Same pattern as above
   - Queries fresh statuses after bulk updates
   - Calculates overall status from fresh data
   - Writes computed map for backward compatibility

### Benefits

- ✅ Eliminates sync issues - status calculations always query source of truth
- ✅ Maintains backward compatibility - UI can still read `status_by_execution_id`
- ✅ Fixes completion detection - benchmarks correctly transition to COMPLETED
- ✅ Non-breaking change - no UI changes required

### Note on Webhook Integration

This PR focuses solely on the status consistency fix. Webhook triggering for auto-scaling will be integrated in the scaling branch, which will build on top of this foundation by detecting the COMPLETED status transition.

### Important Note

The `status_by_execution_id` map is now **write-only for backward compatibility**. It should never be trusted for logic calculations. All status calculations query the `executions` table directly.

## Phase 2: Full Computed Field (Future Plan)

**Status**: 🔜 Planned

**Approach**: Remove the `status_by_execution_id` denormalized map entirely and have the UI query the `executions` table directly.

### Proposed Changes

1. **Backend API**: Add endpoint to query execution statuses by benchmark_run_id
   ```python
   GET /api/benchmark-runs/{run_id}/execution-statuses
   ```

2. **UI Migration**: Update UI to call new endpoint instead of reading `status_by_execution_id`

3. **Database Cleanup**: Remove `status_by_execution_id` column from `ocean_benchmark_runs`

4. **Code Cleanup**: Remove all `status_by_execution_id` write logic from `StatusManager`

### Benefits

- 🎯 Single source of truth - no more denormalized data to manage
- 🎯 Simpler codebase - no dual-write logic
- 🎯 Guaranteed consistency - impossible to have sync issues
- 🎯 Better data model - computed fields always reflect current state

### Migration Path

Phase 1 sets us up perfectly for Phase 2 because:
- All backend logic already queries `executions` table
- `status_by_execution_id` is already treated as write-only cache
- UI is the only consumer of the cached map
- Once UI migrates to new endpoint, we can safely remove the column

## Files Modified

- `fundamental-ocean/fundamental_ocean/db/status_manager.py`: Core status management refactor
- Module docstring updated to document new behavior
- Added `_get_execution_statuses_from_db()` method
- Updated `update_execution_status()` to query fresh statuses
- Updated `bulk_update_execution_status()` to query fresh statuses
- Added webhook trigger logic on COMPLETED transition

## Testing

To verify the fix works:

1. Run a benchmark with multiple executions
2. Verify all executions complete successfully
3. Check that benchmark transitions to COMPLETED status
4. Verify scale-down webhook fires
5. Confirm agent service scales back to baseline instances

## References

- Original issue: Scale-down webhook not firing due to stale status map
- Root cause: Dual-write system with denormalized data got out of sync
- Solution: Make `executions` table the single source of truth for calculations
