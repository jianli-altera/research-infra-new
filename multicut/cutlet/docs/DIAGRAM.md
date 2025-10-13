# Cutlet Component Diagrams

## High-Level Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                        API Server (Cloud)                             │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │  SSE Stream: /internal/v1/nodes/{vm_id}/watch                 │   │
│  │  - START_SESSION events                                       │   │
│  │  - STOP_SESSION events                                        │   │
│  │  - UPDATE events                                              │   │
│  │  - HEALTH_CHECK events                                        │   │
│  └───────────────────────────┬──────────────────────────────────┘   │
│                              │ SSE                                    │
│  ┌───────────────────────────┴──────────────────────────────────┐   │
│  │  Heartbeat: PUT /internal/v1/nodes/{vm_id}/lease              │   │
│  │  - Receives capacity info every 10s                           │   │
│  │  - Sends signals (should_update, should_reboot)               │   │
│  └───────────────────────────┬──────────────────────────────────┘   │
└──────────────────────────────┼───────────────────────────────────────┘
                               │ HTTP
                               ▼
┌──────────────────────────────────────────────────────────────────────┐
│                   Cutlet Process (Windows VM)                         │
│                                                                       │
│  ┌────────────────────────────────────────────────────────────────┐ │
│  │                     VM Monitor (Main Loop)                      │ │
│  │  ┌──────────────┐  ┌──────────────┐  ┌────────────────────┐   │ │
│  │  │  Heartbeat   │  │  Event       │  │  Event             │   │ │
│  │  │  Loop        │  │  Watch       │  │  Distribution      │   │ │
│  │  │              │  │  (SSE)       │  │                    │   │ │
│  │  │  Every 10s   │  │              │  │  Route to:         │   │ │
│  │  │  - Capacity  │  │  Receives:   │  │  - ExcelPool       │   │ │
│  │  │  - State     │  │  - START     │  │  - Updator         │   │ │
│  │  │              │  │  - STOP      │  │                    │   │ │
│  │  │              │  │  - UPDATE    │  │                    │   │ │
│  │  └──────────────┘  └──────────────┘  └────────────────────┘   │ │
│  └─────────┬──────────────────┬────────────────────┬──────────────┘ │
│            │                  │                    │                 │
│            │                  │                    │                 │
│  ┌─────────▼──────────┐  ┌───▼────────────┐  ┌───▼─────────────┐  │
│  │   Excel Pool       │  │   Updator       │  │  Event Queue     │  │
│  │                    │  │                 │  │                  │  │
│  │  Resource Manager  │  │  Code Updates   │  │  Async Buffer    │  │
│  │  ┌──────────────┐  │  │  ┌───────────┐ │  │  for Events      │  │
│  │  │ Allocate     │  │  │  │ Git Pull  │ │  │                  │  │
│  │  │ Release      │  │  │  │ Restart   │ │  │  START/STOP/     │  │
│  │  │ Monitor      │  │  │  │ Policies  │ │  │  UPDATE          │  │
│  │  └──────────────┘  │  │  └───────────┘ │  │                  │  │
│  └─────────┬──────────┘  └────────────────┘  └──────────────────┘  │
│            │                                                         │
│            │ manages                                                 │
│            │                                                         │
│  ┌─────────▼───────────────────────────────────────────────────┐   │
│  │              Excel Actor Pool (Thread Pool)                  │   │
│  │                                                               │   │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌────┐ │   │
│  │  │  Actor 0    │  │  Actor 1    │  │  Actor 2    │  │ .. │ │   │
│  │  │             │  │             │  │             │  │    │ │   │
│  │  │  State:     │  │  State:     │  │  State:     │  │    │ │   │
│  │  │  READY      │  │  BUSY       │  │  BUSY       │  │    │ │   │
│  │  │             │  │             │  │             │  │    │ │   │
│  │  │  ┌───────┐  │  │  ┌───────┐  │  │  ┌───────┐  │  │    │ │   │
│  │  │  │ Excel │  │  │  │ Excel │  │  │  │ Excel │  │  │    │ │   │
│  │  │  │  COM  │  │  │  │  COM  │  │  │  │  COM  │  │  │    │ │   │
│  │  │  │       │  │  │  │       │  │  │  │       │  │  │    │ │   │
│  │  │  │Session│  │  │  │Session│  │  │  │Session│  │  │    │ │   │
│  │  │  │ None  │  │  │  │ s-123 │  │  │  │ s-456 │  │  │    │ │   │
│  │  │  └───────┘  │  │  └───────┘  │  │  └───────┘  │  │    │ │   │
│  │  └─────────────┘  └─────────────┘  └─────────────┘  └────┘ │   │
│  └───────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────┘
```

## Component Interaction Diagram

### Session Start Flow

```
┌────────┐                                                 ┌────────────┐
│ Server │                                                 │ VMMonitor  │
└───┬────┘                                                 └─────┬──────┘
    │                                                            │
    │  SSE: START_SESSION                                       │
    │  {session_id, init_file_url}                              │
    ├───────────────────────────────────────────────────────────>
    │                                                            │
    │                                                            │  Distribute Event
    │                                            ┌───────────────┼────────────────┐
    │                                            │               │                │
    │                                            ▼               ▼                ▼
    │                                    ┌────────────┐  ┌───────────┐  ┌──────────────┐
    │                                    │ ExcelPool  │  │ Updator   │  │ EventQueue   │
    │                                    └─────┬──────┘  └───────────┘  └──────────────┘
    │                                          │
    │                                          │  allocate_actor()
    │                                          │
    │                                          ▼
    │                                    ┌──────────────┐
    │                                    │ Find Idle or │
    │                                    │ Create Actor │
    │                                    └──────┬───────┘
    │                                           │
    │                                           │  start_session()
    │                                           │
    │                                           ▼
    │                                    ┌─────────────────┐
    │                                    │  ExcelActor     │
    │                                    │                 │
    │                                    │  1. Download    │
    │                                    │  2. Open Excel  │
    │                                    │  3. Ribbon      │
    │                                    │  4. Click Btn   │
    │                                    │  5. Paste URL   │
    │                                    │  6. Wait Ready  │
    │                                    └────────┬────────┘
    │                                             │
    │                                             │  Session Ready
    │                                             │
    │                                    ┌────────▼────────┐
    │                                    │  ExcelPool      │
    │                                    │  (Actor Busy)   │
    │                                    └────────┬────────┘
    │                                             │
    │                                             │  Report Allocation
    │                                             │
    │                                    ┌────────▼────────┐
    │                                    │  VMMonitor      │
    │                                    │  State: RUNNING │
    │                                    └────────┬────────┘
    │                                             │
    │  Heartbeat: capacity={idle:2, busy:2}      │
    │<───────────────────────────────────────────┤
    │                                             │
```

### Update Flow (GRACEFUL Policy)

```
┌────────┐                                                 ┌────────────┐
│ Server │                                                 │ VMMonitor  │
└───┬────┘                                                 └─────┬──────┘
    │                                                            │
    │  Heartbeat Response:                                       │
    │  {should_update: true, policy: GRACEFUL}                   │
    │<───────────────────────────────────────────────────────────
    │                                                            │
    │                                                            │  Forward to Updator
    │                                                    ┌───────▼─────────┐
    │                                                    │    Updator      │
    │                                                    │                 │
    │                                                    │  1. Git Pull    │
    │                                                    │  2. Check Policy│
    │                                                    │  3. Callback    │
    │                                                    └───────┬─────────┘
    │                                                            │
    │                                                            │  shutdown_callback(force=False)
    │                                                            │
    │                                                    ┌───────▼─────────┐
    │                                                    │   VMMonitor     │
    │                                                    │                 │
    │                                                    │ State: DRAINING │
    │                                                    └───────┬─────────┘
    │                                                            │
    │  Heartbeat: state=DRAINING                                 │
    │<───────────────────────────────────────────────────────────
    │                                                            │
    │                                                            │  Wait for sessions
    │                                                    ┌───────▼─────────┐
    │                                                    │   ExcelPool     │
    │                                                    │                 │
    │                                                    │  Monitor busy=0 │
    │                                                    └───────┬─────────┘
    │                                                            │
    │                                                            │  All sessions done
    │                                                            │
    │                                                    ┌───────▼─────────┐
    │                                                    │   VMMonitor     │
    │                                                    │                 │
    │                                                    │ State: STOPPING │
    │                                                    │ Exit code: 0    │
    │                                                    └─────────────────┘
    │                                                            │
    │  [Process Restarts with New Code]                         │
    │                                                            ▼
```

## State Transitions

### Actor State Machine

```
     ┌──────────────┐
     │ INITIALIZING │  (Excel starting, loading add-on)
     └──────┬───────┘
            │
            │ initialize() succeeds
            ▼
     ┌──────────────┐
     │    READY     │◄──────────────────┐
     └──────┬───────┘                   │
            │                           │
            │ start_session()           │ stop_session()
            ▼                           │
     ┌──────────────┐                   │
     │     BUSY     │───────────────────┘
     └──────┬───────┘
            │
            │ error occurs
            ▼
     ┌──────────────┐
     │    FAILED    │
     └──────────────┘
            │
            │ pool replaces
            ▼
     ┌──────────────┐
     │   STOPPING   │
     └──────────────┘
```

### VM State Machine

```
     ┌──────────────┐
     │   STARTING   │  (Initializing components)
     └──────┬───────┘
            │
            │ all components ready
            ▼
     ┌──────────────┐
     │     IDLE     │◄──────────────────┐
     └──────┬───────┘                   │
            │                           │
            │ session starts            │ last session stops
            ▼                           │
     ┌──────────────┐                   │
     │   RUNNING    │───────────────────┘
     └──────┬───────┘
            │
            │ update requested
            ▼
     ┌──────────────┐
     │   DRAINING   │  (Waiting for sessions)
     └──────┬───────┘
            │
            │ all sessions done
            ▼
     ┌──────────────┐
     │   STOPPING   │
     └──────┬───────┘
            │
            │ restart for update
            ▼
     ┌──────────────┐
     │    SYNCING   │  (git pull, restart)
     └──────────────┘
```

## Data Flow

### Capacity Information Flow

```
┌────────────────────────────────────────────────────────────┐
│                      ExcelPool                              │
│                                                             │
│  actors = {                                                 │
│    "actor_0": Actor(state=READY),                          │
│    "actor_1": Actor(state=BUSY, session="s-123"),          │
│    "actor_2": Actor(state=BUSY, session="s-456"),          │
│    "actor_3": Actor(state=READY),                          │
│  }                                                          │
│                                                             │
│  get_capacity() returns:                                   │
│  ┌──────────────────────────────────────────────────────┐ │
│  │ PoolCapacity(                                         │ │
│  │   total=4,                                            │ │
│  │   idle=2,    # READY actors                           │ │
│  │   busy=2,    # BUSY actors                            │ │
│  │   failed=0,  # FAILED actors                          │ │
│  │   available=2  # idle actors available for allocation│ │
│  │ )                                                     │ │
│  └──────────────────────────────────────────────────────┘ │
└─────────────────────────┬──────────────────────────────────┘
                          │
                          │ capacity info
                          ▼
┌─────────────────────────────────────────────────────────────┐
│                      VMMonitor                               │
│                                                              │
│  Heartbeat Payload:                                         │
│  {                                                           │
│    "vm_id": "vm-001",                                       │
│    "hostname": "win-vm-001",                                │
│    "state": "RUNNING",                                      │
│    "capacity": {                                            │
│      "total": 4,                                            │
│      "idle": 2,                                             │
│      "busy": 2,                                             │
│      "failed": 0,                                           │
│      "available": 2                                         │
│    }                                                         │
│  }                                                           │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           │ HTTP PUT
                           ▼
┌──────────────────────────────────────────────────────────────┐
│                      API Server                               │
│                                                               │
│  Stores capacity for scheduling:                             │
│  - Available capacity: 2                                     │
│  - Can schedule 2 more sessions to this VM                   │
│  - Load balancer considers this VM's capacity                │
│                                                               │
│  Responds with:                                              │
│  {                                                            │
│    "should_update": false,                                   │
│    "should_reboot": false,                                   │
│    "force_reboot": false                                     │
│  }                                                            │
└───────────────────────────────────────────────────────────────┘
```

## Thread Model

```
┌──────────────────────────────────────────────────────────────┐
│                    Main Thread (asyncio)                      │
│                                                               │
│  ┌────────────┐  ┌──────────────┐  ┌─────────────────────┐  │
│  │ VMMonitor  │  │ ExcelPool    │  │ Updator             │  │
│  │            │  │              │  │                     │  │
│  │ Asyncio    │  │ Asyncio      │  │ Asyncio             │  │
│  │ Event Loop │  │ Management   │  │ Update Logic        │  │
│  └────────────┘  └──────┬───────┘  └─────────────────────┘  │
│                         │                                    │
│                         │ run_in_executor()                  │
│                         │                                    │
└─────────────────────────┼────────────────────────────────────┘
                          │
                          │ Thread Pool
                          │
┌─────────────────────────▼────────────────────────────────────┐
│              ThreadPoolExecutor (4-8 threads)                 │
│                                                               │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐  ┌───────┐  │
│  │ Actor 0    │  │ Actor 1    │  │ Actor 2    │  │  ...  │  │
│  │            │  │            │  │            │  │       │  │
│  │ COM Thread │  │ COM Thread │  │ COM Thread │  │       │  │
│  │            │  │            │  │            │  │       │  │
│  │ Excel.     │  │ Excel.     │  │ Excel.     │  │       │  │
│  │ Application│  │ Application│  │ Application│  │       │  │
│  │            │  │            │  │            │  │       │  │
│  │ Session:   │  │ Session:   │  │ Session:   │  │       │  │
│  │ None       │  │ s-123      │  │ s-456      │  │       │  │
│  └────────────┘  └────────────┘  └────────────┘  └───────┘  │
└───────────────────────────────────────────────────────────────┘

Note: Each Excel COM instance must run on its own thread due to
      thread affinity requirements of COM automation.
```

## Configuration Hierarchy

```
CutletConfig (main.py)
├── VM Configuration
│   ├── vm_id: str
│   ├── hostname: str
│   └── api_server_url: str
│
├── Pool Configuration
│   ├── max_pool_size: int → passed to ExcelPoolConfig
│   ├── min_pool_size: int → passed to ExcelPoolConfig
│   └── session_timeout: int → passed to ExcelPoolConfig
│
├── Excel Configuration
│   ├── addon_manifest_path: str → passed to ExcelActorConfig
│   ├── api_url: str → passed to ExcelActorConfig
│   └── agent_url: str → passed to ExcelActorConfig
│
├── Update Configuration
│   ├── restart_policy: str → passed to Updator
│   └── git_repo_path: Path → passed to Updator
│
└── Runtime Configuration
    ├── work_dir: Path
    └── heartbeat_interval: int

        ↓ Derived Configs ↓

ExcelPoolConfig              ExcelActorConfig
├── max_pool_size        ├── actor_id
├── min_pool_size        ├── addon_manifest_path
├── addon_manifest_path  ├── agent_url
├── api_url              ├── work_dir
├── agent_url            └── visible
├── work_dir
└── heartbeat_interval
```
