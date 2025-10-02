# Ocean Agent

## Overview
The Ocean Agent is a LangGraph-based AI agent specialized in analyzing benchmark runs and ML research data. It uses a PostgreSQL database to store and analyze benchmark results, agent traces, and verification data.

## Installation

### Prerequisites
- Python 3.8 or higher
- PostgreSQL database access
- Git

### Step 1: Install Ocean
```bash
# Clone the repository
git clone https://github.com/your-org/fundamental-ocean.git
cd fundamental-ocean

# Install Ocean using pip
pip install -e .

# Or install in development mode
pip install -e .[dev]
```

### Step 2: Verify Installation
```bash
# Test the installation
ocean --help

# Test database connection
ocean db raw "SELECT 1 as test"
```

## Quick Start

### Basic Usage
```bash
# Analyze a benchmark run
ocean chat <benchmark_run_id>

# Example with a verified benchmark
ocean chat 8c59d4a7_longcut_20251001_203653
```

### Interactive Mode
```bash
# Start interactive chat
ocean chat

# Then provide benchmark ID when prompted
# Or ask questions about specific benchmarks
```

## Verified Benchmark IDs

The Ocean Agent has been tested and verified to work with the following benchmark IDs:

### High-Volume Benchmarks (100+ tasks)
- `3f612998_longcut_20251001_062401` (827 tasks) - Largest benchmark
- `563f9931_longcut_20250929_172725` (132 tasks) - High success rate
- `d91937ed_longcut_20250928_225551` (131 tasks) - Excellent performance

### Medium-Volume Benchmarks (50-99 tasks)
- `410ef6be_longcut_20250929_185225` (93 tasks) - Balanced performance
- `c30077b1_longcut_20250929_232707` (74 tasks) - Good for analysis
- `8c59d4a7_longcut_20251001_203653` (56 tasks) - Previously tested

### Standard Benchmarks (25-49 tasks)
- `46b6cbae_longcut_20250930_050106` (25 tasks) - Quick testing
- `88b8f32d_longcut_20250930_182548` (30 tasks) - Good for development
- `801b1e69_longcut_20251001_175150` (25 tasks) - High success rate

For a complete list of verified benchmark IDs, see [VERIFIED_BENCHMARK_IDS.md](../VERIFIED_BENCHMARK_IDS.md).

## Troubleshooting

### Common Issues

#### Database Connection Errors
```bash
# Check if DATABASE_URL is set
echo $DATABASE_URL

# Test database connection
ocean db raw "SELECT 1 as test"
```

#### Missing Dependencies
```bash
# Install all required packages
pip install -r requirements.txt

# Or install Ocean Agent dependencies specifically
pip install langchain langchain-openai langchain-anthropic langgraph psycopg2-binary
```

#### Benchmark ID Not Found
```bash
# List available benchmark IDs
ocean db raw "SELECT DISTINCT benchmark_run_id FROM traces WHERE trace_type = 'benchmark' LIMIT 10"

# Use a verified benchmark ID from the list above
```

#### Analysis Generation Errors
- Ensure the benchmark has verification data
- Check that the benchmark ID exists in the database
- Verify database permissions for reading traces and verification_results tables

## Architecture & Flow

## Core Components

### 1. Agent State (AgentState)
```python
class AgentState(TypedDict):
    messages: Annotated[List[BaseMessage], add_messages]  # Conversation history
    benchmark_run_id: Optional[str]                       # Current benchmark being analyzed
    benchmark_data: Optional[Dict[str, Any]]              # Cached benchmark data
    system_context: Optional[str]                         # System prompt context
    is_initial_message: Optional[bool]                    # Flag for first message handling
```

### 2. Database Layer (PostgresDB)
- **Purpose**: Provides a clean interface to PostgreSQL database
- **Key Method**: `execute_raw_query(sql) -> List[Dict]`
- **Features**: 
  - Automatic connection management
  - Dict cursor for easy data access
  - Error handling for connection issues

### 3. Language Models
- **Primary LLM**: Claude 3.5 Sonnet (default) or GPT-4o-mini
- **SQL LLM**: Claude 3.5 Sonnet with temperature=0.0 for consistent analysis
- **Purpose**: 
  - Primary LLM handles conversation and tool calls
  - SQL LLM generates prompt analysis and recommendations

## LangGraph Architecture

### Graph Structure
```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│   ENTRY     │───▶│    AGENT    │───▶│   TOOLS     │
│   POINT     │    │   (LLM)     │    │  (SQL Tool) │
└─────────────┘    └─────────────┘    └─────────────┘
                           ▲                   │
                           └───────────────────┘
```

### Nodes

#### 1. Agent Node (`_call_model`)
- **Purpose**: Processes user messages and generates responses
- **Input**: AgentState with messages and system context
- **Process**:
  - Injects system context if present
  - Calls the primary LLM with conversation history
  - Returns AI response message
- **Output**: Updated state with AI message

#### 2. Tools Node (`ToolNode`)
- **Purpose**: Executes tool calls made by the agent
- **Available Tools**: `run_sql` tool for database queries
- **Process**:
  - Receives tool calls from agent
  - Executes SQL queries against database
  - Returns results to agent
- **Output**: Tool execution results

### Decision Logic (`_should_continue`)
- **Purpose**: Determines whether to continue to tools or end conversation
- **Logic**:
  - Checks if last message contains tool calls
  - Returns "continue" if tools needed
  - Returns "end" if no tools required
- **Flow Control**: Enables multi-turn tool usage

## Tools

### SQL Tool (`run_sql`)
```python
@tool("run_sql")
def _run_sql(natural_language_query: str) -> str:
    """
    Run a SQL query against the Ocean database using natural language.
    Returns a JSON string with results and diagnostics.
    """
```

**Features**:
- Natural language to SQL conversion
- Comprehensive database schema context
- Example queries for common analysis tasks
- Error handling and diagnostics
- JSON-formatted results

**Example Queries**:
1. **Overview Statistics**: Task counts, agent/model diversity, timing
2. **Verification Analysis**: Score distributions, success rates
3. **Task Breakdown**: Success/failure categorization
4. **Failure Patterns**: Common failure reasons and frequencies
5. **Prompt Analysis**: User prompt patterns and effectiveness

## Initial Summary Generation

### Process Flow
1. **Initialization**: If `benchmark_run_id` provided during `__init__`
2. **Data Collection**: Executes 8 comprehensive SQL queries
3. **Analysis**: Uses LLM to analyze prompts and generate insights
4. **Formatting**: Creates structured markdown summary
5. **Caching**: Stores result in `self.initial_summary`

### SQL Queries Executed
1. **Overview**: Basic benchmark statistics
2. **Verification Stats**: Score distributions and metrics
3. **Task Breakdown**: Success/failure categorization
4. **Failure Patterns**: Common failure reasons
5. **User Prompts**: Agent/model performance by prompt
6. **Prompt Analysis**: Detailed prompt pattern analysis
7. **Success Cases**: High-performing tasks with analysis
8. **Failure Cases**: Low-performing tasks with analysis

### LLM Analysis Features
- **Prompt Effectiveness Analysis**: One-sentence explanations for success/failure
- **Recommendations Generation**: Actionable insights based on analysis
- **Pattern Recognition**: Identifies common success/failure patterns
- **Technical Insights**: Specific technical details about prompt quality

## Chat Flow

### 1. Initial Message Handling
```python
if self.initial_summary and (not message_clean or message_clean in ["hi", "hello", "start", "begin", "summary"]):
    return self.initial_summary
```
- **Trigger**: Empty message or greeting keywords
- **Action**: Returns pre-generated summary immediately
- **Benefit**: No LLM round-trip required for initial analysis

### 2. Normal Chat Flow
1. **System Context Setup**: Injects specialized system prompt
2. **Graph Execution**: Runs LangGraph workflow
3. **Tool Usage**: Agent can query database as needed
4. **Response Generation**: Returns final analysis

### 3. System Prompt
```
You are the Ocean Agent, an AI assistant specialized in analyzing benchmark runs and ML research data.

Current Date and Time: {timestamp}
You have access to a PostgreSQL database containing benchmark runs, tasks, verification results, and agent traces.

IMPORTANT:
- When asked about data, call the `run_sql` tool with a clear natural-language request.
- Do NOT invent numbers—query the DB and show the SQL that was executed.
```

## Key Features

### 1. Pre-Generated Analysis
- **Benefit**: Instant response for initial queries
- **Content**: Comprehensive benchmark analysis
- **Scope**: 8 sections covering all aspects of performance

### 2. Dynamic Analysis
- **LLM-Based**: Uses Claude for prompt analysis
- **Specific**: Tailored to each individual prompt
- **Actionable**: Provides concrete improvement suggestions

### 3. Database Integration
- **Real-Time**: Queries live database data
- **Comprehensive**: Covers all benchmark aspects
- **Efficient**: Optimized SQL queries for performance

### 4. Error Handling
- **Graceful Degradation**: Continues with partial data
- **Error Reporting**: Clear error messages in output
- **Fallback Strategies**: Default recommendations when analysis fails

## Usage Patterns

### 1. Initial Analysis
```bash
ocean chat benchmark_run_id
# Returns: Comprehensive pre-generated analysis
```

### 2. Follow-up Questions
```bash
ocean chat "What were the most common failure patterns?"
# Returns: Dynamic analysis using SQL queries
```

### 3. Specific Queries
```bash
ocean chat "Show me all tasks with scores above 8"
# Returns: Custom SQL query results
```

## Performance Characteristics

### 1. Initial Summary
- **Generation Time**: ~5-10 seconds (8 SQL queries + LLM analysis)
- **Response Time**: Instant (pre-generated)
- **Content**: Comprehensive 8-section analysis

### 2. Dynamic Queries
- **Response Time**: 2-5 seconds (LLM + SQL)
- **Flexibility**: Handles any natural language query
- **Accuracy**: High (uses real database data)

### 3. Memory Usage
- **State Management**: LangGraph MemorySaver
- **Context Window**: Efficient message handling
- **Tool Calls**: Minimal overhead

## Database Schema Integration

The agent has deep knowledge of the database schema including:
- **Tables**: traces, agent_traces, tasks, verification_results, etc.
- **Relationships**: Foreign key relationships and joins
- **Data Types**: Column types and constraints
- **Indexes**: Performance optimization hints

This enables the agent to generate efficient, accurate SQL queries for any analysis request.

## Extensibility

### 1. New Tools
- Add new tools to the `tools` list in `_build_graph`
- Implement tool functions with `@tool` decorator
- Update system prompt to mention new capabilities

### 2. New Analysis Types
- Add SQL queries to `_generate_initial_summary`
- Implement analysis functions
- Update formatting in `_format_initial_summary`

### 3. New Models
- Modify `__init__` to support additional LLM providers
- Update model selection logic
- Test with different temperature settings

This architecture provides a robust, scalable foundation for benchmark analysis with excellent user experience and comprehensive insights.
