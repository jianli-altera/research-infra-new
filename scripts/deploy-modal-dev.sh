#!/bin/bash
# Deploy all Modal services for local development
#
# This script deploys:
# - Benchmarking services (shortcut workspace)
# - Ocean Kraken (fairies workspace)
# - Cron jobs (shortcut workspace)
#
# All apps get username prefix automatically (e.g., roshni-benchmark-service)

set -e

# Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${BLUE}═══════════════════════════════════════════${NC}"
echo -e "${BLUE}  Deploy Modal Services - Development Mode${NC}"
echo -e "${BLUE}═══════════════════════════════════════════${NC}"
echo ""

# Check that ENV is not set to prod
if [ "$ENV" = "prod" ] || [ "$ENV" = "production" ]; then
    echo -e "${YELLOW}WARNING: ENV is set to '$ENV'${NC}"
    echo "This script is for local development. Apps will NOT have username prefix."
    read -p "Continue? (y/N) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 0
    fi
fi

# Get username for display
USERNAME=$(whoami | tr '[:upper:]' '[:lower:]' | tr ' ' '-' | tr '_' '-')
echo "Deploying as user: $USERNAME"
echo "Apps will be prefixed: ${USERNAME}-*"
echo ""

# Function to deploy with error handling
deploy_service() {
    local workspace=$1
    local env=$2
    local script=$3
    local name=$4

    echo -e "${YELLOW}Deploying $name...${NC}"
    if modal profile activate "$workspace" && modal deploy --env "$env" "$script"; then
        echo -e "${GREEN}✓ $name deployed${NC}"
    else
        echo -e "${RED}✗ Failed to deploy $name${NC}"
        return 1
    fi
    echo ""
}

# Deploy benchmarking services (shortcut workspace)
echo -e "${BLUE}▸ Benchmarking Services (shortcut/longdev)${NC}"
deploy_service "shortcut" "longdev" "benchmarking/service/app.py" "Benchmark Service"
deploy_service "shortcut" "longdev" "benchmarking/spreadsheet_bench_proxy.py" "External Benchmark API"

# Deploy Kraken (fairies workspace)
echo -e "${BLUE}▸ Ocean Kraken (fairies/training2)${NC}"
deploy_service "fairies" "training2" "fundamental-ocean/fundamental_ocean/analyze/modal_app.py" "Ocean Kraken"

# Deploy cron jobs (shortcut workspace)
echo -e "${BLUE}▸ Cron Jobs (shortcut/longdev)${NC}"
deploy_service "shortcut" "longdev" "fundamental-ocean/fundamental_ocean/migration/modal_cron_jobs/modal_app.py" "Ocean Migration Crons"
deploy_service "shortcut" "longdev" "fundamental-ocean/fundamental_ocean/validation/modal_app.py" "Ocean Validation Crons"

echo ""
echo -e "${GREEN}═══════════════════════════════════════════${NC}"
echo -e "${GREEN}  ✓ All services deployed successfully${NC}"
echo -e "${GREEN}═══════════════════════════════════════════${NC}"
echo ""
echo "Your deployed apps:"
echo "  • ${USERNAME}-benchmark-service"
echo "  • ${USERNAME}-verification-api"
echo "  • ${USERNAME}-external-benchmark-api"
echo "  • ${USERNAME}-ocean-kraken"
echo "  • ${USERNAME}-fundamental-ocean-cron"
echo "  • ${USERNAME}-fundamental-ocean-validation-cron"
echo ""
echo "View logs:"
echo "  modal profile activate shortcut && modal app logs ${USERNAME}-benchmark-service --env longdev"
echo "  modal profile activate fairies && modal app logs ${USERNAME}-ocean-kraken --env training2"
