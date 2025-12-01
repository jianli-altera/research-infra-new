# Critical Review of Session API

## Overview
This API manages Modal sandbox sessions for SpreadJS environments. While functional, there are several areas where the API could be more intuitive and user-friendly.

---

## Major Issues

### 1. **Confusing Two-Step vs All-in-One Flow** ✅ PARTIALLY FIXED
The API offers two ways to create sessions:
- `POST /sandboxes` - Creates infrastructure only ✅ **RENAMED**
- `POST /sessions` - Creates infrastructure + initializes browser session

**Status:** ✅ The endpoint has been renamed from `/sessions/sandbox` to `/sandboxes` for better clarity.

**Remaining improvements:**
- Consider renaming `/sessions` to `/sessions/full` or add a `?initialize=true` parameter
- Add a `/sessions/initialize` endpoint to initialize an existing sandbox

### 2. **Inconsistent Naming: session_id vs vm_id vs sandbox_id** ✅ FIXED
The API now uses consistent naming throughout:
- `session_id` - The logical session
- `vm_id` - The VM/infrastructure identifier (consistently used everywhere)

**Status:** ✅ All references to `sandbox_id` have been renamed to `vm_id` for consistency. The API now treats Modal sandboxes as VMs, which is more intuitive.

**Changes made:**
- Renamed `SandboxCreateRequest` → `VMCreateRequest`
- Renamed `SandboxResponse` → `VMResponse`
- Renamed all `sandbox_id` fields to `vm_id` throughout the codebase
- Renamed `/sandboxes` endpoint to `/vms`
- Updated all call sites and documentation

### 3. **Implicit Defaults with External Dependencies**
The `SessionCreateRequest` has hardcoded defaults (lines 109-111):
```python
api_url: str = "https://pr-sc-2442.shortcut.ai"
agent_url: str = "https://longcut-xkfx.onrender.com/"
```

**Problems:**
- These are environment-specific URLs that will change
- Not obvious what these URLs are for without reading code
- Defaults make it easy to accidentally use wrong environment

**Recommendation:**
- Make these required fields (no defaults)
- Add clear documentation about what each URL does
- Consider environment-based configuration instead

### 4. **Status Field Confusion**
Sessions have a `status` field that can be "creating", "active", or "stopped", but:
- There's no "stopped" status ever set in the code
- The API also tracks `is_alive`, `is_healthy`, `is_running`, `sandbox_running` in different endpoints
- It's unclear which field represents the true state

**Recommendation:**
- Define a clear status enum that covers all states
- Consolidate health checks into a single, clear status representation
- Document what each status means

---

## Moderate Issues

### 5. **Poor Error Handling for Async Operations**
When creating a session, if the tunnel isn't healthy, the API returns a 503 "Try again later" (lines 275-279). This forces users to implement retry logic.

**Recommendation:**
- Consider implementing automatic retry with exponential backoff
- Return a more helpful error with specific guidance
- Or make it async: return session immediately in "pending" state and poll for status

### 6. **Missing CRUD Operations**
The API has:
- Create (POST /sessions)
- Read (GET /sessions/{id})
- Delete (DELETE /sessions/{id})
- But no Update/Patch

**Problems:**
- Can't modify session parameters after creation
- Can't stop/pause/resume a session (only delete)

**Recommendation:**
- Add PATCH endpoint to update session configuration
- Add POST /sessions/{id}/stop and /sessions/{id}/resume

### 7. **Endpoint Inconsistency**
- `POST /sessions/{session_id}/download_checkpoint` - Action is part of URL
- Should be `POST /sessions/{session_id}/checkpoint/download` or `GET /sessions/{session_id}/checkpoint` for RESTful consistency

### 8. **Response Model Mismatch**
- `create_session` declares `response_model=SessionResponse` (line 233)
- But actually returns session_data which has many more fields (lines 282-292, 313-316)
- This breaks the contract and makes it hard to know what to expect

**Recommendation:**
- Make SessionResponse match actual response
- Or validate that only declared fields are returned

---

## Minor Issues

### 9. **Documentation Gaps**
- No examples of successful requests/responses
- No explanation of what "spreadsheet_type" does (only "spreadjs" used)
- No guidance on choosing CPU/memory parameters

### 10. **Type Safety Issues**
- `spreadsheet_type: str` should be `Literal["spreadjs", ...]` if only specific values are valid
- `init_file_url: Optional[str]` - unclear what formats are accepted (HTTP? S3? file path?)

### 11. **Hardcoded Values**
- Health check timeout varies (5.0s, 3.0s, 60s, 120s) with no clear rationale
- Max health check attempts = 30 (line 66)
- These should be configurable

### 12. **Health Check Endpoint Returns Wrong Info**
Line 481: `"active_sessions": len(sessions)` returns total sessions, not active ones. Should filter by status.

---

## Security/Operational Concerns

### 13. **No Authentication/Authorization**
The API has no authentication. Anyone can:
- Create unlimited expensive sandboxes
- Delete other users' sessions
- Access session data

### 14. **No Rate Limiting**
Resource-intensive operations (creating sandboxes) have no rate limiting.

### 15. **No Session TTL or Cleanup**
Sessions persist forever unless explicitly deleted. No automatic cleanup of stale sessions.

---

## Positive Aspects

✅ Good async implementation with proper httpx usage
✅ Comprehensive logging throughout
✅ Health check functionality is useful
✅ Waiting for tunnel to be ready before returning (lines 196-198) prevents premature success responses
✅ Pydantic models for request validation

---

## Summary Recommendations

### High Priority
1. ✅ **Rename endpoints** for clarity: `/vms` vs `/sessions` - DONE
2. ✅ **Consolidate identifiers**: Use `vm_id` consistently - DONE
3. **Remove hardcoded defaults** for URLs
4. **Fix response model mismatch**
5. **Add authentication**

### Medium Priority
6. Define clear status/state model
7. Add session management endpoints (stop/resume/update)
8. Implement proper error handling with retries
9. Add rate limiting
10. Add session TTL and auto-cleanup

### Low Priority
11. Improve documentation with examples
12. Add more Literal types for validation
13. Make timeouts/retries configurable
14. Make health endpoint return accurate data

---

## Overall Assessment

**Usability Score: 6.5/10** (improved from 5/10)

The API has been significantly improved with better naming conventions:
- ✅ Clear separation between `/vms` (infrastructure) and `/sessions` (full workflow)
- ✅ Consistent use of `vm_id` throughout
- ⚠️ Still has some issues: hardcoded defaults, response model mismatches, no authentication
- ⚠️ Still needs better discoverability and documentation

**Recommendation:** Continue addressing remaining high-priority issues (hardcoded defaults, authentication) before wider adoption.
