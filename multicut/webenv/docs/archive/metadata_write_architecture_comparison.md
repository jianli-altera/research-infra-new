# Metadata Write Architecture Comparison

## Question
Should the session_api (scheduling service) POST to sandbox's `/write_metadata` endpoint, or should the sandbox service write metadata files directly?

## Current Implementation (Approach A)
**Session API → HTTP POST → Sandbox `/write_metadata` endpoint**

```
session_api.py:
  create_session()
    → POST /start_session to sandbox
    → POST /write_metadata to sandbox ✓

  delete_session()
    → POST /write_metadata to sandbox ✓
    → terminate VM
```

## Alternative (Approach B)
**Sandbox service writes metadata directly during lifecycle events**

```
spreadjs_env_app.py:
  start_session()
    → write_session_metadata() directly ✓

  stop_session()
    → write_session_metadata() directly ✓
```

---

## Comparison

### Approach A: Session API calls sandbox endpoint (Current)

**Pros:**
- ✅ **Centralized control**: session_api owns the session lifecycle and metadata
- ✅ **Consistent session_data**: session_api has the authoritative session_data (vm_id, tunnel_url, etc.)
- ✅ **Works even if sandbox fails early**: Can write metadata even if VM crashes before completing initialization
- ✅ **Easy to add metadata writes**: Just add POST calls without modifying sandbox code
- ✅ **Separation of concerns**: session_api orchestrates, sandbox executes

**Cons:**
- ❌ **Extra HTTP call overhead**: Additional network round-trip
- ❌ **Requires sandbox to be alive**: If VM is dead, can't write metadata (but session_api could handle this)
- ❌ **Timeout handling**: Need to handle network failures gracefully
- ❌ **Duplication**: session_data needs to be serialized and sent over HTTP

---

### Approach B: Sandbox writes metadata directly

**Pros:**
- ✅ **No HTTP overhead**: Direct file I/O, no network calls
- ✅ **Simpler**: Fewer moving parts, no endpoint needed
- ✅ **Works in all sandbox states**: Even if tunnel fails, sandbox can still write
- ✅ **More accurate file list**: Sandbox knows exactly what files exist at that moment

**Cons:**
- ❌ **Incomplete session_data**: Sandbox doesn't have vm_id, tunnel_url, or other orchestration details
- ❌ **Lifecycle coupling**: Sandbox must know when to write metadata (mixing concerns)
- ❌ **Can't write metadata if VM terminates early**: If sandbox crashes during startup, no metadata
- ❌ **Harder to track "deleted" status**: session_api wants to write metadata with status="deleted", but sandbox is being killed
- ❌ **Volume commit timing**: Need explicit volume.commit() calls, easy to forget

---

## Key Architectural Questions

### 1. Who owns the session metadata?
- **session_api owns it**: Has vm_id, tunnel_url, created_at, is_alive status
- **sandbox only knows**: local files, browser state, recording paths

**Verdict**: session_api is the source of truth for session metadata

### 2. When do we need to write metadata?
- **On creation**: After session becomes active (session_api knows this)
- **On deletion**: Before VM termination (session_api orchestrates this)
- **On error**: When sandbox crashes (sandbox can't write if crashed)

**Verdict**: session_api is best positioned to track lifecycle events

### 3. What if the sandbox is dead/unreachable?
- **Approach A**: session_api can't POST to dead sandbox (current workaround: try-except with warning)
- **Approach B**: Can't write at all if sandbox is dead

**Verdict**: Tie - both have issues with dead VMs

### 4. Performance implications?
- **Approach A**: ~10-30ms HTTP POST overhead per metadata write (2 writes per session = 20-60ms total)
- **Approach B**: ~1-5ms file I/O overhead

**Verdict**: Approach B is faster, but difference is negligible for session creation/deletion

---

## Hybrid Approach (Approach C)
**Best of both worlds?**

```python
# session_api.py
async def create_session():
    # ... create VM and start session ...

    # Pass full session_data to sandbox during initialization
    await http_client.post(
        f"{tunnel_url}/start_session",
        json={
            "session_id": session_id,
            "session_data": session_data,  # Include all metadata
            ...
        }
    )
    # Sandbox writes metadata internally during start_session

# spreadjs_env_app.py
async def start_session(request):
    # ... setup browser ...

    # Write metadata immediately after successful setup
    if hasattr(request, 'session_data'):
        write_session_metadata(session_id, request.session_data)

    sessions[session_id]["status"] = "active"
```

**Pros:**
- ✅ No extra HTTP endpoint needed
- ✅ session_api still provides authoritative data
- ✅ Sandbox writes locally (faster, no network)
- ✅ Metadata written as part of lifecycle

**Cons:**
- ❌ Can't write metadata on deletion if VM is terminated
- ❌ Still need fallback for error cases
- ❌ Requires changing start_session request schema

---

## Recommendation

### Short term (Current PR):
**Keep Approach A** - session_api calls `/write_metadata` endpoint

**Rationale:**
1. session_api has complete session_data (vm_id, tunnel_url, etc.)
2. Handles session deletion metadata correctly (status="deleted" before VM termination)
3. HTTP overhead is negligible compared to VM creation time (~60s)
4. Separation of concerns: orchestration vs execution
5. Already implemented and working

**Trade-off accepted:**
- Extra HTTP call is acceptable given the benefits of centralized control
- Network failures are handled gracefully (warning logs, non-blocking)

### Long term optimization:
Consider **Approach C (Hybrid)** if:
- We need to track more granular events (checkpoints, errors, etc.)
- We want to reduce HTTP calls for performance
- We build a proper event system where sandbox emits events that session_api subscribes to

---

## Current Implementation Assessment

**Is the current approach correct?**

**Yes**, for these reasons:

1. **Correct ownership**: session_api owns session lifecycle and orchestration data
2. **Handles edge cases**: Can write metadata even if sandbox fails to start completely
3. **Deletion tracking**: Properly writes status="deleted" before VM termination
4. **Graceful degradation**: Try-except with warnings means metadata write failures don't break sessions
5. **Clear boundaries**: session_api = orchestration, sandbox = execution

**The HTTP overhead is a reasonable trade-off for architectural clarity.**

---

## What Would Need to Change for Approach B?

If we wanted sandbox to write metadata directly:

1. **Pass full session_data to sandbox**: Include vm_id, tunnel_url in start_session request
2. **Add lifecycle hooks**: Sandbox needs to know when to write (start, stop, error)
3. **Volume commit strategy**: Explicit volume.commit() after writes
4. **Deletion metadata**: How to write status="deleted" when VM is being terminated?
5. **Error handling**: What if sandbox crashes before writing?

**These changes add complexity without clear benefits.**

---

## Conclusion

**The current implementation (Approach A) is correct and should be kept.**

The session_api POST to `/write_metadata` provides:
- Centralized control over session lifecycle
- Complete session metadata (orchestration + execution details)
- Proper handling of deletion and error states
- Clear separation of concerns

The HTTP overhead (~30ms per call) is negligible compared to session creation time (~60s) and provides architectural benefits that outweigh the performance cost.
