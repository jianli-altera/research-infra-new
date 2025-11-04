#!/bin/bash
# Database Schema Setup Helper
#
# This script creates the 'dev' schema in the GCP CloudSQL database.
# Run this once before starting local development.

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Database connection details
DB_HOST="${DB_HOST:-34.169.139.232}"
DB_PORT="${DB_PORT:-5432}"
DB_NAME="${DB_NAME:-postgres}"
DB_USER="${DB_USER:-postgres}"

# Fetch DB password from Modal (workspace: shortcut, env: longdev)
echo -e "${YELLOW}Fetching database credentials from Modal...${NC}"
modal profile activate shortcut > /dev/null 2>&1

# Get repository root (go up 4 levels: db -> fundamental_ocean -> fundamental-ocean -> repo)
REPO_ROOT="$( cd "$( dirname "${BASH_SOURCE[0]}" )/../../../.." && pwd )"
# Use --quiet flag to suppress Modal's deployment messages
DB_PASSWORD=$(modal run --env longdev --quiet "$REPO_ROOT/scripts/fetch_modal_secret.py" --secret-name googlecloud-secret --key POSTGRES_PASSWORD 2>&1 | tr -d '\n')

if [ -z "$DB_PASSWORD" ]; then
    echo -e "${RED}Error: Failed to fetch POSTGRES_PASSWORD from Modal${NC}"
    echo "Please ensure:"
    echo "  1. You're authenticated with Modal (modal token new)"
    echo "  2. The 'googlecloud-secret' secret exists in workspace 'shortcut', environment 'longdev'"
    echo "  3. It contains the key 'POSTGRES_PASSWORD'"
    exit 1
fi
echo -e "${GREEN}✓ Database credentials fetched${NC}"
echo ""

# Get the directory of this script
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
SQL_FILE="$SCRIPT_DIR/setup_schemas.sql"

echo -e "${YELLOW}Database Schema Setup${NC}"
echo "This will create the 'dev' schema in the GCP CloudSQL database."
echo ""
echo "Connection details:"
echo "  Host: $DB_HOST"
echo "  Port: $DB_PORT"
echo "  Database: $DB_NAME"
echo "  User: $DB_USER"
echo ""

# Check if SQL file exists
if [ ! -f "$SQL_FILE" ]; then
    echo -e "${RED}Error: SQL file not found at $SQL_FILE${NC}"
    exit 1
fi

# Prompt for confirmation
read -p "Continue? (y/N) " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "Aborted."
    exit 0
fi

# Run the SQL script
echo -e "${YELLOW}Creating schemas...${NC}"
PGPASSWORD="${DB_PASSWORD}" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -f "$SQL_FILE"

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ Schemas created successfully${NC}"
    echo ""
    echo "Next steps:"
    echo "  1. Run migrations on dev schema:"
    echo "     ./scripts/ocean-migrate.sh dev upgrade head"
    echo ""
    echo "  2. Verify the schema was created:"
    echo "     psql ... -c '\\dn'"
else
    echo -e "${RED}✗ Failed to create schemas${NC}"
    exit 1
fi
