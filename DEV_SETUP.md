# Development Environment Setup

Complete guide for local development with isolated database and Modal deployments.

## 📦 Prerequisites

Before starting, ensure you have:

- **Python 3.11+** installed
- **uv** package manager ([install guide](https://docs.astral.sh/uv/getting-started/installation/))
- **Modal account** and credentials configured (`modal token set`)
- **Database credentials** (optional - for schema setup and migrations)

## 🚀 Quick Start

```bash
# 1. Set up Python environment
uv venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
uv sync

# 2. Deploy Modal services
./scripts/deploy-modal-dev.sh

# 3. Start frontend (optional)
./scripts/deploy-frontend-dev.sh

# You're ready to develop! 🎉
```

**Note**: Database schema setup and migrations are one-time operations covered in the [Initial Setup](#initial-setup) section below. You can skip them if you're just getting started or don't have database credentials.

## 📋 What You Get

When developing locally, you get isolation from production:

- ✅ **Username-prefixed Modal apps** - `{username}-benchmark-service` instead of `benchmark-service` (fully implemented)
- ✅ **Dev schema in database** - Uses `dev` schema, isolated from `public` (production) (fully implemented)
- ⚠️ **Dev GCS prefix** - Config infrastructure ready (`dev/task/`), but services still use hardcoded `task/` paths (not yet implemented)
- ✅ **Safe by default** - Can't accidentally touch production data (database and Modal apps isolated)

## 🏗️ Architecture

### Database Schema Isolation

```
GCP CloudSQL (34.169.139.232)
├── public schema (production)
│   ├── benchmark_runs
│   ├── benchmark_test_cases
│   └── ...
└── dev schema (development)
    ├── benchmark_runs
    ├── benchmark_test_cases
    └── ...
```

### Environment Detection

| ENV Value    | Database Schema | Modal App Name           | GCS Path (config only) |
| ------------ | --------------- | ------------------------ | ---------------------- |
| (not set)    | `dev` ✅        | `{username}-appname` ✅  | `dev/task/` ⚠️         |
| `dev`        | `dev` ✅        | `{username}-appname` ✅  | `dev/task/` ⚠️         |
| `prod`       | `public` ✅     | `appname` ✅             | `task/` ✅             |

**Note**: GCS path isolation (⚠️) is configured but not yet used by services. All services currently use hardcoded `task/` or `benchmark_runs/` paths regardless of environment.

## 🔧 Initial Setup

The Quick Start above is all you need to get started! The sections below cover optional one-time setup for database operations.

### Database Schema Setup (One-Time, Optional)

Create the dev schema in GCP CloudSQL:

```bash
# Run the setup script (one-time)
./fundamental-ocean/fundamental_ocean/db/setup_schemas.sh

# Or manually:
psql "postgresql://postgres:PASSWORD@34.169.139.232:5432/postgres" <<EOF
CREATE SCHEMA IF NOT EXISTS dev;
GRANT ALL ON SCHEMA dev TO postgres;
EOF
```

### Database Migrations (One-Time, Optional)

Apply database migrations to the dev schema:

```bash
# Run migrations on dev schema
./scripts/ocean-migrate.sh dev upgrade head

# Check current version
./scripts/ocean-migrate.sh dev current

# View history
./scripts/ocean-migrate.sh dev history
```


## 🛠️ Daily Development

All development commands default to `ENV=dev` mode for safety. You can explicitly set it for clarity.

### Running Tests

```bash
# Tests automatically use dev schema (ENV=dev is default)
ENV=dev pytest tests/

# Specific test
ENV=dev pytest benchmarking/tests/test_verification.py

# Run all tests in a package
ENV=dev pytest benchmarking/tests/
```

### Deploying Changes

```bash
# Re-deploy a single service (dev mode)
ENV=dev modal profile activate shortcut
ENV=dev modal deploy --env longdev benchmarking/service/app.py

# Or re-run the full deployment script (deploys all services)
ENV=dev ./scripts/deploy-modal-dev.sh
```

### Creating Migrations

```bash
# Create new migration (in dev)
cd fundamental-ocean
ENV=dev alembic revision -m "add new column"

# Apply to dev schema
cd ..
ENV=dev ./scripts/ocean-migrate.sh dev upgrade head

# Test thoroughly before applying to prod!
```

### Viewing Logs

```bash
# Benchmark service logs (your dev deployment)
modal profile activate shortcut
modal app logs $(whoami)-benchmark-service --env longdev

# Kraken logs (your dev deployment)
modal profile activate fairies
modal app logs $(whoami)-ocean-kraken --env training2

# Follow logs in real-time
modal app logs $(whoami)-benchmark-service --env longdev -f
```

## 🔍 Debugging

### Check Your Environment

```bash
# See current environment configuration
python -c "from fundamental_ocean.config import get_environment_info; import json; print(json.dumps(get_environment_info(), indent=2))"

# Expected output (dev mode):
# {
#   "environment": "dev",
#   "schema": "dev",
#   "database": {
#     "host": "34.169.139.232",
#     "port": 5432,
#     "database": "postgres",
#     "user": "postgres"
#   },
#   "gcs": {
#     "bucket": "shortcut_bg_task",
#     "prefix": "dev/task/"
#   }
# }
```

### Verify Modal App Names

```bash
# List your deployed apps
modal profile activate shortcut
modal app list --env longdev | grep $(whoami)

modal profile activate fairies
modal app list --env main | grep $(whoami)
```

### Common Issues

**Problem:** Modal app doesn't have username prefix

**Solution:** Verify ENV is not set to prod:
```bash
echo $ENV  # Should be empty or "dev"
unset ENV  # If it's set to "prod"
```

**Problem:** Database queries hitting wrong schema

**Solution:** Check environment:
```bash
python -c "from fundamental_ocean.config import ENVIRONMENT, SCHEMA; print(f'Env: {ENVIRONMENT}, Schema: {SCHEMA}')"
# Should show: Env: dev, Schema: dev
```

**Problem:** Frontend can't reach backend

**Solution:** Check .env.local has correct URL:
```bash
cat benchmark_ui/.env.local | grep NEXT_PUBLIC_MODAL_API_BASE_URL
# Should point to: https://shortcut-longdev--{username}-benchmark-service-benchmark-api.modal.run
```

## 🚢 Deploying to Production

**⚠️ IMPORTANT**: Production deployments require `ENV=prod` to be explicitly set. This prevents accidental production modifications.

### Manual Production Deployment

```bash
# 1. Test migration on dev first
ENV=dev ./scripts/ocean-migrate.sh dev upgrade head

# 2. Deploy migration to production (requires typing 'yes')
ENV=prod ./scripts/ocean-migrate.sh prod upgrade head

# 3. Deploy Modal services to production
# Benchmarking services (shortcut workspace)
modal profile activate shortcut
ENV=prod modal deploy --env longdev benchmarking/service/app.py
ENV=prod modal deploy --env longdev benchmarking/spreadsheet_bench_proxy.py

# Ocean Kraken (fairies workspace)
modal profile activate fairies
ENV=prod modal deploy --env main fundamental-ocean/fundamental_ocean/analyze/modal_app.py

# Cron jobs (shortcut workspace)
modal profile activate shortcut
ENV=prod modal deploy --env longdev fundamental-ocean/fundamental_ocean/migration/modal_cron_jobs/modal_app.py
ENV=prod modal deploy --env longdev fundamental-ocean/fundamental_ocean/validation/modal_app.py

# 4. Verify deployment
# Production apps will NOT have username prefix
modal app list --env longdev | grep benchmark-service
# Should show: benchmark-service (not roshni-benchmark-service)
```

### CI/CD Production Deployment

Production deployments via GitHub Actions automatically set `ENV=prod`:

- `.github/workflows/deploy-main-bench.yml` - Benchmarking production deployment
- `.github/workflows/deploy-modal-cron-jobs.yml` - Cron jobs production deployment

These workflows ensure `ENV=prod` is set, so deployments use:
- Clean app names (no username prefix)
- `public` schema for database
- `task/` GCS paths (no dev prefix)

### Key Differences: Dev vs Prod

| Aspect | Dev (ENV=dev or not set) | Prod (ENV=prod) | Status |
|--------|--------------------------|-----------------|--------|
| **Modal App Name** | `{username}-appname` | `appname` | ✅ Implemented |
| **Database Schema** | `dev` | `public` | ✅ Implemented |
| **GCS Path** | `dev/task/` (config only) | `task/` | ⚠️ Config ready, not used |
| **Safety** | Safe (isolated) | ⚠️ Production data | ✅ DB & Modal isolated |

## 📚 Key Files

| File | Purpose |
|------|---------|
| `fundamental-ocean/fundamental_ocean/config.py` | Environment-aware configuration |
| `fundamental-ocean/fundamental_ocean/modal_utils/` | Modal app naming logic |
| `scripts/ocean-migrate.sh` | Database migration helper |
| `scripts/deploy-modal-dev.sh` | Deploy all Modal services |
| `scripts/deploy-frontend-dev.sh` | Start frontend dev server |
| `fundamental-ocean/fundamental_ocean/db/setup_schemas.sql` | Database schema setup |

## ✅ Best Practices

1. **Default to dev** - Let the system default to dev mode (don't set ENV)
2. **Test migrations first** - Always test on dev schema before prod
3. **Use helper scripts** - `deploy-modal-dev.sh` and `ocean-migrate.sh` handle complexity
4. **Check your environment** - When in doubt, verify with `get_environment_info()`
5. **Clean up** - Remove test deployments when done:
   ```bash
   modal app stop $(whoami)-benchmark-service --env longdev
   ```

## 🎯 How It Works

### 1. Environment Detection

The system reads the `ENV` environment variable:
- Not set or `dev` → Development mode (safe default)
- `prod` or `production` → Production mode (explicit opt-in)

### 2. Database Routing

Connection strings include `search_path` parameter:
- Dev: `postgresql://...?options=-csearch_path%3Ddev%2Cpublic`
- Prod: `postgresql://...` (default public schema)

### 3. Modal App Naming

Apps use `fundamental_ocean.modal_utils.get_app_name()`:
- Detects if running in Modal container (no prefix)
- Checks ENV variable
- Returns `{username}-appname` in dev, `appname` in prod

### 4. GCS Path Prefixing

GCS paths automatically include environment:
- Dev: `dev/task/{file}`
- Prod: `task/{file}`

## 🆘 Getting Help

If you run into issues:

1. Check this guide's [Debugging](#debugging) section
2. Verify your environment with `get_environment_info()`
3. Check Modal dashboard for deployment status
4. Review logs: `modal app logs {username}-app-name`
5. Ask in team chat with error details

## 🔗 Development URLs

After setup, you'll have:

- **Frontend**: http://localhost:3000
- **Benchmark API**: `https://shortcut-longdev--{username}-benchmark-service-benchmark-api.modal.run`
- **Verification API**: `https://shortcut-longdev--{username}-verification-api-verification-api.modal.run`
- **Kraken**: `https://fairies--{username}-ocean-kraken-run-analysis.modal.run`
- **Database**: GCP CloudSQL `dev` schema (34.169.139.232)

---

**Happy coding! Your changes won't affect production! 🎉**
