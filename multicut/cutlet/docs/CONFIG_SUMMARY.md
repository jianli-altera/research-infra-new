# Cutlet Configuration Summary

## What is Configured at Startup vs Runtime

### ✅ Startup Configuration (Minimal!)

These are the **only** parameters needed at startup:

```python
CutletConfig(
    vm_id="aws-i-1234567890abcdef0",  # Auto-detected from AWS
    api_server_url="https://api.example.com",
    max_pool_size=4,  # Initial size, can be updated later
    work_dir=Path("C:/cutlet/work"),
    git_repo_path=Path.cwd(),
)
```

**Command Line:**

```bash
python -m cutlet.main \
    --api-server-url https://api.example.com \
    --max-pool-size 4
```

That's it! Everything else is configured at runtime via events.

### 🔄 Runtime Configuration (Via Events)

#### Per-Session Configuration

Each session gets its own configuration when it starts:

```json
{
  "type": "START",
  "session": {
    "session_id": "session-123",
    "init_file_url": "https://storage.com/file.xlsx",
    "api_url": "https://app.tenant-a.com", // Different per session!
    "agent_url": "https://agent.tenant-a.com" // Different per session!
  }
}
```

**Use Cases:**

- Multi-tenant: Different tenants use different API URLs
- Different sessions can have different timeouts
- Beta testing: Some sessions use staging URLs, others use prod

#### Pool Size Updates

Update pool size dynamically without restart:

```json
{
  "type": "CONFIGURE_POOL",
  "pool": {
    "max_pool_size": 8 // Scale up or down
  }
}
```

**Use Cases:**

- Scale up during high traffic
- Scale down during maintenance
- Adjust based on resource utilization

#### Update Configuration

Update requests include their own restart policy:

```json
{
  "type": "UPDATE",
  "update": {
    "force": false,
    "policy": "GRACEFUL" // Or "IMMEDIATE" or "SCHEDULED"
  }
}
```

**Policies:**

- `IMMEDIATE`: Force shutdown, restart now
- `GRACEFUL`: Wait for sessions to finish, then restart
- `SCHEDULED`: Restart at next idle period

**Use Cases:**

- Critical security updates → `IMMEDIATE`
- Regular updates → `GRACEFUL`
- Feature deployments → `SCHEDULED`

## Constants (Not Configurable)

Some values are constants and should not be configured:

```python
# constants.py
HEARTBEAT_INTERVAL = 10  # seconds - constant
```

**Why constant?**

- Heartbeat interval is part of the API server contract
- Changing it could break monitoring and health checks
- Should be same across all VMs for consistent behavior
