# Automation API Backwards Compatibility Plan

## Summary

This plan outlines how to integrate the new `window.shortcutAutomation` API (from PR #333) while maintaining backwards compatibility with older frontend versions that don't support this API.

## Background

PR #333 introduces a cleaner automation approach using `window.shortcutAutomation` API for:
1. **File Upload**: `window.shortcutAutomation.loadFile(url)` - replaces manual file chooser
2. **File Download**: `window.shortcutAutomation.download()` - replaces clicking download buttons
3. **Code Execution**: `window.shortcutAutomation.executeCode(code)` - new direct execution endpoint

The new approach is cleaner and more reliable, but requires a specific frontend version that exposes `window.shortcutAutomation`.

## Problem

Currently, PR #333 directly replaces the existing implementation. If we deploy this, sessions using older frontend versions will break because `window.shortcutAutomation` won't exist.

## Solution: Feature Detection with Graceful Fallback

Instead of configuration flags (which would require manual maintenance and deployment coordination), we use **runtime feature detection**:

1. **Detect API availability** at session start
2. **Store capability flag** in session state
3. **Route to appropriate implementation** based on capability

This approach is:
- **Automatic**: No manual configuration needed
- **Robust**: Works with any frontend version
- **Simple**: Minimal code changes

## Implementation Strategy

### 1. API Detection at Session Start

**Location**: `spreadjs_env_app.py:start_session()`

After page loads, detect if `window.shortcutAutomation` exists:

```python
# After page.goto() and wait_for_loading()
has_automation_api = await page.evaluate("""
    () => typeof window.shortcutAutomation !== 'undefined'
""")

sessions[request.session_id]["has_automation_api"] = has_automation_api
logging.info(f"Session {request.session_id}: automation API available = {has_automation_api}")
```

### 2. Conditional File Upload

**Location**: `spreadjs_env_app.py:start_session()` (file upload section)

```python
if sessions[request.session_id]["has_automation_api"]:
    # New way: use shortcutAutomation API
    await _upload_file_automation_api(page, request.init_file_url)
else:
    # Legacy way: use file chooser
    await file_upload(page, request.init_file_url, data_dir=data_dir)
```

**New function** in `browser_utils.py`:
```python
async def _upload_file_automation_api(page: Page, file_url: str):
    """Upload file using window.shortcutAutomation.loadFile() API"""
    result = await page.evaluate(
        """
        async (url) => {
            return await window.shortcutAutomation.loadFile(url);
        }
        """,
        file_url
    )
    if not result.get("success"):
        raise Exception(f"Failed to upload file: {result.get('error')}")
```

### 3. Conditional File Download

**Location**: `download_utils.py:download_and_save_xlsx()`

```python
async def download_and_save_xlsx(
    session_id: str,
    page: Page,
    data_dir: str,
    sessions: Dict,
    validate_strict: bool = False,
) -> Optional[str]:
    """Download xlsx file using either automation API or legacy method"""

    # Check if automation API is available
    has_automation_api = sessions[session_id].get("has_automation_api", False)

    try:
        if has_automation_api:
            # New way: use shortcutAutomation.download()
            file_bytes, file_name = await _download_file_automation_api(page, session_id)
        else:
            # Legacy way: validate button and click
            if not await validate_download_button(page, session_id, sessions, raise_on_error=validate_strict):
                return None
            download = await perform_xlsx_download(session_id, page)
            # Read download object to bytes
            file_bytes = await download.path().read_bytes()
            file_name = f"checkpoint_{session_id}.xlsx"

        # Common save logic
        os.makedirs(data_dir, exist_ok=True)
        timestamp = int(time.time())
        xlsx_path = os.path.join(data_dir, f"checkpoint_{timestamp}.xlsx")
        with open(xlsx_path, "wb") as f:
            f.write(file_bytes)

        logging.info(f"xlsx file saved to {xlsx_path}")
        return xlsx_path
    except Exception as e:
        # Error handling remains the same
        ...
```

**New helper function** (from PR #333):
```python
async def _download_file_automation_api(page: Page, session_id: str) -> Tuple[bytes, str]:
    """Download file using window.shortcutAutomation.download() API"""
    result = await page.evaluate(
        """
        async () => {
            const result = await window.shortcutAutomation.download();
            if (!result.success) {
                return result;
            }
            const arrayBuffer = await result.file.arrayBuffer();
            return {
                success: true,
                fileName: result.fileName,
                fileData: Array.from(new Uint8Array(arrayBuffer))
            };
        }
        """
    )

    if not result.get("success"):
        error_msg = result.get("error", "Unknown error during download")
        raise Exception(error_msg)

    file_bytes = bytes(result["fileData"])
    file_name = result.get("fileName", f"checkpoint_{session_id}.xlsx")

    return file_bytes, file_name
```

### 4. Conditional Code Execution Endpoint

**Location**: `spreadjs_env_app.py` (new endpoint)

```python
class ExecuteCodeRequest(BaseModel):
    code: str

@app.post("/sessions/{session_id}/execute_code")
async def execute_code(session_id: str, request: ExecuteCodeRequest):
    """Execute code directly (requires automation API support)"""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = sessions[session_id]

    # Check if automation API is available
    if not session.get("has_automation_api", False):
        raise HTTPException(
            status_code=400,
            detail="Direct code execution not supported. This session uses an older frontend version. Please use the agent proxy API (/agents/{session_id}/events) instead."
        )

    page: Page = session["page"]

    try:
        result = await page.evaluate(
            """
            async (code) => {
                return await window.shortcutAutomation.executeCode(code);
            }
            """,
            request.code
        )

        if not result.get("success"):
            error_msg = result.get("error", "Unknown error during execution")
            raise HTTPException(status_code=400, detail=error_msg)

        return {
            "content": result.get("content"),
            "artifact": result.get("artifact"),
        }
    except HTTPException:
        raise
    except Exception as e:
        logging.error(f"Error executing code for {session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))
```

### 5. Authentication Setup (from PR #333)

**Location**: `constants.py`

Add new environment variables:
```python
import dotenv
dotenv.load_dotenv()

BETTER_AUTH_TOKEN = os.getenv("BETTER_AUTH_TOKEN")
VERCEL_BYPASS_HEADER = os.getenv("VERCEL_BYPASS_HEADER")
```

**Location**: `spreadjs_env_app.py:_setup_authentication()`

Update to include better-auth token:
```python
async def _setup_authentication(context, page, api_url, better_auth_token):
    """Set up authentication cookies and headers"""
    # Set Vercel protection bypass header
    await context.set_extra_http_headers({
        "x-vercel-protection-bypass": VERCEL_BYPASS_HEADER,
        "x-vercel-set-bypass-cookie": "true",
    })

    # Set better-auth session cookie if token provided
    if better_auth_token:
        cookies = [{
            "name": "better-auth.session_token",
            "value": better_auth_token,
            "domain": get_domain(api_url),
            "path": "/",
            "httpOnly": False,
            "secure": False,
        }]
        await context.add_cookies(cookies)
```

Update call site:
```python
# In start_session()
from webenv.constants import BETTER_AUTH_TOKEN
await _setup_authentication(context, page, request.api_url, BETTER_AUTH_TOKEN)
```

## File Changes Summary

### Modified Files

1. **`shortcut_webenv/webenv/constants.py`**
   - Add `BETTER_AUTH_TOKEN` and `VERCEL_BYPASS_HEADER` env vars
   - Load dotenv

2. **`shortcut_webenv/webenv/server/spreadjs_env_app.py`**
   - Add automation API detection in `start_session()`
   - Add conditional file upload logic
   - Update `_setup_authentication()` signature and implementation
   - Add new `/sessions/{session_id}/execute_code` endpoint

3. **`shortcut_webenv/webenv/server/browser_utils.py`**
   - Add `_upload_file_automation_api()` helper function
   - Keep existing `file_upload()` for legacy support

4. **`shortcut_webenv/webenv/server/download_utils.py`**
   - Add `_download_file_automation_api()` helper function
   - Update `download_and_save_xlsx()` to conditionally use new or legacy method
   - Keep legacy functions (`validate_download_button`, `perform_xlsx_download`) for backwards compatibility

### New Documentation

5. **`shortcut_webenv/docs/api/external.md`**
   - Add documentation for new `/sessions/{session_id}/execute_code` endpoint
   - Update download endpoint docs to mention it works with both methods
   - Add note about automation API compatibility

## Testing Strategy

### 1. Test with New Frontend (automation API available)
- Start session with frontend that has `window.shortcutAutomation`
- Verify file upload uses new API
- Verify file download uses new API
- Test new `/execute_code` endpoint

### 2. Test with Old Frontend (automation API not available)
- Start session with older frontend
- Verify file upload uses legacy file chooser
- Verify file download uses legacy button click
- Verify `/execute_code` endpoint returns 400 with helpful error message

### 3. Mixed Environment Test
- Run sessions with both old and new frontends simultaneously
- Verify each session uses appropriate method

## Migration Path

1. **Phase 1** (Current): Deploy backwards-compatible version
   - All frontend versions work
   - New features available only for compatible frontends
   - No breaking changes

2. **Phase 2** (Future): Frontend fully deployed
   - All sessions use automation API
   - Legacy code paths rarely used but still maintained

3. **Phase 3** (Optional cleanup, 6+ months later):
   - Once confident all production frontends support automation API
   - Remove legacy code paths
   - Simplify implementation

## Why Not Configuration Flags?

Configuration flags were considered but rejected because:

1. **Deployment coupling**: Would require coordinating backend config changes with frontend deployments
2. **Error-prone**: Manual flags can get out of sync with actual frontend capabilities
3. **Maintenance burden**: Need to track which environments use which flags
4. **Migration complexity**: Hard to transition gradually

Feature detection is superior because:
- **Zero configuration**: Works automatically
- **Always correct**: Reflects actual runtime capabilities
- **Gradual migration**: Different frontends can migrate independently
- **No deployment coordination**: Backend works with all frontend versions

## Non-Goals

- **Not changing the agent proxy API**: The existing event-based API (`/agents/{session_id}/events`) remains unchanged and continues to work for all frontend versions
- **Not requiring frontend changes**: Older frontends continue to work without modification
- **Not adding complex feature flags**: Keep it simple with runtime detection

## Success Criteria

1. Sessions with new frontend use automation API for better reliability
2. Sessions with old frontend continue working with legacy methods
3. No breaking changes to existing API contracts
4. Clear error messages when incompatible features are used
5. Code remains maintainable (not over-engineered)
