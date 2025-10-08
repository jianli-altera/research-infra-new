# Kraken Agent - AI-Powered Analysis

The Kraken Agent is an advanced AI-powered tool for comprehensive benchmark analysis, built with LangGraph and featuring Modal cloud deployment for scalable, secure analysis operations.

## Features

🤖 **Multi-Agent Analysis Framework**
- LangGraph-based multi-agent system with research and report phases
- Real-time database querying with Ocean SDK integration
- Comprehensive benchmark summaries with statistical analysis
- Claude Sonnet 4 for advanced reasoning and analysis (64k token limit)

☁️ **Modal Cloud Deployment**
- Persistent cloud deployment for fast, reliable analysis
- Scalable processing with Modal's infrastructure
- Persistent storage with Modal volumes for file management
- LangSmith tracing for observability and debugging

📊 **Comprehensive Analysis Workflow**
- Research phase: Benchmark summary analysis and data collection
- Report phase: Professional report generation and formatting
- File management: Automatic saving and organization of analysis artifacts
- Enhanced grep tool for pattern searching and content extraction

## Installation

The Ocean Agent is included with Fundamental Ocean. No additional installation required.

## Usage

Runs on a persistent deployment with:
- App name: `ocean-kraken`
- Function: `run_analysis`
- Volume: `kraken-data` (for persistent file storage)

### Commands

The Kraken Agent provides three main analysis commands:

#### Summary Analysis
```bash
# Generate comprehensive benchmark summary (runs SQL templates deterministically)
ocean analyze summary <benchmark_id>

# With specific model
ocean analyze summary <benchmark_id> --model claude-sonnet-4-5-20250929
```

#### Task Analysis
```bash
# Analyze specific task and failure cases
ocean analyze benchmark_task <benchmark_id> <task_id>

# With specific model
ocean analyze benchmark_task <benchmark_id> <task_id> --model claude-sonnet-4-5-20250929
```

#### General Analysis
```bash
# Run custom analysis with any instruction
ocean analyze process "<instruction>" <benchmark_id>

# Example: Custom performance analysis
ocean analyze process "Analyze performance patterns and identify optimization opportunities" <benchmark_id>
```

## Examples

### Summary Analysis
```bash
# Generate comprehensive benchmark summary
ocean analyze summary 8c59d4a7_longcut_20251001_203653
```

### Task-Specific Analysis
```bash
# Analyze a specific task for failure patterns
ocean analyze benchmark_task 8c59d4a7_longcut_20251001_203653 task_123
```

### Custom Analysis
```bash
# Run custom analysis with specific focus
ocean analyze process "Focus on error patterns and success factors" 8c59d4a7_longcut_20251001_203653
```

### Analysis Output

The Kraken Agent generates:
- **Benchmark Summary Analysis Results**: SQL template execution and data insights
- **Task Analysis Results**: Detailed failure pattern analysis with programmatic details
- **Final Report**: Professional analysis report with executive summary
- **File Organization**: All artifacts saved to Modal volume `/data/benchmarks/<benchmark_id>/`

## Analysis Features

### Research Phase
- **Benchmark Summary Analysis**: Automated SQL template execution for comprehensive data collection
- **Task-Specific Analysis**: Deep-dive analysis of individual tasks with programmatic details extraction
- **Instruction Detection**: Automatically detects analysis type and runs appropriate SQL templates
- **Ocean SDK Integration**: Direct database queries using Ocean's structured API
- **Data Collection**: Systematic gathering of benchmark metrics and statistics
- **File Management**: Automatic saving of analysis artifacts to Modal volume

### Analysis Types
- **Summary Analysis**: Runs deterministic SQL templates for comprehensive benchmark overview
- **Task Analysis**: Runs task-specific analysis for detailed failure pattern investigation with programmatic details
- **Custom Analysis**: Flexible analysis with any custom instruction

### Report Phase
- **Professional Report Generation**: Structured analysis reports with executive summaries
- **Multi-Agent Workflow**: Specialized agents for planning, writing, and finalizing reports
- **Enhanced Grep Tool**: Advanced pattern searching with smallest enclosing block detection
- **Content Organization**: Clear sections for findings, analysis, and recommendations
- **File Integration**: Seamless reading and processing of research artifacts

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
- **Persistent Deployment**: Kraken Agent runs on Modal's cloud infrastructure
- **Volume Storage**: Persistent file storage with `kraken-data` volume
- **Function Deployment**: `run_analysis` function deployed as `ocean-kraken` app
- **LangSmith Integration**: Comprehensive tracing and observability

### Multi-Agent Workflow
- **Research Phase**: Benchmark summary analysis, data collection, and file generation
- **Report Phase**: Planning, writing, and finalizing professional reports
- **State Management**: LangGraph state management across agent transitions
- **Tool Integration**: Seamless tool usage across all agents

## Configuration

### Prerequisites

1. **Modal Setup**: Ensure Modal is installed and authenticated
   ```bash
   pip install modal
   modal token new
   ```

2. **Database Access**: Verify your database connection
   ```bash
   ocean db raw "SELECT COUNT(*) FROM benchmark_runs"
   ```

3. **Secrets**: Ensure Modal secrets are configured:
   - `anthropic`: Contains `ANTHROPIC_API_KEY`
   - `langsmith-secret`: Contains `LANGCHAIN_API_KEY`

## Troubleshooting

### Common Issues

1. **Function Not Deployed**: Run `ocean analyze deploy` first
2. **Volume Not Found**: The system will create the `kraken-data` volume automatically
3. **File Reading Issues**: Check Modal volume permissions and file paths
4. **LangSmith Traces Missing**: Verify `langsmith-secret` is configured in Modal

### Getting Help

```bash
# Show all available commands
ocean --help

# Show analyze command help
ocean analyze --help

# Deploy the Ocean Agent
ocean analyze deploy

# Test analysis
ocean analyze run <benchmark_id>
```

## Advanced Usage

### Custom Analysis Instructions

```bash
# Focus on specific aspects
ocean analyze process "Analyze error patterns and success factors" <benchmark_id>

# Performance analysis
ocean analyze process "Focus on performance metrics and optimization opportunities" <benchmark_id>

# Detailed investigation
ocean analyze process "Provide detailed analysis of task failures and recommendations" <benchmark_id>
```

### File Management

All analysis artifacts are automatically saved to the Modal volume:
- Location: `/data/benchmarks/<benchmark_id>/`
- Files: `benchmark_summary_analysis.md`, `task_analysis_<task_id>.md`, `final_report.md`
- Persistence: Files persist across analysis runs
- Modal-Only: All file operations restricted to Modal cloud environment

## Development

The Kraken Agent is built with:
- **LangGraph**: Multi-agent workflow orchestration
- **Modal**: Cloud deployment and persistent storage
- **LangChain**: LLM integration and tool calling
- **Ocean SDK**: Database queries and data access
- **LangSmith**: Observability and tracing
- **PostgreSQL**: Data storage and querying

### Key Files

- `kraken_agent.py`: Main Modal deployment and orchestration
- `kraken_client.py`: Local client interface for Modal functions
- `research_agent_loop.py`: Research phase multi-agent system
- `report_agent_loop.py`: Report phase multi-agent system
- `agent_tools.py`: 5 core tools (write_file, list_files, read_file, run_code, grep)
- `constants.py`: SQL templates and system prompts (optimized)
- `commands_analyze.py`: CLI command interface
- `modal_app.py`: Modal deployment configuration