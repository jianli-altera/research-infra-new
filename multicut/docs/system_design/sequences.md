# Lifecycle and Sequence Diagrams

This document describes the communication patterns and lifecycles in the Multicut system.

## Session Creation Flows

### Manual Placement (with vm_id)

Direct assignment to a specific VM:

```
Client          API Server          Cutlet
  │                 │                  │
  │  POST /sessions  │                  │
  │  {session_id,   │                  │
  │   vm_id,        │                  │
  │   type}         │                  │
  ├────────────────>│                  │
  │                 │                  │
  │                 │ Validate VM      │
  │                 │ exists & running │
  │                 │                  │
  │                 │ Create session   │
  │                 │ in session_store │
  │                 │                  │
  │                 │ Add to VM's      │
  │                 │ session list     │
  │                 │                  │
  │                 │ notify_watch_    │
  │                 │ subscribers()    │
  │                 │                  │
  │                 │ SSE: START event │
  │                 ├─────────────────>│
  │                 │                  │
  │    201 Created  │                  │ Spawn
  │    {session}    │                  │ CutletSession
  │<────────────────┤                  │
  │                 │                  │
```

**Key Points**:

- Synchronous operation - returns 201 Created immediately
- Client specifies target VM
- API server validates VM exists and is running
- Returns complete session object

### Automatic Placement (scheduler)

Scheduler selects VM automatically:

```
Client      API Server    Scheduler       Cutlet
  │             │              │             │
  │ POST        │              │             │
  │ /sessions    │              │             │
  │ {session_id,│              │             │
  │  type}      │              │             │
  ├────────────>│              │             │
  │             │              │             │
  │             │ Validate     │             │
  │             │ session ID   │             │
  │             │              │             │
  │             │ enqueue_     │             │
  │             │ session_     │             │
  │             │ request()    │             │
  │             ├─────────────>│             │
  │             │              │             │
  │ 202 Accepted│              │             │
  │ {session_id,│              │             │
  │  status:    │              │             │
  │  pending}   │              │             │
  │<────────────┤              │             │
  │             │              │             │
  │             │           Dequeue          │
  │             │              │             │
  │             │           Select VM        │
  │             │           (round-robin)    │
  │             │              │             │
  │             │  Create      │             │
  │             │  session     │             │
  │             │<─────────────┤             │
  │             │              │             │
  │             │  notify_watch│             │
  │             │  _subscribers│             │
  │             │<─────────────┤             │
  │             │              │             │
  │             │  SSE: START event          │
  │             ├────────────────────────────>│
  │             │              │             │
  │             │              │          Spawn
  │             │              │          CutletSession
  │             │              │             │
```

**Key Points**:

- Asynchronous operation - returns 202 Accepted
- Scheduler selects VM using round-robin
- Client can poll GET /sessions/{id} to check status
- More scalable for bulk operations

## Heartbeat Patterns

### VM Heartbeat (Lease)

Lightweight heartbeat for liveness detection:

```
Cutlet                    API Server
  │                           │
  │  PUT /internal/v1/nodes/{vm_id}/lease │
  ├──────────────────────────>│
  │                           │ if vm_id not in vm_store:
  │                           │   Auto-create VM entry
  │                           │
  │                           │ Update last_lease
  │                           │ = datetime.utcnow()
  │                           │
  │         200 OK            │
  │<──────────────────────────┤
  │                           │
  │  (wait 10s)               │
  │                           │
  │  PUT /internal/v1/nodes/{vm_id}/lease │
  ├──────────────────────────>│
  │                           │ Update last_lease
  │         200 OK            │
  │<──────────────────────────┤
  │                           │
  │  (repeat every 10s)       │
```

**Liveness Detection**:

```python
# API server checks liveness
if vm_data.get("last_lease"):
    last_lease = datetime.fromisoformat(vm_data["last_lease"])
    is_alive = (datetime.utcnow() - last_lease).total_seconds() <= 40
```

**Key Points**:

- Every 10 seconds
- TTL = 40 seconds
- Auto-creates VM entry on first heartbeat (self-reporting)
- Minimal payload (just timestamp update)

### Session Heartbeat (Lease)

Similar pattern for session liveness:

```
CutletSession             API Server
  │                           │
  │PUT /internal/v1/sessionss/{id}/lease │
  ├──────────────────────────>│
  │                           │ if session_id not in session_store:
  │                           │   404 Not Found
  │                           │ else:
  │                           │   Update last_lease
  │                           │
  │         200 OK            │
  │<──────────────────────────┤
  │                           │
  │  (wait 10s)               │
  │                           │
  │PUT /internal/v1/sessionss/{id}/lease │
  ├──────────────────────────>│
  │         200 OK            │
  │<──────────────────────────┤
  │                           │
```

**Session 404 Handling**:

```
CutletSession             API Server
  │                           │
  │PUT /internal/v1/sessionss/{id}/lease │
  ├──────────────────────────>│
  │                           │ session_id not in session_store
  │                           │
  │       404 Not Found       │
  │<──────────────────────────┤
  │                           │
  │  Stop self                │
  │  (session deleted)        │
```

**Key Points**:

- Every 10 seconds
- TTL = 30 seconds
- Returns 404 if session deleted → CutletSession stops itself
- Shorter TTL than VM (sessions are more dynamic)

## Watch API Flow

### Initial Connection and Sync

When cutlet connects to watch endpoint:

```
Cutlet                    API Server
  │                           │
  │ GET /internal/v1/nodes/{vm_id}/watch │
  ├──────────────────────────>│
  │                           │ Create asyncio.Queue
  │                           │ for this subscriber
  │                           │
  │                           │ Register in
  │                           │ watch_subscribers
  │                           │
  │  200 OK (SSE stream)      │
  │<──────────────────────────┤
  │                           │
  │  Initial sync:            │
  │  Send all existing        │
  │  sessions for this VM     │
  │                           │
  │  data: {"type": "ADDED",  │
  │         "object": {        │
  │           "session_id": 1, │
  │           ...}}            │
  │<──────────────────────────┤
  │                           │
  │  data: {"type": "ADDED",  │
  │         "object": {        │
  │           "session_id": 2, │
  │           ...}}            │
  │<──────────────────────────┤
  │                           │
  │  (connection remains      │
  │   open for future events) │
```

**Key Points**:

- Initial sync sends all existing sessions as "ADDED" events
- Connection remains open for real-time updates
- Uses SSE (Server-Sent Events) protocol

### Live Session Updates

After initial sync, real-time updates:

```
API Server (Scheduler)    Watch Queue    Cutlet
  │                           │              │
  │ notify_watch_             │              │
  │ subscribers(vm_id, event) │              │
  ├──────────────────────────>│              │
  │                           │              │
  │                           │ queue.put()  │
  │                           │              │
  │                           │ event_stream │
  │                           │ yields event │
  │                           ├─────────────>│
  │                           │              │
  │                           │ data: {...}  │
  │                           ├─────────────>│
  │                           │              │
  │                           │           Process
  │                           │           event
```

### Watch Disconnection and Reconnection

Automatic reconnection on failure:

```
Cutlet                    API Server
  │                           │
  │  SSE stream active        │
  │<─────────────────────────>│
  │                           │
  │  Connection lost          │
  │  (network error)          │
  │  ✗ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┤
  │                           │
  │  Log error                │
  │  Wait 2-6s (jitter)       │
  │                           │
  │  GET /internal/v1/nodes/{vm_id}/watch │
  │  (reconnect)              │
  ├──────────────────────────>│
  │                           │
  │  200 OK (SSE stream)      │
  │<──────────────────────────┤
  │                           │
  │  Receive initial sync     │
  │  (catch up on missed      │
  │   events)                 │
  │<──────────────────────────┤
  │                           │
```

**Key Points**:

- Exponential backoff with jitter (2-6 seconds)
- Initial sync on reconnect catches up missed events
- Existing sessions continue running during disconnection

## Session Lifecycle

### Complete Session Lifecycle

From creation to deletion:

```
Client    API Server    Scheduler    Cutlet    CutletSession
  │           │             │           │            │
  │ POST      │             │           │            │
  │ /sessions  │             │           │            │
  ├──────────>│             │           │            │
  │           │             │           │            │
  │           │ Enqueue     │           │            │
  │           ├────────────>│           │            │
  │ 202       │             │           │            │
  │<──────────┤             │           │            │
  │           │             │           │            │
  │           │          Place          │            │
  │           │          session        │            │
  │           │<────────────┤           │            │
  │           │             │           │            │
  │           │  SSE: START │           │            │
  │           ├────────────────────────>│            │
  │           │             │           │            │
  │           │             │        Spawn           │
  │           │             │           ├───────────>│
  │           │             │           │            │
  │           │             │           │         Start
  │           │             │           │         Excel
  │           │             │           │            │
  │           │             │           │POST /sessions
  │           │             │           │/{id}/lease │
  │           │<─────────────────────────────────────┤
  │           │             │           │ 200 OK     │
  │           ├─────────────────────────────────────>│
  │           │             │           │            │
  │           │             │           │  (repeat   │
  │           │             │           │   every    │
  │           │             │           │   10s)     │
  │           │             │           │            │
  │ GET       │             │           │            │
  │ /sessions  │             │           │            │
  │ /{id}     │             │           │            │
  ├──────────>│             │           │            │
  │ 200       │             │           │            │
  │ {status:  │             │           │            │
  │  active}  │             │           │            │
  │<──────────┤             │           │            │
  │           │             │           │            │
  │ DELETE    │             │           │            │
  │ /sessions  │             │           │            │
  │ /{id}     │             │           │            │
  ├──────────>│             │           │            │
  │           │             │           │            │
  │           │ Delete from │           │            │
  │           │ session_    │           │            │
  │           │ store       │           │            │
  │           │             │           │            │
  │           │ SSE: STOP   │           │            │
  │           ├────────────────────────>│            │
  │           │             │           │            │
  │           │             │        Stop            │
  │           │             │           ├───────────>│
  │           │             │           │            │
  │           │             │           │      Close
  │           │             │           │      Excel
  │           │             │           │            │
  │ 200       │             │           │            │
  │ {deleted} │             │           │            │
  │<──────────┤             │           │            │
  │           │             │           │            │
```

## Server Restart Scenarios

### API Server Restart

What happens when API server restarts:

```
Cutlet                    API Server
  │                           │
  │  PUT /internal/v1/nodes/{vm_id}/lease │
  ├──────────────────────────>│
  │         200 OK            │
  │<──────────────────────────┤
  │                           │
  │  SSE stream active        │
  │<─────────────────────────>│
  │                           │
  │                        (server
  │                         restarts
  │                         - vm_store
  │                         empty)
  │                           │
  │  Connection lost          │
  │  ✗ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┤
  │                           │
  │  Wait 2-6s                │
  │                           │
  │  PUT /internal/v1/nodes/{vm_id}/lease │
  ├──────────────────────────>│
  │                           │ Auto-create VM entry
  │                           │ (self-reporting)
  │         200 OK            │
  │<──────────────────────────┤
  │                           │
  │  GET /internal/v1/nodes/{vm_id}/watch │
  ├──────────────────────────>│
  │                           │ vm_id exists now
  │  200 OK (SSE stream)      │
  │<──────────────────────────┤
  │                           │
  │  Initial sync (empty)     │
  │  (no sessions in store)   │
  │<──────────────────────────┤
  │                           │
```

**Key Points**:

- VM self-reports via heartbeat
- Watch reconnects successfully
- Sessions lost (in-memory store cleared)
- Running Excel sessions continue but no longer tracked
- Need persistent storage to survive restarts

### Cutlet Restart

What happens when cutlet restarts:

```
Cutlet                    API Server
  │                           │
  │  (cutlet crashes)         │
  │                           │
  │                           │ VM heartbeat timeout
  │                           │ after 40s
  │                           │
  │                           │ VM marked as dead
  │                           │ (is_alive = False)
  │                           │
  │  (cutlet restarts)        │
  │                           │
  │  PUT /internal/v1/nodes/{vm_id}/lease │
  ├──────────────────────────>│
  │                           │ Update last_lease
  │         200 OK            │ (VM alive again)
  │<──────────────────────────┤
  │                           │
  │  GET /internal/v1/nodes/{vm_id}/watch │
  ├──────────────────────────>│
  │  200 OK (SSE stream)      │
  │<──────────────────────────┤
  │                           │
  │  Initial sync             │
  │  (sessions still in       │
  │   session_store)          │
  │<──────────────────────────┤
  │                           │
  │  Spawn CutletSessions     │
  │  for existing sessions    │
  │                           │
```

**Key Points**:

- VM becomes dead after heartbeat timeout
- On restart, VM self-reports and becomes alive
- Existing sessions recovered from session_store
- CutletSessions respawn and resume heartbeats

## Error Scenarios

### No VMs Available

Scheduler behavior when no VMs available:

```
Client      API Server    Scheduler
  │             │              │
  │ POST        │              │
  │ /sessions    │              │
  ├────────────>│              │
  │             │              │
  │             │ Enqueue      │
  │             ├─────────────>│
  │             │              │
  │ 202 Accepted│              │
  │<────────────┤              │
  │             │              │
  │             │           Dequeue
  │             │              │
  │             │           Select VM
  │             │           (no VMs
  │             │            available)
  │             │              │
  │             │           Log error
  │             │           Wait 2s
  │             │              │
  │             │           Requeue
  │             │<─────────────┤
  │             │              │
  │             │           Dequeue
  │             │           (retry)
  │             │              │
  │  (continues until          │
  │   VM becomes available)    │
```

### Session Heartbeat Timeout

What happens when session stops sending heartbeats:

```
CutletSession         API Server         Monitoring
  │                       │                   │
  │ PUT /internal/v1/sessionss/ │                   │
  │ {id}/lease            │                   │
  ├──────────────────────>│                   │
  │        200 OK         │                   │
  │<──────────────────────┤                   │
  │                       │                   │
  │  (crash or hang)      │                   │
  │                       │                   │
  │                       │  After 30s:       │
  │                       │  Check liveness   │
  │                       │<──────────────────┤
  │                       │                   │
  │                       │  is_alive=False   │
  │                       │  (stale lease)    │
  │                       ├──────────────────>│
  │                       │                   │
  │                       │               Alert/
  │                       │               cleanup
  │                       │                   │
```

**Key Points**:

- Session marked as dead after 30 seconds
- Monitoring can detect and alert
- Manual cleanup may be needed (future: auto-cleanup)
