# Multicut Architecture

Multicut is a distributed system for managing spreadsheet environments (Excel, SpreadJS) across multiple VMs/Containers. The architecture is inspired by Kubernetes, with similar control plane patterns for resource management, scheduling, and lifecycle orchestration.

## Table of Contents

- [System Overview](#system-overview)
- [Core Components](#core-components)
  - [API Server](./api_server.md) - Control plane, routes, data stores, event queue
  - [Scheduler](./scheduler.md) - Session placement and round-robin algorithm
  - [Cutlet](./cutlet.md) - VM agent, heartbeat, session management
- [Communication Patterns](./sequences.md) - Sequence diagrams and lifecycles
- [Design Patterns](#design-patterns)
- [Operations Guide](./operations.md) - Deployment, configuration, error handling, monitoring
- [Future Enhancements](./future.md) - Roadmap and planned improvements
- [Glossary](#glossary)

## System Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                         API Server                               │
│  ┌────────────┐  ┌──────────┐  ┌───────────┐  ┌──────────────┐│
│  │ VM Routes  │  │ Session  │  │  Agent    │  │  Data Store  ││
│  │            │  │ Routes   │  │  Routes   │  │              ││
│  └────────────┘  └──────────┘  └───────────┘  └──────────────┘│
│                                                                  │
│  ┌────────────────────────────────────────────────────────────┐│
│  │                    Event Queue                              ││
│  │  • watch_subscribers (SSE/watch API)                       ││
│  │  • scheduler_queue (session placement)                     ││
│  └────────────────────────────────────────────────────────────┘│
└──────────────┬──────────────────────────────────┬───────────────┘
               │                                  │
               │ SSE Watch                        │ ↕ Two-way
               │ HTTP API (lease)                 │ • Dequeue from scheduler_queue
               │                                  │ • Write to data stores
               │                                  │ • Call notify_watch_subscribers()
               │         ┌────────────────────────┘
               │         │
               │         ▼
               │  ┌─────────────────────────────────────────────┐
               │  │          Scheduler                           │
               │  │  • Consumes from scheduler_queue            │
               │  │  • Selects VMs using round-robin           │
               │  │  • Creates session in session_store         │
               │  │  • Calls notify_watch_subscribers()         │
               │  └─────────────────────────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────────────────────────────┐
│                      Cutlet (VM Agent)                           │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │  • Sends VM lease heartbeats to API Server                 ││
│  │  • Watches API Server for session assignments (SSE)        ││
│  │  • Spawns CutletSession instances                           ││
│  │  • Thread pool for session management                       ││
│  └─────────────────────────────────────────────────────────────┘│
│                              │                                   │
│                              │ ThreadPoolExecutor               │
│                              ▼                                   │
│  ┌────────────────┐  ┌────────────────┐  ┌────────────────┐   │
│  │ CutletSession  │  │ CutletSession  │  │ CutletSession  │   │
│  │   (Thread 1)   │  │   (Thread 2)   │  │   (Thread 3)   │   │
│  │                │  │                │  │                │   │
│  │ • Excel COM    │  │ • Excel COM    │  │ • Excel COM    │   │
│  │ • Session      │  │ • Session      │  │ • Session      │   │
│  │   heartbeat    │  │   heartbeat    │  │   heartbeat    │   │
│  └────────────────┘  └────────────────┘  └────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
```

## Core Components

### 1. [API Server](./api_server.md)

The API server is the control plane that manages the state of all VMs and sessions. It provides RESTful HTTP endpoints and SSE streaming for real-time updates.

**Key Features**:

- VM and session lifecycle management
- SSE watch API for real-time events
- Self-reporting VMs (auto-registration on first heartbeat)
- Two-tier heartbeat system (lease + status report)

**See**: [API Server Documentation](./api_server.md) for routes, data stores, event queue, and configuration details.

### 2. [Scheduler](./scheduler.md)

The scheduler assigns sessions to VMs using a pluggable algorithm (currently round-robin). **The scheduler only communicates with the API server** through the event queue and data stores.

**Key Features**:

- Round-robin VM selection
- Automatic retries when no VMs available
- Session placement via data store updates
- Event notification via watch API

**See**: [Scheduler Documentation](./scheduler.md) for scheduling algorithms, lifecycle, and error handling.

### 3. [Cutlet (VM Agent)](./cutlet.md)

The cutlet is a VM agent that runs on each Windows VM and manages the VM's lifecycle and spawns session monitors. **The cutlet only communicates with the API server**.

**Key Features**:

- VM heartbeat for liveness detection
- SSE watch for session assignments
- Thread pool for concurrent sessions
- Automatic reconnection on failures

**See**: [Cutlet Documentation](./cutlet.md) for responsibilities, threading model, event handling, and deployment.

## Communication Patterns

For detailed sequence diagrams and lifecycle flows, see [Communication Patterns](./sequences.md).

**Key Flows**:

- [Session Creation (Manual vs Automatic)](./sequences.md#session-creation-flows)
- [VM and Session Heartbeats](./sequences.md#heartbeat-patterns)
- [Watch API and SSE Streaming](./sequences.md#watch-api-flow)
- [Complete Session Lifecycle](./sequences.md#session-lifecycle)
- [Server Restart Scenarios](./sequences.md#server-restart-scenarios)
- [Error Scenarios](./sequences.md#error-scenarios)

## Design Patterns

### Kubernetes-Inspired Patterns

| Kubernetes     | Multicut         | Purpose                   |
| -------------- | ---------------- | ------------------------- |
| kubelet        | Cutlet           | VM node agent             |
| Pod Controller | CutletSession    | Session lifecycle manager |
| Scheduler      | Scheduler        | Resource placement        |
| Node Lease     | VM Lease         | Liveness heartbeat        |
| Watch API      | SSE Watch        | Real-time event streaming |
| etcd           | In-memory stores | State storage (MVP)       |

### Two-Tier Heartbeat System

1. **Lease (Frequent)**: Lightweight heartbeat for liveness detection

   - VM lease: every 10s, TTL 40s
   - Session lease: every 10s, TTL 30s
   - Just timestamps, minimal payload

2. **Status Report (Periodic)**: Detailed metadata for monitoring
   - Expected every 60s
   - Includes system metrics, resource usage, etc.
   - Not used for liveness decisions

### Self-Reporting VMs

VMs auto-register on first heartbeat:

```python
# VM lease endpoint
if vm_id not in vm_store:
    # Auto-create VM entry
    vm_store[vm_id] = {
        "vm_id": vm_id,
        "status": "running",
        "instance_type": "unknown",
        "region": "unknown",
        "created_at": datetime.utcnow().isoformat(),
        "last_lease": None,
        "sessions": []
    }
```

Benefits:

- No explicit registration needed
- Survives API server restarts
- Simpler cutlet implementation

### Scheduler-API Server Coupling

The scheduler is tightly coupled with the API server:

- Runs in same process (FastAPI lifespan)
- Shares event queue (`scheduler_queue`)
- Directly accesses data stores (`vm_store`, `session_store`)
- Calls notification function (`notify_watch_subscribers()`)

This in-process design:

- ✅ Simplifies MVP implementation
- ✅ No network overhead between components
- ✅ Atomic operations on shared state
- ❌ Cannot scale scheduler independently
- ❌ Scheduler failure means API server restart

## Operations

For deployment, configuration, error handling, monitoring, and troubleshooting, see the **[Operations Guide](../user_guide/operations.md)**.

Key operational topics:
- [Deployment](../user_guide/operations.md#deployment) - Development and production setup
- [Configuration](../user_guide/operations.md#configuration) - Environment variables and timeouts
- [Error Handling](../user_guide/operations.md#error-handling) - Common errors and resolution
- [Concurrency Model](../user_guide/operations.md#concurrency-model) - Threading and async patterns
- [Monitoring](../user_guide/operations.md#monitoring) - Health checks, logs, metrics
- [Troubleshooting](../user_guide/operations.md#troubleshooting) - Debugging guide

## Future Roadmap

For planned enhancements and roadmap, see **[Future Enhancements](../development/future.md)**.

Key areas:
- [Persistence](../development/future.md#persistence) - PostgreSQL for state storage
- [Advanced Scheduling](../development/future.md#advanced-scheduling) - Resource-aware, anti-affinity
- [High Availability](../development/future.md#high-availability) - Multiple replicas, leader election
- [Observability](../development/future.md#observability) - Prometheus, tracing, dashboards
- [Security](../development/future.md#security) - TLS, authentication, secrets management
- [Performance](../development/future.md#performance) - Caching, connection pooling, batching

## Glossary

- **Cutlet**: VM agent (like kubelet in Kubernetes)
- **CutletSession**: Session lifecycle manager (like pod controller)
- **Lease**: Lightweight heartbeat for liveness detection
- **Status Report**: Detailed metadata report (separate from liveness)
- **Watch API**: SSE streaming endpoint for real-time events
- **Scheduler**: Component that assigns sessions to VMs
- **Placement**: The act of assigning a session to a specific VM
- **SSE**: Server-Sent Events (one-way streaming from server to client)
- **Round-Robin**: Scheduling algorithm that cycles through available VMs
- **Self-Reporting**: VMs auto-register on first heartbeat
- **Two-Tier Heartbeat**: Separate lease (fast, liveness) and status (slow, monitoring) updates
