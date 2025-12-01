# Plan: Merge agent_proxy and webenv into Single Deployable Sandbox

## Executive Summary

Currently, `multicut/agent_proxy` and `webenv` are deployed as two separate Modal sandboxes. This plan merges them into a single sandbox where:
- The Playwright browser environment and agent communication routes run in the same container
- Playwright connects to `localhost:8000` for agent API calls (itself)
- Single deployment reduces complexity, latency, and costs

## Current Architecture

### agent_proxy (multicut/agent_proxy/)
**Purpose**: Provides agent communication endpoints for AI agents

**Key Files**:
- [`modal_deployment.py`](multicut/agent_proxy/modal_deployment.py) - Modal deployment as "agent-proxy" app
- [`proxy_app.py`](multicut/agent_proxy/proxy_app.py) - FastAPI app setup
- [`agent_routes.py`](multicut/agent_proxy/agent_routes.py) - Route handlers for `/agents/*` and `/runs/*`
- [`modal_data.py`](multicut/agent_proxy/modal_data.py) - Image building

**API Routes**:
- `/agents/` - Server info
- `/agents/whoami` - User authentication
- `/agents/{tool_call_id}/exec` - Tool execution (POST/GET)
- `/agents/{checkpoint_id}/checkpoint` - Checkpoint management (GET/POST)
- `/agents/upload` - File uploads
- `/agents/{client_id}/events` - SSE event streaming (GET/POST)
- `/runs/stream` - Agent execution streaming

**Infrastructure**:
- Modal.Dict for state: `agent-tool-results`, `agent-custom-events`, `agent-checkpoints`, `agent-user-files`
- Modal.Queue for events: `agent-custom-events-queue`
- Lightweight FastAPI server (no browser)

### webenv (shortcut_webenv/webenv/)
**Purpose**: Browser automation for SpreadJS sessions

**Key Files**:
- [`cli/modal_session_deployment.py`](shortcut_webenv/webenv/cli/modal_session_deployment.py) - Deploys "spreadsheet-session-api"
- [`server/session_api.py`](shortcut_webenv/webenv/server/session_api.py) - Orchestrates Modal sandboxes
- [`server/spreadjs_env_app.py`](shortcut_webenv/webenv/server/spreadjs_env_app.py) - **Runs inside each sandbox** with Playwright
- [`server/modal_utils.py`](shortcut_webenv/webenv/server/modal_utils.py) - Modal image/volume configuration
- [`server/browser_utils.py`](shortcut_webenv/webenv/server/browser_utils.py) - Playwright utilities

**API Routes (spreadjs_env_app.py)**:
- `/start_session` - Initialize browser with spreadsheet
- `/user_input` - Submit user queries
- `/download_checkpoint` - Get current spreadsheet state
- `/stop_session` - Terminate session
- `/write_metadata` - Track session metadata
- `/health` - Health check
- `/sessions` - List active sessions

**API Routes (session_api.py)**:
- `/sessions` - Create/list/delete sessions (orchestration layer)
- `/vms` - Create VM infrastructure

**Current Flow**:
1. `session_api.py` creates Modal Sandbox running `spreadjs_env_app.py`
2. Sandbox receives `agent_url` parameter (e.g., `https://longcut-xkfx.onrender.com/`)
3. Playwright browser connects to external agent_url for API calls
4. Browser loads SpreadJS frontend with query param `apiUrl={agent_url}`

## Problem Statement

**Two separate deployments create**:
1. Network latency between browser and agent API
2. Increased infrastructure costs (two containers)
3. Deployment complexity (two apps to maintain)
4. External dependency (agent_proxy must be deployed separately)

## Proposed Solution

### Merge Strategy: Single Unified Sandbox

Create a **single FastAPI application** that combines:
- All Playwright browser automation routes (from `spreadjs_env_app.py`)
- All agent communication routes (from `agent_routes.py`)
- Runs on port 8000 with browser connecting to `localhost:8000`

### Architecture Changes

```
BEFORE:
┌─────────────────────┐      HTTP       ┌─────────────────────┐
│  webenv sandbox     │  ─────────────> │  agent_proxy        │
│  (Playwright)       │                 │  (agent routes)     │
│  Port 8000          │                 │  Separate deploy    │
└─────────────────────┘                 └─────────────────────┘

AFTER:
┌─────────────────────────────────────┐
│  merged sandbox                     │
│  ┌──────────────┐  ┌──────────────┐ │
│  │ Playwright   │  │ Agent routes │ │
│  │ browser      │──│ /agents/*    │ │ (localhost:8000)
│  │              │  │ /runs/*      │ │
│  └──────────────┘  └──────────────┘ │
│  Single container - Port 8000       │
└─────────────────────────────────────┘
```

## Implementation Plan

### Step 1: Merge FastAPI Applications

**File**: Create new `shortcut_webenv/webenv/server/unified_app.py` (or modify `spreadjs_env_app.py`)

**Actions**:
1. Import agent routers from `multicut.agent_proxy.agent_routes`:
   - `agent_router` (prefix `/agents`)
   - `run_router` (prefix `/runs`)

2. Import existing spreadjs routes (already in `spreadjs_env_app.py`)

3. Merge CORS middleware configurations:
   - Combine allowed origins from both `proxy_app.py` and implicitly from webenv
   - Ensure both browser and agent clients can access

4. Include both routers in single FastAPI app:
   ```python
   app = FastAPI(lifespan=lifespan)  # Keep Playwright lifecycle
   app.include_router(agent_router)   # From agent_proxy
   app.include_router(run_router)     # From agent_proxy
   # Keep existing spreadjs routes as direct endpoints
   ```

5. Ensure Modal.Dict and Modal.Queue are initialized (from agent_routes.py):
   - `tool_results_dict`
   - `custom_events_dict`
   - `checkpoint_dict`
   - `user_files_dict`
   - `custom_events_queue`

**Reference Files**:
- Source: [`multicut/agent_proxy/proxy_app.py`](multicut/agent_proxy/proxy_app.py) (lines 1-39)
- Source: [`multicut/agent_proxy/agent_routes.py`](multicut/agent_proxy/agent_routes.py) (lines 32-47 for Modal resources)
- Target: [`shortcut_webenv/webenv/server/spreadjs_env_app.py`](shortcut_webenv/webenv/server/spreadjs_env_app.py)

### Step 2: Update Agent URL to Localhost

**File**: `shortcut_webenv/webenv/server/spreadjs_env_app.py`

**Changes in `StartSessionRequest` model** (line 178):
```python
class StartSessionRequest(BaseModel):
    session_id: str
    input_file_uri: str
    frontend_url: str
    agent_url: str = "http://localhost:8000"  # Changed default to localhost
    record_video: bool = True
    video_dir: str = "session_videos"
    vercel_bypass_header: Optional[str] = None
```

**Changes in `start_session` endpoint** (line 305):
```python
from getpass import getuser
query_params = {
    "apiUrl": "http://localhost:8000",  # Always use localhost, ignore request.agent_url
    "clientId": request.session_id,
    "bypassToken": getuser(),
}
```

**Rationale**: Browser runs in same container as agent routes, so it should always connect to itself.

### Step 3: Update Modal Deployment Configuration

**File**: `shortcut_webenv/webenv/server/modal_utils.py`

**Actions**:
1. Update `build_sandbox_image()` to include agent_proxy dependencies:
   - Add `multicut.agent_proxy` as local Python source
   - Merge pyproject.toml dependencies from both packages

2. Ensure image includes:
   - Playwright + chromium (already included)
   - FastAPI dependencies (already included)
   - Agent proxy dependencies (orjson, modal client libraries, etc.)

**Reference**:
- [`multicut/agent_proxy/pyproject.toml`](multicut/agent_proxy/pyproject.toml) - Dependencies to merge
- [`shortcut_webenv/webenv/pyproject.toml`](shortcut_webenv/webenv/pyproject.toml) - Current dependencies
- [`shortcut_webenv/webenv/server/modal_utils.py`](shortcut_webenv/webenv/server/modal_utils.py) - Image building function

### Step 4: Update Session API Orchestration

**File**: `shortcut_webenv/webenv/server/session_api.py`

**Changes in `_create_vm_internal`** (line 169):
- Ensure sandbox starts with unified app: `webenv.server.unified_app:app` (or updated `spreadjs_env_app:app`)

**Changes in `SessionCreateRequest`** (line 126):
```python
class SessionCreateRequest(BaseModel):
    session_id: str
    spreadsheet_type: str = "spreadjs"
    vm_id: Optional[str] = None
    init_file_url: Optional[str] = None
    api_url: str = "https://pr-sc-2442.shortcut.ai"
    agent_url: str = "http://localhost:8000"  # Changed default
    port: int = 8000
    timeout: int = 12 * 60 * 60
    cpu: int = 3
    memory: int = 2048
```

**Changes in `create_session`** (line 326-330):
- The `agent_url` passed to sandbox should always be `localhost:8000`
- Can still accept external `agent_url` in request for backwards compatibility, but override it internally

**Reference**:
- [`shortcut_webenv/webenv/server/session_api.py`](shortcut_webenv/webenv/server/session_api.py) lines 196-211 (sandbox creation)
- [`shortcut_webenv/webenv/server/session_api.py`](shortcut_webenv/webenv/server/session_api.py) lines 324-335 (start_session call)

### Step 5: Update or Create New Deployment Script

**Option A**: Modify existing deployment
- File: [`shortcut_webenv/webenv/cli/modal_session_deployment.py`](shortcut_webenv/webenv/cli/modal_session_deployment.py)
- Keep "spreadsheet-session-api" app name
- Update image building to include agent_proxy sources

**Option B**: Create new deployment (recommended for clarity)
- File: `shortcut_webenv/webenv/cli/modal_unified_deployment.py`
- New app name: "unified-spreadsheet-agent-api"
- Clean separation from old deployment

**Actions**:
1. Build unified image with both webenv and agent_proxy sources
2. Add `add_local_python_source` for `multicut.agent_proxy`
3. Keep vercel_secret, webenv and webenv_volume
4. Update ASGI app reference to unified app

**Reference**:
- [`shortcut_webenv/webenv/cli/modal_session_deployment.py`](shortcut_webenv/webenv/cli/modal_session_deployment.py) (lines 28-47 for image building)
- [`multicut/agent_proxy/modal_deployment.py`](multicut/agent_proxy/modal_deployment.py) (lines 9-20 for agent_proxy config)

### Step 6: Testing Strategy

**Unit Tests**:
1. Test merged FastAPI app has all routes:
   - Browser routes: `/start_session`, `/user_input`, `/download_checkpoint`, `/stop_session`, `/health`
   - Agent routes: `/agents/whoami`, `/agents/{id}/exec`, `/agents/{id}/checkpoint`, `/agents/upload`, `/agents/{id}/events`

2. Test Modal resources are accessible:
   - Modal.Dict operations work
   - Modal.Queue operations work

**Integration Tests**:
1. Deploy to Modal staging/dev environment
2. Create a session via `/sessions` endpoint
3. Verify sandbox starts with both route sets available
4. Test `/start_session` with `agent_url=http://localhost:8000`
5. Verify Playwright browser can connect to `http://localhost:8000/agents/whoami`
6. Test full workflow:
   - Start session
   - Submit user query (`/user_input`)
   - Verify agent routes receive requests from browser
   - Download checkpoint
   - Stop session

**Health Checks**:
- `/health` endpoint should report browser status AND agent route availability
- Session API's tunnel health check should verify both route sets respond

### Step 7: Deployment

**Commands**:
```bash
# Deploy unified service
modal deploy shortcut_webenv/webenv/cli/modal_unified_deployment.py

# Or update existing deployment
modal deploy shortcut_webenv/webenv/cli/modal_session_deployment.py
```

**Verification**:
1. Check Modal dashboard for running app
2. Hit `/health` endpoint
3. Create test session
4. Verify logs show both Playwright and agent route initialization

## Files to Modify

### Required Changes:
1. ✅ **`shortcut_webenv/webenv/server/spreadjs_env_app.py`**
   - Merge agent routes
   - Update agent_url default to localhost
   - Add Modal.Dict/Queue initialization

2. ✅ **`shortcut_webenv/webenv/server/modal_utils.py`**
   - Add agent_proxy sources to image
   - Merge dependencies

3. ✅ **`shortcut_webenv/webenv/server/session_api.py`**
   - Update default agent_url to localhost
   - Ensure sandbox creation uses unified app

4. ✅ **`shortcut_webenv/webenv/cli/modal_session_deployment.py`** (or create new unified_deployment.py)
   - Update image building
   - Add agent_proxy sources

### Optional/Reference:
- **`multicut/agent_proxy/modal_deployment.py`** - Can be kept for reference or removed
- **`multicut/agent_proxy/proxy_app.py`** - Keep for reference, routes moved to unified app

## Benefits

### Technical:
- **Zero network latency** between browser and agent API (localhost)
- **Single deployment** reduces complexity
- **Consolidated logs** - easier debugging
- **Shared state** - Modal.Dict/Queue in same container

### Operational:
- **Lower costs** - One Modal sandbox instead of two
- **Simpler CI/CD** - One deployment pipeline
- **Fewer failure points** - No external dependency between services

### Performance:
- **Faster agent calls** - No HTTP round-trip overhead
- **More reliable** - No network failures between components

## Risks & Mitigations

### Risk 1: Port Conflicts
**Issue**: Both services running on same port
**Mitigation**: FastAPI routers with different prefixes prevent conflicts (`/agents/*` vs direct `/start_session`)

### Risk 2: Resource Contention
**Issue**: Browser + agent routes compete for CPU/memory
**Mitigation**: Modal sandbox already allocated 3 CPU cores (line 139 in session_api.py), sufficient for both

### Risk 3: CORS Issues
**Issue**: Merged CORS config might break existing clients
**Mitigation**: Combine allow_origins from both apps, ensure all existing origins preserved

### Risk 4: Modal.Dict/Queue Access
**Issue**: Modal resources might have namespace conflicts
**Mitigation**: Agent_proxy already uses prefixed names (`agent-*`), no conflicts with webenv

### Risk 5: Backwards Compatibility
**Issue**: Existing code might expect separate deployments
**Mitigation**: Keep agent_url parameter for API compatibility, override internally to localhost

## Rollback Plan

1. Keep `multicut/agent_proxy/modal_deployment.py` functional
2. Deploy unified service with new app name first (don't replace existing)
3. Test with subset of traffic
4. If issues arise, point back to separate deployments
5. Session API can support both modes via environment variable

## Success Criteria

- [ ] Single Modal app runs both browser and agent routes
- [ ] Playwright successfully connects to `localhost:8000/agents/*`
- [ ] All existing webenv API routes still work
- [ ] All existing agent_proxy API routes still work
- [ ] Integration tests pass
- [ ] No increase in error rates
- [ ] Latency improves for agent API calls from browser

## Timeline Estimate

- Step 1-2 (Merge apps + localhost): **2-3 hours**
- Step 3-4 (Update deployment config): **1-2 hours**
- Step 5 (Create deployment script): **1 hour**
- Step 6 (Testing): **3-4 hours**
- Step 7 (Deploy + verify): **1 hour**

**Total: 1-2 days** for experienced developer familiar with Modal and FastAPI

## Questions for Implementer

1. Should we create new deployment (`modal_unified_deployment.py`) or modify existing?
2. App name preference: Keep "spreadsheet-session-api" or new "unified-spreadsheet-agent-api"?
3. Should we support external `agent_url` via feature flag for backwards compatibility?
4. Should we deprecate and remove `multicut/agent_proxy/modal_deployment.py` immediately or keep for rollback?

## References

- [Modal Sandbox Documentation](https://modal.com/docs/guide/sandbox)
- [FastAPI Multiple Routers](https://fastapi.tiangolo.com/tutorial/bigger-applications/)
- [Playwright Python API](https://playwright.dev/python/docs/api/class-playwright)
- [Agent Proxy README](multicut/agent_proxy/README.md)
- [WebEnv README](shortcut_webenv/webenv/README.md)
