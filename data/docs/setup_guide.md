# Development Environment Setup

## Prerequisites

- **Python 3.10+** (3.12 recommended)
- **uv** - Fast Python package manager (10-100x faster than pip)
- **Node.js** - Required for Claude Code CLI
- **Git LFS** - For large file tracking (configured)

---

## Initial Setup

### 1. Install `uv` (if not already installed)

```bash
# macOS/Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# Or via Homebrew
brew install uv

# Verify installation
uv --version
```

### 2. Install Dependencies

```bash
# From project root - this creates .venv/ and installs all dependencies
uv sync

# That's it! No manual venv activation needed with uv run
```

### 3. Configure Environment Variables

```bash
# Copy the example environment file
cp .env.example .env

# Edit if you need to customize (default values work for development)
nano .env
```

**Default configuration (.env.example):**
```bash
# Authentication token (shared development token)
BENCHMARK_AUTH_USER=peter
```

**Note:** The default authentication token works for development. For production or team-specific deployments, request your own token. The benchmark API URL is configured in `src/core/config.py` and does not need to be set in `.env`.

### 4. Verify Installation

```bash
# Run tests to verify setup (no venv activation needed!)
uv run pytest tests/core/ -v

# Or use the python alias
uv run python -m pytest tests/core/ -v
```

---

## Package Management

### Installing New Packages

```bash
# Add a package (automatically updates pyproject.toml)
uv add <package-name>

# Add a development dependency
uv add --dev <package-name>

# Remove a package
uv remove <package-name>
```

### Example: Adding a New Dependency

```bash
# Add pandas - automatically installs and updates pyproject.toml
uv add pandas

# Commit the change
git add pyproject.toml uv.lock
git commit -m "Add pandas dependency"
```

### Why No Manual Activation?

With `uv run`, you never need to manually activate the virtual environment:

```bash
# Old way (manual activation)
source .venv/bin/activate
python script.py

# New way (automatic with uv run)
uv run python script.py
```

---

## Running Tests

### All Tests
```bash
uv run pytest tests/core/ -v
```

### Unit Tests Only
```bash
uv run pytest tests/core/unit/ -v
```

### Integration Tests Only
```bash
uv run pytest tests/core/integration/ -v
```

### With Coverage
```bash
uv run pytest tests/core/ --cov=src/core --cov-report=html
```

---

## Running Pipeline Commands

The project includes a CLI pipeline interface:

```bash
# Run complete pipeline for a source
uv run -m src.task_generation.pipeline TTS_TASKS

# Skip specific steps (e.g., skip generation and refinement)
uv run -m src.task_generation.pipeline TTS_TASKS --skip-step1 --skip-step2

# Use custom output directory
uv run -m src.task_generation.pipeline TTS_TASKS --output-dir data/custom_run

# See all available options
uv run -m src.task_generation.pipeline --help
```

---

## Project Structure

```
shortcut-data-pipeline/
├── .venv/                  # Virtual environment (gitignored)
├── src/
│   └── core/
│       ├── preprocessing/  # Stage 0
│       ├── generation/     # Stage 1
│       ├── split/          # Stage 3
│       ├── upload/         # Stage 4
│       ├── screening/      # Stage 5
│       └── utils/          # Shared utilities
├── tests/
│   └── core/
│       ├── unit/           # Unit tests
│       └── integration/    # Integration tests
├── requirements.txt        # Python dependencies
└── CLAUDE.md              # Instructions for Claude
```

---

## Common Issues

### `uv` not found
```bash
# Ensure uv is in PATH
export PATH="$HOME/.local/bin:$PATH"

# Or reinstall
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Import errors
```bash
# Resync dependencies
uv sync

# If issues persist, remove and recreate
rm -rf .venv
uv sync
```

### Test failures
```bash
# Clean pytest cache
rm -rf .pytest_cache

# Run with verbose output
uv run pytest tests/core/ -vv
```

### Environment variable not loading
```bash
# Verify .env file exists
cat .env

# Load manually for current session
export BENCHMARK_AUTH_USER=peter

# Check if loaded
echo $BENCHMARK_AUTH_USER
```

---

## Daily Workflow

```bash
# 1. Pull latest changes
git pull

# 2. Update dependencies if pyproject.toml changed
uv sync

# 3. Work on code...

# 4. Run tests before committing
uv run pytest tests/core/ -v

# 5. Commit changes
git add .
git commit -m "Description"
git push
```

**Note:** No need to activate virtual environment - `uv run` handles it automatically!

---

## Why `uv`?

- **10-100x faster** than pip - Dependency resolution and installation
- **Better dependency resolution** - Handles conflicts automatically
- **Consistent environments** - Reproducible across machines via uv.lock
- **No manual activation** - `uv run` automatically uses the correct environment
- **Automatic dependency sync** - Reads from pyproject.toml automatically

---

## Next Steps

After setup:
1. **Read [CLAUDE.md](CLAUDE.md)** - Coding guidelines and workflow
2. **Read [docs/0_context/00_OVERVIEW.md](docs/0_context/00_OVERVIEW.md)** - Project mission and strategy
3. **Explore the pipeline** - Run `uv run -m src.task_generation.pipeline --help` to see available options
4. **Run example task** - Try generating tasks from a source

### Quick Start Example

```bash
# Generate tasks from TTS_TASKS source
uv run -m src.task_generation.pipeline TTS_TASKS

# Or run the SpreadsheetBench pipeline
uv run python -m src.spreadsheetbench.main
```
