# Scheduler

The scheduler assigns sessions to VMs using a pluggable algorithm (currently round-robin). **The scheduler only communicates with the API server** through the event queue and data stores - it does not communicate directly with cutlets.

**Located in**: `servers/scheduler/scheduler.py`

**Inspired by**: Kubernetes scheduler

## Responsibilities

1. **Consume from scheduler_queue**: Watches for unscheduled sessions
2. **VM Selection**: Picks a VM using scheduling algorithm
3. **Session Placement**: Creates session entry in `session_store` and assigns to VM
4. **Notification**: Calls `notify_watch_subscribers()` to send "START" event to VM (via API server's watch infrastructure)

## Architecture

```
┌─────────────────────────────────────┐
│         API Server                  │
│  ┌────────────────────────────────┐ │
│  │ scheduler_queue (asyncio.Queue)│ │
│  └────────────────────────────────┘ │
│  ┌────────────────────────────────┐ │
│  │ vm_store (dict)                │ │
│  │ session_store (dict)           │ │
│  └────────────────────────────────┘ │
│  ┌────────────────────────────────┐ │
│  │ notify_watch_subscribers()     │ │
│  └────────────────────────────────┘ │
└──────────────┬──────────────────────┘
               │ ↕ Two-way:
               │ • Dequeue from scheduler_queue
               │ • Read/write data stores
               │ • Call notify_watch_subscribers()
               │
┌──────────────▼──────────────────────┐
│          Scheduler                  │
│  • _schedule_loop()                 │
│  • _schedule_session()              │
│  • _select_vm_round_robin()         │
└─────────────────────────────────────┘
```

## Scheduling Loop

Main loop that processes session requests:

```python
async def _schedule_loop(self):
    """Main scheduling loop - consumes from scheduler_queue"""
    while self.running:
        # Wait for session request from queue
        session_request = await scheduler_queue.get()

        # Schedule the session
        await self._schedule_session(session_request)
```

## Session Placement

Steps to place a session on a VM:

```python
async def _schedule_session(self, session_request: dict):
    # 1. Select VM using scheduling algorithm
    vm_id = self._select_vm_round_robin()

    if not vm_id:
        # No VMs available - requeue and retry
        await asyncio.sleep(2)
        await scheduler_queue.put(session_request)
        return

    # 2. Create session entry in session_store
    session_data = {
        "session_id": session_id,
        "vm_id": vm_id,
        "status": "creating",
        "spreadsheet_type": spreadsheet_type,
        "created_at": datetime.utcnow().isoformat(),
        "last_lease": None,
        "last_status_report": None,
    }
    session_store[session_id] = session_data

    # 3. Add to VM's session list
    vm_store[vm_id]["sessions"].append(session_id)

    # 4. Notify VM via watch API
    await notify_watch_subscribers(vm_id, {
        "type": "START",
        "object": session_data,
    })
```

## Round-Robin Algorithm

Current implementation uses simple round-robin scheduling:

```python
def _select_vm_round_robin(self) -> Optional[str]:
    """
    Select a VM using round-robin scheduling

    Returns the vm_id of the selected VM, or None if no VMs available
    """
    # Get list of alive VMs
    alive_vms = []
    for vm_id, vm_data in vm_store.items():
        if vm_data.get("status") == "running":
            # Check if VM is alive (has recent lease)
            if vm_data.get("last_lease"):
                alive_vms.append(vm_id)

    if not alive_vms:
        return None

    # Round-robin selection
    selected_vm = alive_vms[self.vm_index % len(alive_vms)]
    self.vm_index += 1

    return selected_vm
```

### Algorithm Details

- **Filters**: Only considers VMs with `status="running"` and recent `last_lease`
- **Selection**: Cycles through alive VMs using modulo arithmetic
- **State**: Maintains `vm_index` counter for round-robin position
- **Returns**: `vm_id` of selected VM, or `None` if no VMs available

### Benefits

- **Simple**: Easy to understand and implement
- **Fair**: Distributes sessions evenly across VMs
- **Stateless**: No complex state beyond index counter

### Limitations

- **No resource awareness**: Doesn't consider CPU, memory, or load
- **No anti-affinity**: Can place multiple sessions from same source on same VM
- **No custom policies**: No support for user preferences or constraints

## Lifecycle

### Startup

Started by API server on startup via FastAPI lifespan context manager:

```python
scheduler = Scheduler()
scheduler_task = asyncio.create_task(scheduler.start())
```

- Runs in background asyncio task
- Shares event loop with API server
- Starts consuming from scheduler_queue immediately

### Shutdown

Gracefully stopped on API server shutdown:

```python
await scheduler.stop()
scheduler_task.cancel()
```

- Sets `self.running = False` to exit loop
- Cancels background task
- Does not process remaining queue items (sessions stay queued for next startup)

## Error Handling

### No VMs Available

When no alive VMs are found:

```python
if not vm_id:
    logger.error(f"No available VMs - requeueing session {session_id}")
    await asyncio.sleep(2)  # Wait before retrying
    await scheduler_queue.put(session_request)
    return
```

- Logs error
- Waits 2 seconds (prevents busy loop)
- Requeues session request
- Continues until VM becomes available

### Session Store Conflicts

If session already exists:

```python
if session_id in session_store:
    logger.error(f"Session {session_id} already exists")
    return  # Don't requeue, drop request
```

### VM Store Inconsistency

If selected VM doesn't exist when placing session:

```python
if vm_id in vm_store:
    vm_store[vm_id]["sessions"].append(session_id)
else:
    logger.warning(f"VM {vm_id} disappeared during scheduling")
    # Session created but not added to VM list
    # Cutlet will handle if it receives the event
```

## Communication Flow

### Session Creation Request

```
Client          API Server          Scheduler         Cutlet
  │                 │                    │               │
  │ POST /sessions   │                    │               │
  │ {no vm_id}      │                    │               │
  ├────────────────>│                    │               │
  │                 │                    │               │
  │                 │ enqueue_session_   │               │
  │                 │ request()          │               │
  │                 ├───────────────────>│               │
  │                 │                    │               │
  │ 202 Accepted    │                    │               │
  │<────────────────┤                    │               │
  │                 │                    │               │
  │                 │  Dequeue from      │               │
  │                 │  scheduler_queue   │               │
  │                 │<───────────────────┤               │
  │                 │                    │               │
  │                 │  Select VM         │               │
  │                 │  (round-robin)     │               │
  │                 │                    │               │
  │                 │  Write to          │               │
  │                 │  session_store     │               │
  │                 │<───────────────────┤               │
  │                 │                    │               │
  │                 │  notify_watch_     │               │
  │                 │  subscribers()     │               │
  │                 │<───────────────────┤               │
  │                 │                    │               │
  │                 │  SSE: START event  │               │
  │                 ├────────────────────────────────────>│
  │                 │                    │               │
```

Key points:

- **Scheduler → API Server**: Two-way communication through shared data structures
- **Scheduler ↔ Cutlet**: No direct communication
- **API Server → Cutlet**: SSE watch stream (one-way)

## Future Scheduling Algorithms

### Resource-Aware Scheduling

Consider VM resources before placement:

```python
def _select_vm_resource_aware(self, required_cpu: int, required_memory: int):
    # Filter VMs with sufficient resources
    # Select VM with most available resources (bin packing)
    # Or VM with least load (spreading)
```

### Anti-Affinity

Spread sessions across VMs based on labels:

```python
def _select_vm_anti_affinity(self, session_labels: dict):
    # Avoid placing sessions with same label on same VM
    # Useful for high availability
```

### Custom Policies

Support user-defined scheduling policies:

```python
def _select_vm_custom(self, policy: SchedulingPolicy):
    # Filter VMs based on policy constraints
    # Score VMs based on policy preferences
    # Select highest scoring VM
```

### Leader Election

For high availability with multiple scheduler replicas:

```python
async def _acquire_lease(self):
    # Use distributed lock (Redis, etcd)
    # Only leader processes queue
    # Followers wait for leadership
```

## Configuration

### Environment Variables

Currently uses hardcoded defaults. Future:

- `SCHEDULING_ALGORITHM`: round-robin, resource-aware, custom
- `SCHEDULING_INTERVAL`: Delay between schedule attempts (ms)
- `MAX_REQUEUE_ATTEMPTS`: Max times to requeue before giving up

### Algorithm Selection

Future: Pluggable algorithm interface:

```python
scheduler = Scheduler(algorithm="round-robin")
# or
scheduler = Scheduler(algorithm=CustomSchedulingAlgorithm())
```

## Observability

### Metrics

Future metrics to export:

- `scheduler_queue_size`: Current queue depth
- `scheduler_placement_duration`: Time to place session (ms)
- `scheduler_placement_failures`: Failed placements
- `scheduler_vm_selection_histogram`: VM selection distribution

### Logging

Current log levels:

- `INFO`: Session scheduling events
- `WARNING`: No VMs available, retries
- `ERROR`: Placement failures

## Testing

### Unit Tests

Test scheduling logic in isolation:

```python
def test_round_robin_selection():
    # Create mock vm_store
    # Call _select_vm_round_robin()
    # Assert correct VM selected
    # Assert index incremented
```

### Integration Tests

Test full scheduling flow:

```python
async def test_schedule_session():
    # Enqueue session request
    # Wait for scheduler to process
    # Assert session in session_store
    # Assert VM notified via watch
```
