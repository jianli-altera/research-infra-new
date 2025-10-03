# Ocean Agent - AI-Powered Analysis

The Ocean Agent is an advanced AI-powered tool for comprehensive benchmark analysis, built with LangGraph and featuring Modal sandbox integration for secure code execution.

## Features

🤖 **AI-Powered Analysis**
- LangGraph-based conversational AI for benchmark analysis
- Real-time database querying with natural language
- Comprehensive benchmark summaries with statistical analysis
- GPT fallback support for reliability

🔒 **Modal Sandbox Integration**
- Secure code execution in isolated Modal containers
- Enhanced security for all analysis operations
- Scalable cloud-based processing

💬 **Interactive Chat Interface**
- Deep analysis through conversational interface
- Natural language database queries
- Real-time insights and recommendations

## Installation

The Ocean Agent is included with Fundamental Ocean. No additional installation required.

## Usage

### Generate Benchmark Summary

```bash
# Standard analysis
ocean analyze summary <benchmark_id>

# With Modal sandbox (enhanced security)
ocean analyze summary <benchmark_id> --modal
```

### Interactive Chat Analysis

```bash
# Standard chat
ocean analyze chat <benchmark_id>

# With Modal sandbox
ocean analyze chat <benchmark_id> --modal
```

### Model Selection

```bash
# Use specific model
ocean analyze summary <benchmark_id> --model claude-sonnet-4-5-20250929
ocean analyze chat <benchmark_id> --model gpt-4o
```

## Examples

### Comprehensive Benchmark Analysis

```bash
# Generate detailed summary
ocean analyze summary 8c59d4a7_longcut_20251001_203653

# Use Modal sandbox for enhanced analysis
ocean analyze summary 8c59d4a7_longcut_20251001_203653 --modal
```

### Interactive Analysis

```bash
# Start interactive chat
ocean analyze chat 8c59d4a7_longcut_20251001_203653

# Chat with Modal sandbox
ocean analyze chat 8c59d4a7_longcut_20251001_203653 --modal
```

## Verified Benchmark IDs

The Ocean Agent has been tested with these benchmark IDs:

- **High-Volume**: `3f612998_longcut_20251001_062401` (827 tasks)
- **Medium-Volume**: `8c59d4a7_longcut_20251001_203653` (56 tasks)  
- **Standard**: `46b6cbae_longcut_20250930_050106` (25 tasks)

## Analysis Features

### Comprehensive Summaries
- **Benchmark Overview**: Task counts, success rates, performance metrics
- **Verification Statistics**: Score distributions, success/failure analysis
- **Task Breakdown**: Detailed success and failure categorization
- **Prompt Analysis**: LLM-powered analysis of prompt patterns and effectiveness
- **Success Cases**: Detailed analysis of why tasks succeeded
- **Failure Cases**: Root cause analysis of task failures
- **Recommendations**: Actionable insights for improvement

### Interactive Chat Capabilities
- **Natural Language Queries**: Ask questions about benchmark data
- **Real-time Analysis**: Get instant insights and statistics
- **Deep Dives**: Explore specific tasks, patterns, or trends
- **Custom Queries**: Run custom SQL queries through natural language

## Technical Architecture

### Core Components
- **OceanAgent**: Main agent class with LangGraph integration
- **ModalOceanAgent**: Enhanced version with Modal sandbox support
- **SummaryGenerator**: Handles comprehensive benchmark analysis
- **DatabaseTools**: Natural language to SQL conversion
- **Constants**: System prompts and SQL templates

### Modal Integration
- **Secure Execution**: All code runs in isolated Modal containers
- **Scalable Processing**: Cloud-based analysis for large datasets
- **Enhanced Security**: Sandboxed environment prevents data exposure

### LLM Support
- **Primary**: Anthropic Claude (claude-sonnet-4-5-20250929)
- **Fallback**: OpenAI GPT-4o for reliability
- **Model Selection**: Choose your preferred model via CLI

## Configuration

The Ocean Agent uses the same database configuration as Fundamental Ocean. No additional setup required.

## Troubleshooting

### Common Issues

1. **LLM Initialization Failed**: The agent will automatically fall back to GPT-4o
2. **Modal Connection Issues**: Ensure Modal is properly configured and authenticated
3. **Database Access**: Verify your database connection is working with `ocean db raw "SELECT 1"`

### Getting Help

```bash
# Show all available commands
ocean --help

# Show analyze command help
ocean analyze --help

# Test database connection
ocean db raw "SELECT COUNT(*) FROM benchmark_runs"
```

## Advanced Usage

### Custom Analysis

The Ocean Agent supports custom analysis through the interactive chat interface:

```bash
# Start chat and ask specific questions
ocean analyze chat <benchmark_id>
> What's the success rate for tasks with "model" in the name?
> Show me the top 10 highest scoring tasks
> Analyze the prompt patterns for failed tasks
```

### Modal Sandbox Benefits

When using `--modal` flag:
- Enhanced security for code execution
- Scalable cloud processing
- Isolated environment for analysis
- Better performance for large datasets

## Development

The Ocean Agent is built with:
- **LangGraph**: For conversational AI workflows
- **Modal**: For secure cloud execution
- **LangChain**: For LLM integration and tool calling
- **PostgreSQL**: For data storage and querying
