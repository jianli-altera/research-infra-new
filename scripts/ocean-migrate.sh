#!/bin/bash
# Alembic Migration Helper with Environment Support
#
# This script runs Alembic migrations with proper environment configuration.
# It ensures migrations target the correct database schema based on environment.
#
# Usage:
#   ./scripts/ocean-migrate.sh dev upgrade head
#   ./scripts/ocean-migrate.sh prod current
#   ./scripts/ocean-migrate.sh dev downgrade -1

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Check arguments
if [ $# -lt 2 ]; then
    echo "Usage: $0 <environment> <alembic_command> [args...]"
    echo ""
    echo "Environments:"
    echo "  dev        - Development schema (dev)"
    echo "  prod       - Production schema (public)"
    echo ""
    echo "Common commands:"
    echo "  upgrade head    - Apply all migrations"
    echo "  current         - Show current revision"
    echo "  history         - Show migration history"
    echo "  downgrade -1    - Downgrade one revision"
    echo ""
    echo "Examples:"
    echo "  $0 dev upgrade head"
    echo "  $0 prod current"
    echo "  $0 dev downgrade -1"
    exit 1
fi

ENVIRONMENT=$1
shift  # Remove environment from args, rest are alembic commands

# Validate environment
case "$ENVIRONMENT" in
    dev|development)
        SCHEMA="dev"
        ENV_NAME="development"
        ;;
    prod|production)
        SCHEMA="public"
        ENV_NAME="production"
        ;;
    *)
        echo -e "${RED}Error: Invalid environment '$ENVIRONMENT'${NC}"
        echo "Valid environments: dev, prod"
        exit 1
        ;;
esac

# Get repository root (script is in scripts/, we need to go up one level)
REPO_ROOT="$( cd "$( dirname "${BASH_SOURCE[0]}" )/.." && pwd )"
OCEAN_DIR="$REPO_ROOT/fundamental-ocean/fundamental_ocean"

# Check if alembic directory exists
if [ ! -d "$OCEAN_DIR/alembic" ]; then
    echo -e "${RED}Error: Alembic directory not found at $OCEAN_DIR/alembic${NC}"
    exit 1
fi

echo -e "${BLUE}════════════════════════════════════════${NC}"
echo -e "${BLUE}  Alembic Migration - $ENV_NAME${NC}"
echo -e "${BLUE}════════════════════════════════════════${NC}"
echo ""
echo "  Environment: $ENVIRONMENT"
echo "  Schema: $SCHEMA"
echo "  Command: $@"
echo ""

# Production safety check
if [ "$ENVIRONMENT" = "prod" ] || [ "$ENVIRONMENT" = "production" ]; then
    echo -e "${RED}⚠️  WARNING: You are about to modify PRODUCTION database${NC}"
    echo -e "${RED}⚠️  Schema: $SCHEMA${NC}"
    echo ""
    echo -e "${YELLOW}Type 'yes' to continue, anything else to abort:${NC}"
    read confirmation
    if [ "$confirmation" != "yes" ]; then
        echo "Aborted."
        exit 0
    fi
    echo ""
fi

# Export environment variable for alembic to use
export ENV="$ENVIRONMENT"

# Change to fundamental-ocean directory (alembic needs to be run from there)
cd "$OCEAN_DIR"

echo -e "${YELLOW}Running: uv run alembic $@${NC}"
echo ""

# Run alembic with the provided command
uv run alembic "$@"

if [ $? -eq 0 ]; then
    echo ""
    echo -e "${GREEN}✓ Migration completed successfully${NC}"
else
    echo ""
    echo -e "${RED}✗ Migration failed${NC}"
    exit 1
fi
