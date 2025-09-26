# Fundamental Ocean

A powerful command-line interface for querying PostgreSQL databases with advanced filtering capabilities, smart SQL generation, and rich JSON export features.

## Features

🚀 **Smart Query Building**
- Automatic WHERE/HAVING clause detection
- Support for aggregate functions with proper SQL generation
- Nested field exclusion with dot notation

🔍 **Advanced Filtering**
- Filter executions, verifications, and tasks
- Support for complex conditions with AND, OR, parentheses
- Aggregate function support (AVG, COUNT, MIN, MAX)

📊 **Multiple Output Formats**
- Table format (human-readable, default)
- JSON format (with full nested data and selective field exclusion)
- CSV format (spreadsheet-compatible)

🎛️ **Flexible Configuration**
- Environment variable configuration
- No hardcoded credentials
- Easy deployment and sharing

## Installation

### From PyPI (Recommended)

```bash
pip install fundamental-ocean
```

### From Source

```bash
git clone https://github.com/altera-ai/fundamental-ocean.git
cd fundamental-ocean
pip install -e .
```

## Configuration

Set up your database connection using environment variables:

### Option 1: Full Connection String
```bash
export DATABASE_URL="postgresql://user:password@host:port/database"
```

### Option 2: Individual Components
```bash
export DB_HOST="your-host"
export DB_PORT="5432"
export DB_NAME="your-database"
export DB_USER="your-username"
export DB_PASSWORD="your-password"
```

## Quick Start

```bash
# Show available commands
ocean --help

# Show example queries
ocean examples

# Query executions with filtering
ocean executions --filter "avg_verification_score > 8" --limit 10

# Export to JSON with field exclusion
ocean executions --format json --exclude verifications.agent_trace --limit 5 > results.json

# Get database schema information
ocean schema traces
```

## Usage Examples

### Basic Queries

```bash
# Find high-performing executions
ocean executions --filter "avg_verification_score > 9" --limit 10

# Find executions for a specific task
ocean executions --filter "t.task_id = 'Task_35'" --limit 5

# Find executions by agent and environment
ocean executions --filter "at.agent_name = 'shortcut' AND t.code_execution_environment = 'spreadjs'"
```

### Advanced Filtering

```bash
# Complex conditions with aggregate functions
ocean executions --where "t.code_execution_environment = 'spreadjs'" --having "AVG(vr.score) > 8"

# Recent high-performing executions
ocean executions --filter "t.started_at > NOW() - INTERVAL '7 days' AND avg_verification_score > 8"
```

### Data Export and Analysis

```bash
# Export full data to JSON
ocean executions --filter "avg_verification_score > 7" --format json > full_data.json

# Export without large nested objects (lighter files)
ocean executions --format json --exclude verifications.verifier_agent_trace agent_trace.message_history > light_data.json

# Export to CSV for spreadsheet analysis
ocean verifications --filter "vr.score > 8" --format csv > high_scores.csv
```

### Field Exclusion (JSON only)

Control exactly what data is included in JSON exports:

```bash
# Exclude entire sections
ocean executions --format json --exclude verifications agent_trace

# Exclude specific nested fields
ocean executions --format json --exclude verifications.verifier_agent_trace

# Fine-grained exclusions
ocean executions --format json --exclude agent_trace.message_history verifications.metadata
```

## Database Schema

The CLI expects a PostgreSQL database with tables for executions, verifications, agent traces, and tasks. Use the schema command to explore your database structure:

```bash
ocean schema traces
ocean schema verification_results
ocean schema agent_traces
ocean schema tasks
```

## Available Commands

- **`executions`**: Query execution traces with aggregated verification scores
- **`verifications`**: Query individual verification results
- **`tasks`**: Query task definitions with performance statistics
- **`schema`**: Show database table schemas
- **`examples`**: Show detailed usage examples

## Field Reference

### Execution Queries
**Non-aggregate fields** (use in `--filter` or `--where`):
- `t.task_id`, `t.benchmark_run_id`, `t.duration_ms`
- `t.code_execution_environment`, `t.source`
- `at.agent_name`, `at.model`

**Aggregate fields** (use in `--filter` or `--having`):
- `AVG(vr.score)`, `COUNT(vr.verification_id)`
- `MIN(vr.score)`, `MAX(vr.score)`
- Or use aliases: `avg_verification_score`, `verification_count`

### Verification Queries
- `vr.verification_id`, `vr.score`, `vr.type`
- `vr.task_id`, `vr.benchmark_run_id`
- `t.code_execution_environment`
- `at.agent_name`, `at.model`

## Output Formats

### Table Format (Default)
Human-readable tabular output perfect for terminal viewing.

### JSON Format
Rich structured data with full nested objects. Supports field exclusion for customized exports.

### CSV Format
Comma-separated values suitable for spreadsheet applications and data analysis tools.

## Performance Tips

1. **Use limits** (`--limit N`) for large datasets
2. **Exclude large fields** when exporting JSON to reduce file size
3. **Use specific filters** to reduce query time
4. **Export to files** for large result sets

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## License

MIT License - see LICENSE file for details.

## Support

- 🐛 **Bug Reports**: [GitHub Issues](https://github.com/altera-ai/fundamental-ocean/issues)
- 📖 **Documentation**: [GitHub README](https://github.com/altera-ai/fundamental-ocean#readme)
- 💬 **Questions**: Open an issue with the "question" label

## Changelog

### v1.0.0
- Initial public release
- Smart query building with automatic WHERE/HAVING detection
- Multiple output formats (table, JSON, CSV)
- Nested field exclusion for JSON exports
- Comprehensive filtering capabilities
- Environment-based configuration