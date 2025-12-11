# Excel Add-in Authentication Architecture

This document explains the 2-phase authentication system for Excel Online add-in automation.

## Overview

The system authenticates with **two services**:
1. **Microsoft (Excel Online)** - Access to Excel workbooks
2. **Shortcut Backend** - Add-in API access via JWT

A 2-phase approach separates one-time setup from repeated development use.

## Architecture Components

```
shortcut_webenv/webenv/
├── cli/excel/
│   └── setup_addin_auth.py    # CLI entry point for Phase 1
├── server/excel/
│   ├── auth_utils.py          # Core auth logic (login, token injection)
│   ├── browser_utils.py       # Browser automation helpers
│   ├── manifest_utils.py      # Manifest loading & customization
│   ├── constants.py           # URLs, paths, browser config
│   └── assets/
│       └── manifest.benchmark.xml  # Add-in manifest template
```

**State Files** (`.auth-excel/`):
- `microsoft_auth.json` - Cookies + localStorage (Playwright format)
- `microsoft_session.json` - sessionStorage (manual handling)

## Phase 1: Create Base Auth State

Run once to establish authenticated state. Requires manual 2FA.

```
┌─────────────────────────────────────────────────────────────────────┐
│ 1. Microsoft Login                                                  │
│    • Navigate to excel.cloud.microsoft                              │
│    • Login with SERVICE_ACCOUNT_EMAIL/PASSWORD                      │
│    • Handle "Stay signed in?" dialog                                │
└─────────────────────────────────────────────────────────────────────┘
                                    ↓
┌─────────────────────────────────────────────────────────────────────┐
│ 2. Upload Manifest via Office UI                                    │
│    • Open new blank workbook                                        │
│    • Click Add-ins → Advanced... → Upload manifest.xml              │
│    • Registers add-in with Office's session management              │
└─────────────────────────────────────────────────────────────────────┘
                                    ↓
┌─────────────────────────────────────────────────────────────────────┐
│ 3. Authenticate Add-in                                              │
│    • POST /api/auth/sign-in/email → session cookie                  │
│    • POST /api/auth/backend-token → JWT                             │
│    • Inject JWT into add-in iframe localStorage as `authToken`      │
└─────────────────────────────────────────────────────────────────────┘
                                    ↓
┌─────────────────────────────────────────────────────────────────────┐
│ 4. Save Complete State                                              │
│    • context.storage_state() → microsoft_auth.json                  │
│    • Manual sessionStorage extraction → microsoft_session.json      │
└─────────────────────────────────────────────────────────────────────┘
```

## Phase 2: Load with Custom URL

Reuses base state, customizes manifest for different source URLs (localhost, staging, etc).

```
┌─────────────────────────────────────────────────────────────────────┐
│ 1. Load Base State                                                  │
│    • Read saved auth files from .auth-excel/                        │
│    • Pass to browser context via storage_state                      │
└─────────────────────────────────────────────────────────────────────┘
                                    ↓
┌─────────────────────────────────────────────────────────────────────┐
│ 2. Customize Manifest                                               │
│    • Replace SourceLocation URLs with custom URL                    │
│    • Add custom origin to AppDomains                                │
│    • Append Vercel bypass tokens if configured                      │
└─────────────────────────────────────────────────────────────────────┘
                                    ↓
┌─────────────────────────────────────────────────────────────────────┐
│ 3. Inject into localStorage                                         │
│    • Store modified manifest at Office's expected key:              │
│      __OSF_UPLOADFILE.Manifest.16.{guid}                            │
│    • Copy authToken from original to new origin                     │
└─────────────────────────────────────────────────────────────────────┘
                                    ↓
┌─────────────────────────────────────────────────────────────────────┐
│ 4. Open Workbook & Add-in                                           │
│    • Navigate to Excel Online (already authenticated)               │
│    • Open add-in (loads from custom source URL)                     │
└─────────────────────────────────────────────────────────────────────┘
```

## Authentication Details

### Microsoft Auth

| Field | Value |
|-------|-------|
| Service | Excel Online (excel.cloud.microsoft) |
| Credentials | `SERVICE_ACCOUNT_EMAIL`, `SERVICE_ACCOUNT_PASSWORD` |
| Method | Automated form login via Playwright |
| State | Cookies, localStorage, sessionStorage |

### Shortcut Add-in Auth (Better Auth)

| Field | Value |
|-------|-------|
| Service | Shortcut backend (dev.tryshortcut.ai) |
| Credentials | `ADDIN_EMAIL`, `ADDIN_PASSWORD` |
| Method | API calls (sign-in → session cookie → JWT) |
| State | `authToken` in add-in iframe localStorage |

**Auth Flow:**
```
POST /api/auth/sign-in/email
  → Sets better-auth.session_token cookie

POST /api/auth/backend-token
  → Returns JWT

Inject JWT into iframe localStorage
  → Add-in uses for API calls
```

**Cross-Origin Notes:**
- Add-in runs in iframe, requires `SameSite=None; Secure` cookies
- For localhost dev, cookie copied from dev.tryshortcut.ai origin

## Manifest Customization

The manifest template (`manifest.benchmark.xml`) is modified at runtime:

1. **SourceLocation URLs** - Updated to custom URL (2 places in XML)
2. **AppDomains** - Custom origin added for CORS
3. **Vercel Bypass** - Query params appended if token configured

**Office localStorage Key Format:**
```
__OSF_UPLOADFILE.Manifest.16.{add-in-guid}
```

**Value Structure:**
```json
{
  "data": "<xml manifest content>",
  "createdOn": 1234567890,
  "refreshRate": 86400000
}
```

## Key Functions

| Function | Location | Purpose |
|----------|----------|---------|
| `do_microsoft_login` | auth_utils.py | Automates Microsoft login flow |
| `upload_manifest_via_ui` | auth_utils.py | Uploads manifest through Office UI |
| `authenticate_addin` | auth_utils.py | Gets JWT and injects into iframe |
| `save_auth_state` | auth_utils.py | Persists browser state to files |
| `load_addin_manifest` | manifest_utils.py | Customizes manifest XML |
| `inject_addin_manifest_into_storage_state` | manifest_utils.py | Adds manifest to localStorage |
| `load_storage_state_with_addin` | manifest_utils.py | Combines state + custom manifest |

## Modal Deployment

For cloud execution, the base auth state is stored in the Modal volume and loaded at runtime.
The system is **self-healing**: if no auth state exists or it's expired, auto-auth is triggered.

```python
# modal_utils.py - build_excel_sandbox_image()
# Auth state is NOT bundled into the image
# Instead, it's loaded from the volume at /data/excel_base_auth/
env_vars["EXCEL_AUTH_DIR"] = "/data/excel_base_auth"
```

**Volume Structure:**
```
excel_webenv_volume/
├── excel_base_auth/           # Base auth state (Microsoft login + manifest)
│   ├── microsoft_auth.json    # Cookies + localStorage (Playwright format)
│   └── microsoft_session.json # sessionStorage (manual handling)
└── {session_id}/              # Session-specific data
    └── ...
```

**Session Startup Flow:**
1. Check if base auth state exists in volume
2. Try to open workbook
3. **If Microsoft login required** → Auto-auth triggered:
   - Perform Phase 1 (Microsoft login + manifest upload)
   - Save auth state to volume for all future sessions
   - Restart session with new auth state
4. Open add-in
5. Authenticate add-in with fresh JWT token (Phase 2)
6. Inject JWT into add-in iframe localStorage

**Auto-Auth (Self-Healing):**
The system automatically creates base auth state when:
- No auth state exists in volume (first deployment)
- Auth state is expired/invalid (Microsoft session expired)

This is detected by checking for Microsoft login page elements after navigation.
Once auto-auth completes, the state is saved to the volume and shared across
all containers, so subsequent sessions don't need to re-authenticate.

**Secrets Required:**
- `microsoft-auth-secrets` - Service account credentials (SERVICE_ACCOUNT_EMAIL/PASSWORD for Microsoft login, plus Azure credentials for Graph API)
- `better-auth-secrets` - Add-in credentials (BETTER_AUTH_EMAIL, BETTER_AUTH_PASSWORD for Phase 2 auth)
- `vercel-secret` - Bypass tokens (optional)

## Why 2 Phases?

| Concern | Solution |
|---------|----------|
| Microsoft 2FA | Phase 1 handles manually, state reused |
| Development iteration | Phase 2 swaps source URL without re-auth |
| CI/CD execution | Pre-built state bundled in container |
| Multiple environments | Same base state, different manifest URLs |
