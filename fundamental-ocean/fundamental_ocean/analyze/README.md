# Kraken Agent - AI-Powered Benchmark Run Analysis

The Kraken Agent is a single-agent system using create_agent for analyzing agent execution traces, featuring Modal cloud deployment for scalable analysis operations.

### Prerequisites

1. **Modal Setup**: Install Modal using uv and authenticate
   ```bash
   # Install Modal with uv
   uv add modal
   
   # Authenticate with Modal
   modal token new
   
   # Set environment to main (connects to existing deployed app)
   export MODAL_ENVIRONMENT=main
   ```

2. **Using Existing App**: The system connects to the pre-deployed Modal app, so no deployment is required

## Installation

The Ocean Agent is included with Fundamental Ocean. No additional installation required.
Follow README.md in fundamental_ocean to set up Ocean.

## Usage

Runs on a persistent deployment with:
- App name: `ocean-kraken`
- Functions: `run_analysis`
- LangSmith tracing enabled

### Commands

#### Benchmark Summary Analysis
```bash
# Analyze specific task and failure cases
ocean analyze summary <benchmark_id> 

# With specific model 
ocean analyze summary <benchmark_id> --model claude-sonnet-4-5-20250929
```

#### Benchmark Task Analysis
```bash
# Analyze specific task and failure cases
ocean analyze benchmark-task <benchmark_id> <task_id>

# With specific model
ocean analyze benchmark-task <benchmark_id> <task_id> --model claude-sonnet-4-5-20250929
```

#### Trace Analysis
```bash
# Analyze a specific execution trace
ocean analyze trace <trace_id>

# With custom analysis query
ocean analyze trace <trace_id> --query "Analyze for tool call errors"

# With specific model
ocean analyze trace <trace_id> --model claude-sonnet-4-5-20250929
```

## Examples

```bash
# Generate comprehensive benchmark summary
ocean analyze summary 8c59d4a7_longcut_20251001_203653

# Generate task-specific analysis for a benchmark
ocean analyze benchmark-task benchmark_20251020_150735_4acb60f0 Intel_AMD_10K

# Generate analysis for one run using a specific trace ID
ocean analyze trace a97e826e-2524-4fa1-9174-afa3b186b8db
```

### File Management
- **Modal-Only Operations**: All file operations restricted to Modal cloud environment
- **Persistent Storage**: All files saved to Modal volume for cross-session persistence
- **Organized Structure**: Files organized by benchmark ID in `/data/benchmarks/<benchmark_id>/`
- **Automatic Cleanup**: Proper file organization and management

## Technical Architecture

### Core Components
- **KrakenAgent**: Main orchestrator with research and report phases
- **KrakenAgentClient**: Local client interface for calling Modal functions
- **ResearchAgentLoop**: Multi-agent system for benchmark summary analysis and data collection
- **ReportAgentLoop**: Multi-agent system for professional report generation

### Modal Cloud Deployment
- **Pre-deployed App**: Kraken Agent runs on Modal's cloud infrastructure (already deployed)
- **Volume Storage**: Persistent file storage with `kraken-data` volume
- **Function Access**: `run_analysis` function available as `ocean-kraken` app
- **Environment**: Set `MODAL_ENVIRONMENT=main` to connect to existing deployment
- **LangSmith Integration**: Comprehensive tracing and observability

### Getting Help

```bash
# Run summary analysis for a benchmark
ocean analyze summary <benchmark_id>

# Run task-specific analysis
ocean analyze benchmark-task <benchmark_id> <task_id>

```

## Development

The Kraken Agent is built with:
- **LangGraph**: Multi-agent workflow orchestration
- **Modal**: Cloud deployment and persistent storage
- **LangChain**: LLM integration and tool calling
- **Ocean SDK**: Database queries and data access
- **LangSmith**: Observability and tracing
- **PostgreSQL**: Data storage and querying

### Key Files
- `kraken_agent.py`: Main single-agent system using create_agent
- `kraken_client.py`: Local client interface for Modal functions
- `agent_tools.py`: Core tools for trace analysis (get_trace, get_golden_file, get_output_file, get_diff_file)
- `commands_analyze.py`: CLI command interface with trace analysis
- `modal_app.py`: Modal deployment configuration with trace analysis endpoint