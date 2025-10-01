# Longcut Proxy
This folder contains code for Longcut Proxy, a modal service that lives in Modal in the `shortcut > longdev` envrionment.

This service accepts a two-way handshake between any downstream toolcall source and the Longcut Zweihander VM fleet, allowing you to provision and control an Excel environment on command. 


This service also stores ephemeral information about VM status for tracking and debugging.

## Files

### `main.py`

Configures the Modal service, which is a FastAPI wrapper. If you have any needs for configurating CORS (I bet that's what it is), you probably need to add it here.

### `proxy_routes.py`

This contains all endpoints for interacting with the environment:

```
/register_session
/get_session
/send_message
/end_session

/get_sessions
/delete_sessions
/cleanup_sessions
```

This also contains the endpoints that the VM uses to connect and interact with a session:

```
/{session_id}/events 
/{tool_call_id}/exec
/{tool_call_id}/checkpoint
```

### `vm_routes.py`

This contains additional diagnostic routes that are used to communicate session and VM status.

```
/vm/{hostname}
/vm/session/{session_id}
/vm/stats/all
```

## Test Client

A test client is available for local end-to-end testing. Some of the commands are laid out below.

```
# inside .../longcut_proxy:
python -m test_client {args}
```

### Session Commands

A session is a single connection (attempt) with an Excel environment VM.

#### Register Session

This creates a session. This command is non-blocking - it does not wait for a successful connection as it might not happen.
```
> CLIENT <session_id> <task_id>
```

```
> python -m test_client start demo001 say_hi
🚀 Starting session: demo001
✅ Session started successfully: demo001

💡 Session ID: demo001
```

#### Get Session

This fetches the current connection information about a session.
```
> CLIENT <session_id>
```

```
> python -m test_client get demo001         
🔍 Getting session info: demo001
✅ Session found: demo001
   Status: pending
   Created: 2025-09-26T20:17:06.224731
   Messages in queue: 0

📋 Full session data:
{
  "session_id": "demo001",
  "task_id": "say_hi",
  "experiment": "test",
  "status": "pending",
  "messages": [],
  "created_at": "2025-09-26T20:17:06.224731"
}
```

#### Send Message

This command sends the code block inside the `send_code` file to a session. This command will block for a response from the environment, and will throw if the current session is not connected.

```
> CLIENT send <session_id>
```

```
> python -m test_client send demo001
============================================================
🚀 TESTING EXECUTE_CODE SSE FORMAT
============================================================

2️⃣ Sending execute_code message:
{
  "type": "execute-code",
  "code": "async function execute() {\n  // Get cell A1 and set its value\n  const sheet = await workbook.getSheet('Sheet1');\n  sheet.setCellValue('A1', 'something that i type');\n  const value = await sheet.getCellValue('A1');\n\n  console.log(value);\n}\n"
}

Note: This will timeout after 10 seconds if no VM is connected
The proxy will send this as an SSE event:
  event: execute-code
  data: {"tool_call_id": "...", "code": "..."}

✅ Received response from VM!
   Tool Call ID: bc89760f-578e-4d9b-9cec-d189ea1d587a
   Result: {
  "content": {
    "status": "SUCCESS",
    "logs": [
      "something that i type ({})"
    ]
  },
  "artifact": {
    "change_count": 0,
    "edit_ranges": []
  },
  "timestamp": "2025-09-26T20:19:20.623419"
}

============================================================
✨ Test complete!
============================================================
```

#### Stop Session

This command terminates a session. This command will block for a response from the environment, and will throw if the current session is not connected.

```
> CLIENT stop <session_id>
```
```
> python -m test_client stop demo001
🛑 Stopping session: demo001
   Sending agent-status 'done' signal to VM...
✅ Session stopped successfully: demo001
   VM acknowledged shutdown
```

#### List Session

This command lists all sessions and their statuses.

```
> CLIENT list
```

```
> python -m test_client list        
✅ Found 10 sessions
   run_20cadd215c30: disconnected
   run_77744c3d1906: disconnected
   replay_main_1758910680: connected
   run_f6ad1ffd2187: pending
   replay_main_1758910466: connected
   run_b5e3844156e5: pending
   run_37ccc08facd9: pending
   run_86ef03928981: pending
   run_7eabb4ca14df: connected
   3d998bfd-718f-46c7-9c82-4512b3f4fc62: pending
```

#### Delete All Sessions

```
> CLIENT delete
> CLIENT delete <confirmation>
```

This command will attempt to end all sessions gracefully. The first invocation will not actually delete, but will send you a confirmation code to pass in. This prevents you from doing something stupid.

### VM Commands

#### VM Information

This grabs information about a currently running VM by hostname.

```
> CLIENT vm <hostname>
``` 

#### VM of Session

This grabs the VM currently connected to a particular session.

```
> CLIENT vm_of <session_id>
```

#### VM Running

This prints a giant block of text representing all VMs running and the session associated with them.

```
> CLIENT vm_running
```

#### VM Statistics

This prints a giant unformatted JSON blob about every VM running. Prefer using `vm_running` over this if possible since the raw dump is a lot uglier.

```
> CLIENT vm_stats
```