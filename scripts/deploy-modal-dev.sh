#!/bin/bash
# Deploy all Modal services for local development
#
# This script deploys:
# - Benchmarking services (shortcut workspace, longdev environment)
# - Ocean Kraken (shortcut workspace, longdev environment)
# - Cron jobs (shortcut workspace, longdev environment)
#
# All apps get username prefix automatically (e.g., roshni-benchmark-service)
# unless overridden by environment variables (for CI/testing)

set -e

# Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${BLUE}═══════════════════════════════════════════${NC}"
echo -e "${BLUE}  Deploy Modal Services - Development Mode${NC}"
echo -e "${BLUE}═══════════════════════════════════════════${NC}"
echo ""

# Set default MODAL_ENV if not set
export MODAL_ENV=${MODAL_ENV:-longdev}

# Export DEPLOY_USERNAME if set (for CI to override username prefix for all services)
if [ -n "$DEPLOY_USERNAME" ]; then
    export DEPLOY_USERNAME
    echo "Using custom deploy username: $DEPLOY_USERNAME"
fi

# Export environment variable overrides if they exist (for CI)
# These allow CI to specify exact app names like bench-test-12345
if [ -n "$SHORTCUT_RUNNER_APP_NAME" ]; then
    export SHORTCUT_RUNNER_APP_NAME
    echo "Using custom benchmark service name: $SHORTCUT_RUNNER_APP_NAME"
fi

if [ -n "$VERIFICATION_APP_NAME" ]; then
    export VERIFICATION_APP_NAME
    echo "Using custom verification API name: $VERIFICATION_APP_NAME"
fi

# Check that ENV is not set to prod (only in interactive mode, not CI)
if [ "$ENV" = "prod" ] || [ "$ENV" = "production" ]; then
    # Skip interactive prompt in CI environments
    if [ -z "$CI" ]; then
        echo -e "${YELLOW}WARNING: ENV is set to '$ENV'${NC}"
        echo "Apps will be deployed with 'prod-' prefix instead of username prefix."
        echo "This is unusual for local development."
        read -p "Continue? (y/N) " -n 1 -r
        echo
        if [[ ! $REPLY =~ ^[Yy]$ ]]; then
            exit 0
        fi
    fi
fi

echo ""

# Function to deploy with error handling
deploy_service() {
    local workspace=$1
    local env=$2
    local script=$3
    local name=$4

    echo -e "${YELLOW}Deploying $name...${NC}"
    if uv run modal profile activate "$workspace" && uv run modal deploy --env "$env" "$script"; then
        echo -e "${GREEN}✓ $name deployed${NC}"
    else
        echo -e "${RED}✗ Failed to deploy $name${NC}"
        return 1
    fi
    echo ""
}

# Deploy benchmarking services (shortcut workspace)
echo -e "${BLUE}▸ Benchmarking Services (shortcut/$MODAL_ENV)${NC}"
deploy_service "shortcut" "$MODAL_ENV" "benchmarking/service/app.py" "Benchmark Service"
deploy_service "shortcut" "$MODAL_ENV" "benchmarking/spreadsheet_bench_proxy.py" "External Benchmark API"

# Deploy Kraken (shortcut workspace)
echo -e "${BLUE}▸ Ocean Kraken (shortcut/$MODAL_ENV)${NC}"
deploy_service "shortcut" "$MODAL_ENV" "fundamental-ocean/fundamental_ocean/analyze/modal_app.py" "Ocean Kraken"

# Deploy cron jobs (shortcut workspace)
echo -e "${BLUE}▸ Cron Jobs (shortcut/$MODAL_ENV)${NC}"
deploy_service "shortcut" "$MODAL_ENV" "fundamental-ocean/fundamental_ocean/migration/modal_cron_jobs/modal_app.py" "Ocean Migration Crons"

echo ""
echo -e "${GREEN}═══════════════════════════════════════════${NC}"
echo -e "${GREEN}  ✓ All services deployed successfully${NC}"
echo -e "${GREEN}═══════════════════════════════════════════${NC}"
echo ""

# Get actual app names from Python
echo "Your deployed apps:"
python3 << 'PYTHON_SCRIPT'
import os
import getpass

def get_app_name(base_name, env_var=None):
    # Check for environment variable override (for CI)
    if env_var:
        override = os.getenv(env_var)
        if override:
            return override

    # Check if in Modal container
    if os.getenv("MODAL_IMAGE_ID"):
        return base_name

    # Check if in prod mode
    env = os.getenv("ENV", "dev").lower()
    if env in ("prod", "production"):
        return f"prod-{base_name}"

    # Dev mode: add username prefix
    # Check for DEPLOY_USERNAME env var first (set in CI)
    username = os.getenv("DEPLOY_USERNAME", "")
    if not username:
        username = getpass.getuser().lower().replace(" ", "-").replace("_", "-")
    return f"{username}-{base_name}"

apps = [
    ("benchmark-service", "SHORTCUT_RUNNER_APP_NAME"),
    ("verification-api", "VERIFICATION_APP_NAME"),
    ("external-benchmark-api", None),
    ("ocean-kraken", None),
    ("fundamental-ocean-cron", None)
]

for app, env_var in apps:
    print(f"  • {get_app_name(app, env_var)}")
PYTHON_SCRIPT

echo ""
echo "View logs:"
BENCHMARK_APP=$(python3 << 'PYTHON_SCRIPT'
import os
import getpass

def get_app_name(base_name, env_var=None):
    if env_var:
        override = os.getenv(env_var)
        if override:
            return override
    if os.getenv("MODAL_IMAGE_ID"):
        return base_name
    env = os.getenv("ENV", "dev").lower()
    if env in ("prod", "production"):
        return f"prod-{base_name}"
    # Check for DEPLOY_USERNAME env var first (set in CI)
    username = os.getenv("DEPLOY_USERNAME", "")
    if not username:
        username = getpass.getuser().lower().replace(" ", "-").replace("_", "-")
    return f"{username}-{base_name}"

print(get_app_name("benchmark-service", "SHORTCUT_RUNNER_APP_NAME"))
PYTHON_SCRIPT
)
KRAKEN_APP=$(python3 << 'PYTHON_SCRIPT'
import os
import getpass

def get_app_name(base_name):
    # Check if in Modal container
    if os.getenv("MODAL_IMAGE_ID"):
        return base_name

    # Check if in prod mode
    env = os.getenv("ENV", "dev").lower()
    if env in ("prod", "production"):
        return f"prod-{base_name}"

    # Dev mode: add username prefix
    # Check for DEPLOY_USERNAME env var first (set in CI)
    username = os.getenv("DEPLOY_USERNAME", "")
    if not username:
        username = getpass.getuser().lower().replace(" ", "-").replace("_", "-")
    return f"{username}-{base_name}"

print(get_app_name("ocean-kraken"))
PYTHON_SCRIPT
)
echo "  modal profile activate shortcut && modal app logs $BENCHMARK_APP --env $MODAL_ENV"
echo "  modal profile activate shortcut && modal app logs $KRAKEN_APP --env $MODAL_ENV"
