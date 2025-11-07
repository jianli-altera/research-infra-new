# Better Stack API Integration

Python-based configuration management for Better Stack monitoring infrastructure.

## Overview

This package provides idempotent synchronization of monitors, heartbeats, and status pages from configuration files to Better Stack via their REST API.

**Key Features:**
- ✅ Idempotent sync (safe to run multiple times)
- ✅ Dry-run mode for testing
- ✅ Automatic heartbeat URL export for Modal checks
- ✅ Status page configuration with sections
- ✅ Configuration-driven (no manual UI clicking)

## Quick Start

### 1. Install Dependencies

```bash
cd monitoring
pip install -e .
```

### 2. Set Up API Key

Get your API key from Better Stack:
1. Go to https://betterstack.com/team/[team_id]/tokens
2. Create a new API token
3. Set environment variable:

```bash
export BETTERSTACK_API_KEY=your_api_key_here
```

Or create a `.env` file:

```bash
cd betterstack
cp .env.example .env
# Edit .env and add your API key
```

### 3. Test Connection

```bash
python -m monitoring.betterstack.tests.test_connection
```

Expected output:
```
✓ Better Stack API connection successful
```

## Usage

### Sync Monitors

Synchronize all HTTP monitors and heartbeats from configuration:

```bash
# Preview changes (dry run)
python monitors.py --dry-run

# Apply changes
python monitors.py
```

This will:
1. Create/update 3 HTTP monitors
2. Create/update 2 heartbeat monitors
3. Export heartbeat URLs to `../shared/heartbeat_urls.json`

### Configure Status Page

Set up a public-facing status page:

```bash
# Preview changes
python status_page.py --dry-run

# Apply changes
python status_page.py
```

This will:
1. Create status page at `https://shortcut-research.betteruptime.com`
2. Add monitors organized into sections
3. Enable password protection (if configured)

## Configuration

All monitoring configuration is defined in `../shared/endpoints.json`. This is the single source of truth for:

- HTTP monitor endpoints
- Heartbeat monitor settings
- Alert routing (email, Slack, PagerDuty)
- Status page configuration

**Do not edit Better Stack directly via UI.** Always update `endpoints.json` and sync via scripts.

## File Structure

```
betterstack/
├── config.py              # Better Stack API client
├── endpoints.py           # Load configurations from JSON
├── monitors.py            # Sync monitors and heartbeats
├── status_page.py         # Configure status page
├── requirements.txt       # Python dependencies
├── .env.example           # Environment variable template
└── README.md              # This file
```

## API Client Usage

### Basic Usage

```python
from config import BetterStackClient, MonitorConfig

# Initialize client
client = BetterStackClient()

# Create a monitor
config = MonitorConfig(
    id="my_api_health",
    name="My API Health Check",
    url="https://api.example.com/health",
    monitor_type="http",
    check_frequency=60,
    timeout=10,
    expected_status=200,
    expected_response_contains='"status"',
    critical=True,
    description="Main API health check"
)

monitor_id = client.create_or_update_http_monitor(config)
print(f"Monitor ID: {monitor_id}")
```

### Idempotent Operations

The client automatically detects if resources already exist and updates them if needed:

```python
# First run: Creates monitor
monitor_id = client.create_or_update_http_monitor(config)

# Second run: Detects existing monitor, no changes
monitor_id = client.create_or_update_http_monitor(config)

# Third run: Updates if config changed
config.check_frequency = 120
monitor_id = client.create_or_update_http_monitor(config)
```

### Dry Run Mode

Test changes without applying them:

```python
client = BetterStackClient(dry_run=True)
client.create_or_update_http_monitor(config)
# Logs actions but doesn't make API calls
```

## Scripts

### monitors.py

Main synchronization script for monitors and heartbeats.

**Options:**
- `--dry-run`: Preview changes without applying
- `--force`: Force updates even if unchanged
- `--export-only`: Only export heartbeat URLs (no sync)
- `--output PATH`: Custom output path for heartbeat URLs

**Examples:**

```bash
# Dry run
python monitors.py --dry-run

# Apply changes
python monitors.py

# Export only (for Engineer B to get URLs)
python monitors.py --export-only

# Custom output path
python monitors.py --output /tmp/heartbeats.json
```

### status_page.py

Status page configuration script.

**Options:**
- `--dry-run`: Preview changes without applying

**Examples:**

```bash
# Preview status page setup
python status_page.py --dry-run

# Create/update status page
python status_page.py
```

## Monitor Types

### HTTP Monitors

HTTP monitors check endpoints directly from Better Stack's infrastructure:

- Check frequency: 30-3600 seconds
- Timeout: 10-30 seconds
- Expected status codes: 200, 201, 204, etc.
- Optional keyword matching

**Use for:** API endpoints, health checks, simple HTTP probes

### Heartbeat Monitors

Heartbeat monitors wait for pings from external systems:

- Period: How often to expect a ping (minimum 30 seconds)
- Grace: Additional time to wait before alerting
- Heartbeat URL: Provided by Better Stack, ping this URL on success

**Use for:** Cron jobs, batch processes, complex synthetic checks

## Alert Configuration

Alerts are configured per-monitor through the API. The current setup:

- **Email alerts**: Enabled for all monitors
- **Phone calls**: Enabled only for critical monitors
- **Slack**: Configured separately (see Better Stack UI)
- **PagerDuty**: Configured separately (see Better Stack UI)

To modify alert settings, edit `endpoints.json` and re-sync.

## Status Page Configuration

Status pages are configured in `endpoints.json` under the `status_page` key:

```json
{
  "status_page": {
    "enabled": true,
    "custom_domain": null,
    "default_url_prefix": "shortcut-research",
    "public": false,
    "password_protected": true,
    "monitor_groups": [
      {
        "name": "API Health",
        "monitors": ["benchmark_api_health", "benchmark_api_tests"]
      }
    ]
  }
}
```

## Troubleshooting

### API Key Not Working

```
Error: BETTERSTACK_API_KEY environment variable is required
```

**Solution:**
1. Verify API key is set: `echo $BETTERSTACK_API_KEY`
2. Check key is valid at https://betterstack.com/team/[team_id]/tokens
3. Try creating a new token

### Monitor Creation Fails

```
API Error: 422 Unprocessable Entity
```

**Solution:**
1. Check monitor configuration in `endpoints.json`
2. Verify URL is accessible
3. Check for duplicate monitor names
4. Review API response for validation errors

### Heartbeat URL Not Generated

**Solution:**
1. Ensure heartbeat was created successfully
2. Check Better Stack UI for the heartbeat
3. Run `python monitors.py --export-only` to fetch existing URLs

### Status Page Not Updating

**Solution:**
1. Verify status page exists in Better Stack UI
2. Check subdomain is unique
3. Ensure monitors are created before adding to status page
4. Check for API rate limiting (wait 30 seconds between runs)

## CI/CD Integration

### GitHub Actions

Example workflow to auto-sync monitors on config changes:

```yaml
name: Sync Better Stack Monitors

on:
  push:
    branches: [main]
    paths:
      - 'monitoring/shared/endpoints.json'
      - 'monitoring/betterstack/**'

jobs:
  sync:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.11'

      - name: Install dependencies
        run: |
          cd monitoring/betterstack
          pip install -r requirements.txt

      - name: Sync monitors
        env:
          BETTERSTACK_API_KEY: ${{ secrets.BETTERSTACK_API_KEY }}
        run: |
          cd monitoring/betterstack
          python monitors.py

      - name: Configure status page
        env:
          BETTERSTACK_API_KEY: ${{ secrets.BETTERSTACK_API_KEY }}
        run: |
          cd monitoring/betterstack
          python status_page.py
```

### Modal Integration

The `heartbeat_urls.json` file is consumed by Modal synthetic checks:

```python
# In Modal check code
import json

with open("monitoring/shared/heartbeat_urls.json") as f:
    heartbeats = json.load(f)

heartbeat_url = heartbeats["heartbeats"]["e2e_benchmark"]["heartbeat_url"]

# After successful check
requests.get(heartbeat_url)  # Ping Better Stack
```

## Development

### Running Tests

```bash
# Test API connection
python -c "from config import test_connection; test_connection()"

# Test configuration loading
python endpoints.py

# Test sync (dry run)
python monitors.py --dry-run
```

### Adding New Monitors

1. Edit `../shared/endpoints.json`
2. Add monitor definition to `http_monitors` or `synthetic_checks`
3. Run `python monitors.py --dry-run` to preview
4. Apply: `python monitors.py`
5. Commit changes to git

### Modifying Alert Settings

Alert settings are currently managed through the Better Stack UI for complexity reasons. To add Slack integration:

1. Go to Better Stack → Team Settings → Integrations
2. Add Slack integration
3. Configure alert routing per monitor
4. Future: Add API support for alert routing in `config.py`

## API Reference

### BetterStackClient

Main API client for Better Stack.

**Methods:**

- `list_monitors()` - List all HTTP monitors
- `list_heartbeats()` - List all heartbeat monitors
- `find_monitor_by_name(name)` - Find monitor by name
- `find_heartbeat_by_name(name)` - Find heartbeat by name
- `create_http_monitor(config)` - Create new HTTP monitor
- `update_http_monitor(id, config)` - Update HTTP monitor
- `create_or_update_http_monitor(config)` - Idempotent create/update
- `create_heartbeat(config)` - Create new heartbeat
- `update_heartbeat(id, config)` - Update heartbeat
- `create_or_update_heartbeat(config)` - Idempotent create/update
- `delete_monitor(id)` - Delete HTTP monitor
- `delete_heartbeat(id)` - Delete heartbeat

### Configuration Classes

**MonitorConfig:**
- `id`: Configuration ID (unique key)
- `name`: Display name
- `url`: Endpoint URL
- `monitor_type`: Monitor type
- `check_frequency`: Seconds between checks
- `timeout`: Request timeout in seconds
- `expected_status`: Expected HTTP status code
- `expected_response_contains`: Optional keyword to match
- `critical`: Whether this is a critical monitor
- `description`: Human-readable description

**HeartbeatConfig:**
- `id`: Configuration ID
- `name`: Display name
- `period`: Expected ping interval in seconds
- `grace`: Grace period before alerting in seconds
- `critical`: Whether this is critical
- `description`: Human-readable description

## Best Practices

1. **Always use dry-run first**: Test changes with `--dry-run` before applying
2. **Keep configuration in git**: `endpoints.json` is the source of truth
3. **Use idempotent scripts**: Safe to run multiple times
4. **Export heartbeat URLs**: Always export after creating heartbeats
5. **Monitor in stages**: Start with email alerts, add Slack after tuning
6. **Document changes**: Update `endpoints.json` comments for context
7. **Test before merging**: Run `--dry-run` in CI/CD before production

## Support

**Documentation:**
- Better Stack API Docs: https://betterstack.com/docs/uptime/api/
- This README
- Inline code comments

**Issues:**
- Check Better Stack status: https://status.betterstack.com
- Review API error messages
- Check `#monitoring-setup` Slack channel

**Contact:**
- Infrastructure Lead (Engineer A)
- Team Slack: `#monitoring-setup`
