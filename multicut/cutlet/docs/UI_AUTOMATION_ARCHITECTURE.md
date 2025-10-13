# UI Automation Architecture

This document explains how Cutlet automates Excel instances using a multi-layered approach combining WinAppDriver, pyautogui, and COM APIs.

## Architecture Overview

```
Python Code (ExcelActor)
      ↓
┌─────────────────────────────────────────┐
│  Three Automation Layers                │
│                                         │
│  1. xlwings (COM API)                  │
│     - Excel object model               │
│     - Workbook/sheet operations        │
│     - Window management                │
│                                         │
│  2. WinAppDriver (UI Automation)       │
│     - Find UI elements                 │
│     - Click buttons/controls           │
│     - Read element state               │
│     - Scoped to specific window        │
│                                         │
│  3. pyautogui/pyperclip (Global I/O)  │
│     - Keyboard shortcuts (Ctrl+V)      │
│     - Clipboard operations             │
│     - Global input (requires focus)    │
└─────────────────────────────────────────┘
      ↓
Windows UI Automation API
      ↓
Excel Application Instance (HWND)
```

## WinAppDriver Communication Flow

The WinAppDriver layer uses a client-server architecture to bridge Python code with Windows UI Automation:

```
Your Python Code (excel_actor.py)
      ↓
      │  driver.find_element("accessibility_id", "ShortcutAuto")
      │  button.click()
      ↓
Appium Client (webdriver.Remote)
      ↓
      │  Translates to HTTP/JSON WebDriver protocol
      │  POST /session/{id}/element
      │  POST /session/{id}/element/{id}/click
      ↓
WinAppDriver Service (localhost:4723)
      ↓
      │  Standalone Windows service
      │  Receives HTTP requests
      │  Translates to Windows UI Automation calls
      ↓
Windows UI Automation API
      ↓
      │  Native Windows framework
      │  Queries UI elements by AutomationId
      │  Performs actions (click, type, etc.)
      ↓
Excel Application (via HWND)
      │  Specific window scoped by handle
      │  UI elements respond to automation
```

### Layer Breakdown

**1. Your Python Code**

```python
# In excel_actor.py
self.driver = webdriver.Remote(APPIUM_URL, options=opts)
button = self.driver.find_element("accessibility_id", "ShortcutAuto")
button.click()
```

- High-level Python API calls
- Uses Appium's Python client library
- Simple, readable automation code

**2. Appium Client (webdriver.Remote)**

```python
from appium import webdriver
from appium.options.windows import WindowsOptions

opts = WindowsOptions()
opts.set_capability("appTopLevelWindow", hwnd_hex)  # Scope to window
driver = webdriver.Remote("http://localhost:4723", options=opts)
```

- Python library that implements WebDriver protocol
- Converts method calls to HTTP requests with JSON payloads
- Example translation:
  - `driver.find_element("accessibility_id", "ShortcutAuto")`
  - → `POST http://localhost:4723/session/{sessionId}/element`
  - → `{"using": "accessibility id", "value": "ShortcutAuto"}`

**3. WinAppDriver Service (localhost:4723)**

- **Standalone Windows executable** (`WinAppDriver.exe`)
- Must be running before automation starts
- Listens on port 4723 (configurable)
- Receives HTTP requests from Appium Client
- Translates WebDriver commands to Windows UI Automation API calls
- Manages sessions (one per window/application)

**4. Windows UI Automation API**

- Native Windows framework for accessibility and automation
- Every UI element has properties:
  - `AutomationId`: Unique identifier (e.g., "ShortcutAuto")
  - `Name`: Display name
  - `ControlType`: Button, TextBox, Pane, etc.
- Provides programmatic access to any UI element
- Used by screen readers, testing tools, automation

**5. Excel Application (via HWND)**

- Specific Excel window identified by handle (HWND)
- Contains UI elements with AutomationIds:
  - Ribbon buttons (e.g., "ShortcutAuto")
  - Task panes (e.g., "ShortcutPane")
  - Input fields (e.g., "urlInput")
- Responds to automation commands

### Example: Finding and Clicking a Button

```python
# 1. Python Code
button = driver.find_element("accessibility_id", "ShortcutAuto")
button.click()

# 2. Appium Client translates to HTTP:
# POST http://localhost:4723/session/ABC123/element
# Body: {"using": "accessibility id", "value": "ShortcutAuto"}
# Response: {"value": {"element-6066-11e4-a52e-4f735466cecf": "XYZ789"}}

# Then:
# POST http://localhost:4723/session/ABC123/element/XYZ789/click
# Body: {}

# 3. WinAppDriver receives HTTP, calls Windows UI Automation:
# FindElement(AutomationId="ShortcutAuto", Scope=Window[HWND])
# InvokePattern.Invoke() on found element

# 4. Windows UI Automation queries Excel window:
# Finds button with AutomationId="ShortcutAuto"
# Simulates click event

# 5. Excel receives and processes click
# Ribbon button action executes
```

### Why This Architecture?

**Separation of Concerns**:

- Python layer: High-level automation logic
- Appium: Protocol translation (language-agnostic)
- WinAppDriver: Windows-specific implementation
- UI Automation: Native OS framework

**Cross-language Support**:

- Same WinAppDriver service works with Python, Java, C#, JavaScript
- WebDriver protocol is language-agnostic
- Only need language-specific Appium client

**Window Scoping**:

- `appTopLevelWindow` capability tells WinAppDriver which window to automate
- Prevents finding elements in other Excel instances
- Critical for multi-actor pools

## Layer 1: xlwings (COM API)

**Purpose**: Control Excel's object model and core application behavior

**Capabilities**:

- Open/close workbooks
- Access sheets and cells
- Get window handle (HWND)
- Activate windows
- Configure Excel settings

**Example Usage**:

```python
self.app = xw.App(visible=True, add_book=False)
self.book = self.app.books.open(str(file_path))
hwnd = self.app.api.Hwnd  # Get window handle
self.app.api.Activate()   # Bring to front
```

**Limitations**:

- ❌ Cannot find add-on UI elements
- ❌ Cannot click custom ribbon buttons
- ❌ Cannot detect task panes

## Layer 2: WinAppDriver (UI Automation)

**Purpose**: Find and interact with UI elements in Excel's interface

**Architecture**:

```
Appium Client → WinAppDriver Service (localhost:4723) → Windows UI Automation API → Excel Window
```

**Capabilities**:

- ✅ Find elements by AutomationId
- ✅ Click buttons precisely
- ✅ Read element state/properties
- ✅ Wait for elements to appear
- ✅ Scoped to specific window (via HWND)

**How It Attaches**:

```python
def _attach_driver_sync(self):
    """Attach WinAppDriver to specific Excel window"""
    hwnd_hex = format(self.app.api.Hwnd, "x")  # Get window handle from COM
    opts = WindowsOptions()
    opts.set_capability("platformName", "Windows")
    opts.set_capability("appTopLevelWindow", hwnd_hex)  # Scope to this window!
    return webdriver.Remote(APPIUM_URL, options=opts)
```

**Key Operations**:

1. **Find Ribbon Button**:

```python
button = driver.find_element("accessibility_id", "ShortcutAuto")
button.click()
```

2. **Find Task Pane**:

```python
pane = driver.find_element("accessibility_id", "ShortcutPane")
```

3. **Find Element Within Parent**:

```python
url_input = pane.find_element("accessibility_id", "urlInput")
```

4. **Read Element State**:

```python
status = status_element.get_attribute("Name")
```

**Limitations**:

- ❌ Cannot send keyboard input (only clicks)
- ❌ Cannot manipulate clipboard
- ❌ Cannot activate windows globally

## Layer 3: pyautogui/pyperclip (Global I/O)

**Purpose**: Send global keyboard input and clipboard operations

**Capabilities**:

- ✅ Send keyboard shortcuts (Ctrl+V, Enter)
- ✅ Copy/paste text via clipboard

**Example Usage**:

```python
def paste_into_focused(text: str):
    pyperclip.copy(text)        # Copy to clipboard
    pyautogui.hotkey("ctrl", "v")  # Send Ctrl+V globally
```

**⚠️ CRITICAL LIMITATION**:
These operations are **GLOBAL** - they go to whatever window has focus at the time!

## Multi-Actor Concurrency Strategy

When running multiple Excel instances in a pool, we must prevent race conditions with global keyboard operations.

### Problem Scenario

```
Actor 1                      Actor 2
  |                            |
  | Activate window           |
  | Click URL field           |
  |                           | Activate window (steals focus!)
  | Send Ctrl+V  ──────────> Goes to Actor 2's window! 💥
```

### Solution: Two-Layer Protection

#### Layer 1: Window Activation

```python
def _activate_window(self):
    """Bring this Excel window to the front"""
    xl_app = self.app.api
    xl_app.Activate()  # Activate application
    if self.book:
        xl_app.Windows(1).Activate()  # Activate first window
```

#### Layer 2: Global Lock

```python
# Module-level lock in excel_actor.py
_UI_AUTOMATION_LOCK = threading.Lock()

async def _configure_addon(self):
    with _UI_AUTOMATION_LOCK:  # Only one actor at a time
        # 1. Activate window
        await loop.run_in_executor(None, self._activate_window)
        await asyncio.sleep(0.2)  # Let activation settle

        # 2. Find elements (WinAppDriver - scoped)
        self.driver = await loop.run_in_executor(None, self._attach_driver_sync)
        await loop.run_in_executor(
            None, lambda: click_ribbon_button(self.driver, "ShortcutAuto")
        )

        # 3. Paste text (pyautogui - global, needs lock!)
        await loop.run_in_executor(
            None,
            lambda: (
                url_el.click(),
                paste_into_focused(redirect_url),
                send_enter(),
            ),
        )
    # Lock released - next actor can proceed
```

### Concurrency Flow

```
Time    Actor 1                          Actor 2
────────────────────────────────────────────────────────
t0      Acquire lock ✅                  |
t1      Activate window                  |
t2      Click, paste, enter              | Waiting for lock... 🔒
t3      Release lock                     |
t4      |                                Acquire lock ✅
t5      |                                Activate window
t6      |                                Click, paste, enter
t7      |                                Release lock
```

## Complete Automation Flow

**Step-by-step for configuring add-on:**

1. **Acquire global lock** (prevent other actors from interfering)
2. **Activate window** (via COM - brings Excel to front)
3. **Wait 200ms** (let Windows settle)
4. **Attach WinAppDriver** (scoped to this window's HWND)
5. **Find ribbon button** (via WinAppDriver - "ShortcutAuto" automation ID)
6. **Click ribbon button** (via WinAppDriver)
7. **Wait for pane** (via WinAppDriver - "ShortcutPane" automation ID)
8. **Find URL input** (via WinAppDriver - "urlInput" automation ID)
9. **Click URL input** (via WinAppDriver - focuses the field)
10. **Paste URL** (via pyautogui - global Ctrl+V, window has focus)
11. **Send Enter** (via pyautogui - global Enter)
12. **Release global lock** (allow next actor)

## Tool Selection Matrix

| Task               | Tool          | Reason                   |
| ------------------ | ------------- | ------------------------ |
| Open workbook      | xlwings (COM) | Direct Excel API         |
| Get window handle  | xlwings (COM) | Access to Hwnd property  |
| Activate window    | xlwings (COM) | Window management        |
| Find ribbon button | WinAppDriver  | Element discovery by ID  |
| Click button       | WinAppDriver  | Precise, reliable clicks |
| Read element state | WinAppDriver  | Access to UI properties  |
| Wait for element   | WinAppDriver  | Built-in waits           |
| Paste text         | pyautogui     | Keyboard shortcuts       |
| Copy to clipboard  | pyperclip     | Clipboard API            |

## Why Not Use Just One Tool?

### Why not only xlwings?

- ❌ Cannot access add-on UI elements
- ❌ No access to custom ribbon buttons
- ❌ Cannot detect task panes

### Why not only WinAppDriver?

- ❌ Cannot open Excel or workbooks
- ❌ Limited keyboard input support
- ❌ No clipboard access

### Why not only pyautogui?

- ❌ Unreliable (pixel-based, brittle)
- ❌ Cannot find elements by ID
- ❌ Cannot read UI state
- ❌ No window scoping

**The combination provides the best of all worlds!** 🎯

## Platform Compatibility

**Windows**: ✅ Full support (all three layers work)

**macOS**: ⚠️ Requires complete rewrite of Layers 2 & 3

- Layer 1: xlwings works (uses AppleScript backend)
- Layer 2: Need Mac2Driver instead of WinAppDriver
- Layer 3: Need different keyboard automation (System Events)

**Current implementation is Windows-only by design.**

## Debugging Tips

1. **WinAppDriver not finding elements?**

   - Use Windows SDK's `Inspect.exe` tool to verify AutomationId
   - Check if element is visible (not hidden/collapsed)
   - Increase timeout values

2. **pyautogui sending to wrong window?**

   - Check if global lock is being used
   - Verify window activation before keyboard ops
   - Add delay after activation

3. **Multiple actors interfering?**
   - Ensure all pyautogui operations are within `_UI_AUTOMATION_LOCK`
   - Check that `_activate_window()` is called first
   - Review logs for lock acquisition order

## References

- [WinAppDriver GitHub](https://github.com/microsoft/WinAppDriver)
- [Windows UI Automation](https://docs.microsoft.com/en-us/windows/win32/winauto/entry-uiauto-win32)
- [xlwings Documentation](https://docs.xlwings.org/)
- [Appium Windows Driver](https://github.com/appium/appium-windows-driver)
