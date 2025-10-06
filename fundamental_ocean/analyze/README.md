# Ocean Agent - AI-Powered Analysis

The Ocean Agent is an advanced AI-powered tool for comprehensive benchmark analysis, built with LangGraph and featuring Modal cloud deployment for scalable, secure analysis operations.

## Features

🤖 **Multi-Agent Analysis Framework**
- LangGraph-based multi-agent system with research and report phases
- Real-time database querying with Ocean SDK integration
- Comprehensive benchmark summaries with statistical analysis
- Claude 3.5 Sonnet for advanced reasoning and analysis

☁️ **Modal Cloud Deployment**
- Persistent cloud deployment for fast, reliable analysis
- Scalable processing with Modal's infrastructure
- Persistent storage with Modal volumes for file management
- LangSmith tracing for observability and debugging

📊 **Comprehensive Analysis Workflow**
- Research phase: Database analysis and data collection
- Report phase: Professional report generation and formatting
- File management: Automatic saving and organization of analysis artifacts

## Installation

The Ocean Agent is included with Fundamental Ocean. No additional installation required.

## Usage

Runs on a persistent deployment with:
- App name: `ocean-kraken`
- Function: `run_analysis`
- Volume: `kraken-data` (for persistent file storage)

### Run Analysis

```bash
# Run complete analysis workflow (research + report)
ocean analyze run <benchmark_id>

# With custom instruction
ocean analyze run <benchmark_id> --instruction "Analyze the performance patterns and identify optimization opportunities"

# With specific model
ocean analyze run <benchmark_id> --model claude-3-5-sonnet-20241022
```

## Examples

### Complete Analysis Workflow

```bash
# 1. Run comprehensive analysis
ocean analyze run 8c59d4a7_longcut_20251001_203653

# 2. Run with custom analysis focus
ocean analyze run 8c59d4a7_longcut_20251001_203653 --instruction "Focus on error patterns and success factors"
```

### Analysis Output

The Ocean Agent generates:
- **Database Analysis Results**: SQL template execution and data insights
- **Final Report**: Professional analysis report with executive summary
- **File Organization**: All artifacts saved to Modal volume `/data/benchmarks/<benchmark_id>/`

## Verified Benchmark IDs

The Ocean Agent has been tested with these benchmark IDs:

- **High-Volume**: `3f612998_longcut_20251001_062401` (827 tasks)
- **Medium-Volume**: `8c59d4a7_longcut_20251001_203653` (56 tasks)  
- **Standard**: `46b6cbae_longcut_20250930_050106` (25 tasks)

## Analysis Features

### Research Phase
- **Database Analysis**: Automated SQL template execution for comprehensive data collection
- **Ocean SDK Integration**: Direct database queries using Ocean's structured API
- **Data Collection**: Systematic gathering of benchmark metrics and statistics
- **File Management**: Automatic saving of analysis artifacts to Modal volume

### Report Phase
- **Professional Report Generation**: Structured analysis reports with executive summaries
- **Multi-Agent Workflow**: Specialized agents for planning, writing, and finalizing reports
- **Content Organization**: Clear sections for findings, analysis, and recommendations
- **File Integration**: Seamless reading and processing of research artifacts

### File Management
- **Persistent Storage**: All files saved to Modal volume for cross-session persistence
- **Organized Structure**: Files organized by benchmark ID in `/data/benchmarks/<benchmark_id>/`
- **Automatic Cleanup**: Proper file organization and management

## Technical Architecture

### Core Components
- **ModalOceanAgent**: Main orchestrator with research and report phases
- **ResearchAgentLoop**: Multi-agent system for database analysis and data collection
- **ReportAgentLoop**: Multi-agent system for professional report generation
- **AgentTools**: File management, database queries, and code execution tools
- **Constants**: SQL templates and system prompts

### Modal Cloud Deployment
- **Persistent Deployment**: Ocean Agent runs on Modal's cloud infrastructure
- **Volume Storage**: Persistent file storage with `kraken-data` volume
- **Function Deployment**: `run_analysis` function deployed as `ocean-kraken` app
- **LangSmith Integration**: Comprehensive tracing and observability

### Multi-Agent Workflow
- **Research Phase**: Database analysis, data collection, and file generation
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
ocean analyze run <benchmark_id> --instruction "Analyze error patterns and success factors"

# Performance analysis
ocean analyze run <benchmark_id> --instruction "Focus on performance metrics and optimization opportunities"

# Detailed investigation
ocean analyze run <benchmark_id> --instruction "Provide detailed analysis of task failures and recommendations"
```

### File Management

All analysis artifacts are automatically saved to the Modal volume:
- Location: `/data/benchmarks/<benchmark_id>/`
- Files: `database_analysis_results.md`, `final_report.md`
- Persistence: Files persist across analysis runs

## Development

The Ocean Agent is built with:
- **LangGraph**: Multi-agent workflow orchestration
- **Modal**: Cloud deployment and persistent storage
- **LangChain**: LLM integration and tool calling
- **Ocean SDK**: Database queries and data access
- **LangSmith**: Observability and tracing
- **PostgreSQL**: Data storage and querying

### Key Files

- `modal_ocean_agent.py`: Main Modal deployment and orchestration
- `research_agent_loop.py`: Research phase multi-agent system
- `report_agent_loop.py`: Report phase multi-agent system
- `agent_tools.py`: File management and database tools
- `commands_analyze.py`: CLI command interface
