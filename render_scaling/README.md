# Render Scaling API

Dynamic scaling system for Render benchmark environments using the Environment API.

## Overview

This system allows you to programmatically create and destroy complete Render deployments (Environment + Database + Redis + Service) via API endpoints. Uses Render's Environment API for automatic cascade deletion.

## Features

- **GitHub PR Integration**: Just pass a PR URL - branch and PR number are fetched automatically
- **Environment-Based**: All resources grouped in a Render environment
- **No Local State**: Queries Render API directly for deployment info
- **PR-Based Naming**: Unique deployments per GitHub PR number
- **Async Operations**: Database and Redis creation in parallel
- **Automatic Cleanup**: Failed deployments are automatically cleaned up

## Prerequisites

- Python 3.12+
- UV package manager
- Render API key
- GitHub Personal Access Token (for private repos)

## Setup

### 1. Install UV (if not already installed)

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. Navigate to the directory

```bash
cd render_scaling
```

### 3. Install dependencies

UV will automatically create a virtual environment and install dependencies:

```bash
uv sync
```

### 4. Configure environment variables

Create a `.env` file in the `render_scaling/` directory:

```bash
cp .env.example .env
```

Then edit `.env` with your credentials:

```bash
# Required
RENDER_API_KEY=rnd_your_api_key

# Required for private repos, optional for public repos
GITHUB_TOKEN=ghp_your_github_token

# Optional (defaults to SERVICE_ACCOUNT)
RENDER_OWNER_ID=usr_your_owner_id
```

**Creating a GitHub Token:**
1. Go to https://github.com/settings/tokens
2. Generate new token (classic)
3. For private repos: Select `repo` scope
4. For public repos only: Select `public_repo` scope
5. Copy the token to your `.env` file

**Note**: Project ID, Env Group ID, Region, and Repo are hardcoded as constants in the code.

## Running the API

### Start the server

```bash
uv run uvicorn render_scaling.api:app --reload --port 8000
```

The API will be available at `http://localhost:8000`

### View API documentation

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## API Endpoints

### POST /deployments/create

Create a new deployment with all resources. Simply provide a GitHub PR URL and the system will automatically fetch the branch name and PR number.

**Request:**
```bash
curl -X POST http://localhost:8000/deployments/create \
  -H "Content-Type: application/json" \
  -d '{
    "pr_url": "https://github.com/lyfegame/longcut/pull/773",
    "service": {
      "num_instances": 5,
      "plan": "pro_max"
    },
    "database": {
      "plan": "pro_4gb"
    },
    "redis": {
      "plan": "pro"
    }
  }'
```

**Response:**
```json
{
  "environment_id": "env-abc123",
  "environment_name": "benchmark-pr-773",
  "pr_number": 773,
  "branch": "configure-instance-num",
  "status": "creating",
  "resources": {
    "database_id": "dpg-xyz789",
    "redis_id": "kv-def456",
    "service_id": "srv-abc123"
  }
}
```

### GET /deployments

List all deployments.

**Request:**
```bash
curl http://localhost:8000/deployments
```

**Response:**
```json
{
  "deployments": [
    {
      "environment_id": "env-abc123",
      "environment_name": "benchmark-pr-773",
      "pr_number": 773
    }
  ]
}
```

### GET /deployments/{environment_id}

Get details for a specific deployment.

**Request:**
```bash
curl http://localhost:8000/deployments/env-abc123
```

### DELETE /deployments/{environment_id}

Delete a deployment (cascade deletes all resources).

**Request:**
```bash
curl -X DELETE http://localhost:8000/deployments/env-abc123
```

**Response:**
```json
{
  "environment_id": "env-abc123",
  "status": "deleted"
}
```

## Architecture

### Workflow

1. **Fetch PR Details** - Get branch name and PR number from GitHub API
2. **Create Environment** - Render environment for logical grouping
3. **Create DB & Redis** - In parallel for speed
4. **Fetch Connection Strings** - In parallel
5. **Fetch Env Vars** - From configured env group, merge with connection strings
6. **Create Service** - With all env vars

### Teardown

1. **Delete Resources** - Delete DB, Redis, and Service individually
2. **Delete Environment** - Delete the empty environment

### Resource Naming

- Environment: `benchmark-pr-{pr_number}`
- Database: `benchmark-pr-{pr_number}-db`
- Redis: `benchmark-pr-{pr_number}-redis`
- Service: `benchmark-pr-{pr_number}`

## Available Plans

### Service Plans
- `starter`, `standard`, `pro`, `pro_plus`, `pro_max`

### Database Plans
- `basic_256mb`, `basic_1gb`, `basic_4gb`
- `pro_4gb`, `pro_8gb`, `pro_16gb`, etc.

### Redis Plans
- `free`, `starter`, `standard`, `pro`, `pro_plus`

## Error Handling

### Automatic Cleanup

If deployment creation fails, the system automatically attempts to delete the environment and all created resources.

### Logs

All operations are logged with timestamps and details:

```
2025-11-25 14:30:22 - render_scaling.deployment_manager - INFO - Creating environment: benchmark-pr-773
2025-11-25 14:30:23 - render_scaling.deployment_manager - INFO - Environment created: env-abc123
```

## Development

### Project Structure

```
render_scaling/
├── pyproject.toml           # UV project config
├── .python-version          # Python version (3.12)
├── src/
│   └── render_scaling/
│       ├── __init__.py
│       ├── api.py                 # FastAPI app
│       ├── render_client.py       # Render API client
│       ├── deployment_manager.py  # Orchestration logic
│       ├── github_helper.py       # GitHub PR URL parsing and API
│       └── models.py              # Pydantic models
└── README.md
```

### Running tests

```bash
# Future: add tests
uv run pytest
```

## Troubleshooting

### "RENDER_API_KEY environment variable is required"

Make sure all required environment variables are set before starting the server.

### "Render API error: 404"

The environment/resource ID doesn't exist. Use `GET /deployments` to list available deployments.

### "Render API error: 401"

Your API key is invalid or expired. Check `RENDER_API_KEY`.

## Links

- [Render API Documentation](https://api-docs.render.com)
- [Render Dashboard](https://dashboard.render.com)
- [Project on Render](https://dashboard.render.com/project/prj-d2r2smt6ubrc73e59sqg)
