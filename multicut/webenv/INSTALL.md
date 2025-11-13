# Installation Guide for SpreadJS Web Environment Service

This guide is for end users who want to install and run the SpreadJS server locally.

## Quick Install

```bash
# 1. Install the package from Git
uv pip install git+https://github.com/lyfegame/research-infra.git@main#subdirectory=multicut/webenv

# 2. Install Playwright browsers (required)
playwright install chromium

# 3. if running locally, you need to set a mnt path so all files for each session will stored there
export VOLUME_MOUNT_PATH=/tmp/data
# you can also do `export VOLUME_MOUNT_PATH=$(pwd)/data

# 4. Run the server
spreadjs-server

# 5. a simple test under research infra
uv run multicut/webenv/examples/example_basic_workflow.py
```

The server will start at `http://0.0.0.0:8000`

## Installation Options

### Option 1: Install from Git (Recommended)

**Install from main branch:**
```bash
pip install git+https://github.com/lyfegame/research-infra.git@main#subdirectory=multicut/webenv
```

**Install from a specific version/commit:**
```bash
pip install git+https://github.com/lyfegame/research-infra.git@d3856a13#subdirectory=multicut/webenv
```

**Install with SSH (if you have SSH keys configured):**
```bash
pip install git+ssh://git@github.com/lyfegame/research-infra.git@main#subdirectory=multicut/webenv
```

### Option 2: Install from Wheel File

If you received a `.whl` file:

```bash
pip install spreadjs_webenv_sandbox-0.1.0-py3-none-any.whl
```

### Option 3: Install in Development Mode

If you cloned the repository and want to make changes:

```bash
# Navigate to the webenv directory
cd /path/to/research-infra/multicut/webenv

# Install in editable mode
pip install -e .
```

## Post-Installation Setup

### Required: Install Playwright Browsers

After installing the package, you **must** install Playwright browsers:

```bash
playwright install chromium
```

This downloads the Chromium browser that the service uses for automation.

### Optional: Environment Variables (not needed for local)

Create a `.env` file in your working directory if you need to configure:

```bash
# Optional: Vercel bypass for protected deployments
VERCEL_BYPASS_HEADER=your-bypass-token

# Optional: Modal configuration (for remote deployments)
MODAL_TOKEN_ID=your-token-id
MODAL_TOKEN_SECRET=your-token-secret
```

## Running the Server

### Start the Server

```bash
spreadjs-server
```

By default, the server runs at `http://0.0.0.0:8000`

### Verify Installation

Check if the server is running:

```bash
curl http://localhost:8000/health
```

You should see:
```json
{
  "status": "healthy",
  "active_sessions": 0,
  "browser_connected": true
}
```

## Troubleshooting

### Command not found: spreadjs-server

Make sure pip installed the package to your PATH:

```bash
# Check if the command exists
which spreadjs-server

# If not found, try running with python directly
python -m multicut.webenv.cli.main
```

### Playwright browser not found

Make sure you ran the post-install step:

```bash
playwright install chromium
```

### Permission errors on macOS

If you get permission errors, you may need to allow Terminal/your IDE in System Preferences:
- System Preferences → Security & Privacy → Privacy → Screen Recording
- System Preferences → Security & Privacy → Privacy → Accessibility

### Import errors

If you see import errors like `ModuleNotFoundError: No module named 'multicut'`, the package wasn't installed correctly. Try:

```bash
pip uninstall spreadjs-webenv-sandbox
pip install --no-cache-dir git+https://github.com/lyfegame/research-infra.git@main#subdirectory=multicut/webenv
```

## Updating

To update to the latest version:

```bash
pip install --upgrade --force-reinstall git+https://github.com/lyfegame/research-infra.git@main#subdirectory=multicut/webenv
```

## Uninstalling

```bash
pip uninstall spreadjs-webenv-sandbox
```

## Support

For issues or questions, contact your internal development team or file an issue in the repository.
