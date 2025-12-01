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

# Export ENV so Python processes can see it
export ENV=${ENV:-dev}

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

# Configure Modal profiles for CI
if [ -n "$CI" ]; then
    echo -e "${BLUE}Configuring Modal profiles for CI...${NC}"

    # Configure shortcut workspace profile
    echo "Setting up shortcut workspace profile..."
    uv run modal token set --token-id "$MODAL_TOKEN_ID" --token-secret "$MODAL_TOKEN_SECRET" --profile shortcut

    # Configure fairies workspace profile
    echo "Setting up fairies workspace profile..."
    uv run modal token set --token-id "$MODAL_TOKEN_ID_FAIRIES" --token-secret "$MODAL_TOKEN_SECRET_FAIRIES" --profile fairies

    echo -e "${GREEN}✓ Modal profiles configured${NC}"
    echo ""
fi

# Function to deploy with error handling
deploy_service() {
    local workspace=$1
    local env=$2
    local script=$3
    local name=$4
    local module_mode=$5  # Optional: set to "true" for module mode

    echo -e "${YELLOW}Deploying $name...${NC}"
    if [ "$module_mode" = "true" ]; then
        # Module mode: convert path to module notation (e.g., fundamental-ocean/fundamental_ocean/foo -> fundamental_ocean.foo)
        local module_path=$(echo "$script" | sed 's|fundamental-ocean/||' | sed 's|/|.|g' | sed 's|\.py$||')
        if uv run modal profile activate "$workspace" && uv run modal deploy --env "$env" -m "$module_path"; then
            echo -e "${GREEN}✓ $name deployed${NC}"
        else
            echo -e "${RED}✗ Failed to deploy $name${NC}"
            return 1
        fi
    else
        # File mode (default)
        if uv run modal profile activate "$workspace" && uv run modal deploy --env "$env" "$script"; then
            echo -e "${GREEN}✓ $name deployed${NC}"
        else
            echo -e "${RED}✗ Failed to deploy $name${NC}"
            return 1
        fi
    fi
    echo ""
}

# Deploy benchmarking services (shortcut workspace)
echo -e "${BLUE}▸ Benchmarking Services (shortcut/$MODAL_ENV)${NC}"
deploy_service "shortcut" "$MODAL_ENV" "benchmarking/service/app.py" "Benchmark Service"
deploy_service "shortcut" "$MODAL_ENV" "benchmarking/spreadsheet_bench_proxy.py" "External Benchmark API"

# Deploy verification API separately (uses verification_app from app.py)
echo -e "${YELLOW}Deploying Verification API...${NC}"
if uv run modal profile activate "shortcut" && \
   uv run modal deploy --env "$MODAL_ENV" benchmarking/service/app.py::verification_app; then
    echo -e "${GREEN}✓ Verification API deployed${NC}"
else
    echo -e "${RED}✗ Failed to deploy Verification API${NC}"
    exit 1
fi
echo ""

# Deploy Kraken (shortcut workspace)
echo -e "${BLUE}▸ Ocean Kraken (shortcut/$MODAL_ENV)${NC}"
deploy_service "shortcut" "$MODAL_ENV" "fundamental-ocean/fundamental_ocean/analyze/modal_app.py" "Ocean Kraken"

# Deploy cron jobs (shortcut workspace)
echo -e "${BLUE}▸ Cron Jobs (shortcut/$MODAL_ENV)${NC}"
deploy_service "shortcut" "$MODAL_ENV" "fundamental-ocean/fundamental_ocean/migration/modal_cron_jobs/modal_app.py" "Ocean Migration Crons" "true"

# Deploy session API (fairies workspace)
# always deploy session api to dev
SESSION_API_ENV="dev"

echo -e "${BLUE}▸ Session API (fairies/$SESSION_API_ENV)${NC}"

# In CI, temporarily unset shortcut credentials so Python SDK uses fairies profile
if [ -n "$CI" ]; then
    # Save shortcut credentials
    SHORTCUT_TOKEN_ID="$MODAL_TOKEN_ID"
    SHORTCUT_TOKEN_SECRET="$MODAL_TOKEN_SECRET"

    # Unset them so Python SDK uses the profile instead of env vars
    unset MODAL_TOKEN_ID MODAL_TOKEN_SECRET
fi

deploy_service "fairies" "$SESSION_API_ENV" "shortcut_webenv/webenv/cli/modal_session_deployment.py" "Session API"

# In CI, restore shortcut credentials for potential future use
if [ -n "$CI" ]; then
    export MODAL_TOKEN_ID="$SHORTCUT_TOKEN_ID"
    export MODAL_TOKEN_SECRET="$SHORTCUT_TOKEN_SECRET"
fi

echo ""
echo -e "${GREEN}═══════════════════════════════════════════${NC}"
echo -e "${GREEN}  ✓ All services deployed successfully${NC}"
echo -e "${GREEN}═══════════════════════════════════════════${NC}"
echo ""

# Get actual app names from Python
echo "Your deployed apps:"
uv run python scripts/print_app_names.py

echo ""
echo "View logs:"
BENCHMARK_APP=$(uv run python scripts/print_app_names.py benchmark-service)
KRAKEN_APP=$(uv run python scripts/print_app_names.py ocean-kraken)
SESSION_APP=$(uv run python scripts/print_app_names.py spreadsheet-session)
echo "  modal profile activate shortcut && modal app logs $BENCHMARK_APP --env $MODAL_ENV"
echo "  modal profile activate shortcut && modal app logs $KRAKEN_APP --env $MODAL_ENV"
echo "  modal profile activate fairies && modal app logs $SESSION_APP --env $SESSION_API_ENV"
