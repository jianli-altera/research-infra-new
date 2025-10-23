# Benchmarking System Documentation

📍 **[Root](../../README.md)** > **[Benchmarking](../README.md)** > Docs

> **📖 Related Documentation**:
> - **Project overview**: [AGENT_GUIDE.md](../../AGENT_GUIDE.md) - See "Benchmarking System" section
> - **Query results**: [Ocean SDK](../../fundamental-ocean/fundamental_ocean/docs/README.md) - Query benchmark data programmatically
> - **RL Environment**: [rl_env](../../rl_env/README.MD) - Execution environment for agents

Welcome to the benchmarking system documentation. This system provides automated testing and verification for spreadsheet AI agents through browser automation and programmatic scoring.

## What is the Benchmarking System?

The benchmarking system orchestrates end-to-end testing of AI agents working with spreadsheets. It:
- Runs tasks via Playwright automation (Shortcut) or AWS-based execution (Longcut)
- Validates outputs against golden reference files
- Scores performance using both programmatic and AI-based evaluation
- Provides rich debugging tools including videos, traces, and diff visualization

## Quick Start

New to the system? Start here:
1. Read the main [../README.md](../README.md) for setup and deployment instructions
2. Review [architecture/overview.md](architecture/overview.md) to understand the system architecture
3. Check [task_running/overview.md](task_running/overview.md) to learn how tasks execute

## Documentation Structure

### Architecture
Core system design and data flow diagrams.

- [**overview.md**](architecture/overview.md) - High-level architecture, components, API connection, unified data model
- [**workflow_shortcut.md**](architecture/workflow_shortcut.md) - Detailed Shortcut (Modal + Playwright) execution flow
- [**workflow_longcut.md**](architecture/workflow_longcut.md) - Detailed Longcut (AWS + Excel Desktop) execution flow

### Task Running
How benchmark tasks are executed in different modes.

- [**overview.md**](task_running/overview.md) - Task execution overview, entry points, comparison of Shortcut vs Longcut
- [**shortcut_details.md**](task_running/shortcut_details.md) - Shortcut-specific implementation details, debugging features
- [**longcut_details.md**](task_running/longcut_details.md) - Longcut-specific implementation details, AWS integration

### Verification
Automated scoring and validation system.

- [**overview.md**](verification/overview.md) - Verification architecture, flow, scoring methodology
- [**verifiers.md**](verification/verifiers.md) - Different verifier types (accuracy, placement, root-cause, etc.)

### Data Management
Storage architecture and data models.

- [**README.md**](data/README.md) - Three-tier storage architecture (PostgreSQL, Ocean, GCS), data flow
- [**task_definitions.md**](data/task_definitions.md) - Task definition schema and configuration
- [**scores.md**](data/scores.md) - Score data models and persistence

### API Documentation
REST API endpoints and architecture.

- [**README.md**](api/README.md) - v1 REST API reference, endpoints, usage examples
- [**ARCHITECTURE.md**](api/ARCHITECTURE.md) - v1 API architecture, design principles, adding endpoints

### Frontend Integration
How the UI connects to the backend.

- [**connection_architecture.md**](frontend/connection_architecture.md) - REST API integration, authentication, request patterns
- [**api_reference.md**](frontend/api_reference.md) - Legacy API endpoint reference

## Common Workflows

### For Operators

**Running a benchmark:**
1. Deploy the service: [../README.md#deployment](../README.md)
2. Submit tasks via API: [frontend/api_reference.md](frontend/api_reference.md)
3. Monitor execution: [architecture/overview.md#polling-strategy](architecture/overview.md)
4. Review scores: [data/scores.md](data/scores.md)

**Debugging failures:**
1. Check execution logs in Modal
2. View video recordings (Shortcut only): [task_running/shortcut_details.md](task_running/shortcut_details.md)
3. Inspect colored output files: [verification/overview.md#visual-annotation](verification/overview.md)
4. Review conversation traces in Ocean database

### For Developers

**Adding new features:**
- Start with [architecture/overview.md](architecture/overview.md) to understand the system
- Find relevant code in [architecture/overview.md#finding-code](architecture/overview.md)
- Check API patterns in [frontend/connection_architecture.md](frontend/connection_architecture.md)

**Creating new verifiers:**
- Read [verification/verifiers.md](verification/verifiers.md)
- Follow the guide in [verification/overview.md#adding-new-verifiers](verification/overview.md)

**Understanding data storage:**
- Review storage tiers: [data/README.md#storage-layers](data/README.md)
- Check file organization: [data/README.md#file-organization](data/README.md)
- Learn query patterns: [data/README.md#query-patterns](data/README.md)

**Working with the unified data model:**
- See type definitions: [architecture/overview.md#unified-data-model](architecture/overview.md)
- Understand adapters: [architecture/overview.md#adapters](architecture/overview.md)

## Key Concepts

**Benchmark Types:**
- **Shortcut**: Fast iteration with Playwright, rich debugging (videos, traces)
- **Longcut**: Production benchmarking with native Excel Desktop, multi-turn support

**Verification:**
- **Programmatic**: Automated cell-by-cell comparison with tolerance
- **Manual**: Human grading through UI

**Data Storage:**
- **PostgreSQL**: Operational data, fast queries
- **Ocean Database**: Analytics warehouse, trace storage
- **GCS Volume**: Large files (spreadsheets, videos, traces)

## Finding Information

| I want to... | See... |
|-------------|--------|
| Understand the overall system | [architecture/overview.md](architecture/overview.md) |
| Run my first benchmark | [../README.md](../README.md) |
| Use v1 REST API endpoints | [api/README.md](api/README.md) |
| Understand v1 API architecture | [api/ARCHITECTURE.md](api/ARCHITECTURE.md) |
| Learn how Shortcut works | [task_running/shortcut_details.md](task_running/shortcut_details.md) |
| Learn how Longcut works | [task_running/longcut_details.md](task_running/longcut_details.md) |
| Understand verification scoring | [verification/overview.md](verification/overview.md) |
| Add a new verifier type | [verification/verifiers.md](verification/verifiers.md) |
| Understand data storage | [data/README.md](data/README.md) |
| Work with task definitions | [data/task_definitions.md](data/task_definitions.md) |
| Connect frontend to backend | [frontend/connection_architecture.md](frontend/connection_architecture.md) |
| See legacy API endpoints | [frontend/api_reference.md](frontend/api_reference.md) |
| Debug execution flows | [architecture/workflow_shortcut.md](architecture/workflow_shortcut.md) or [architecture/workflow_longcut.md](architecture/workflow_longcut.md) |

## Related Resources

- **Main README**: [../README.md](../README.md) - Setup, deployment, quick start
- **Service Code**: `../service/` - FastAPI backend implementation
- **Runners**: `../runners/` - Playwright automation
- **Verification**: `../programmatic_verification/` - Verifier implementations
- **CLI Tools**: `../cli/` - Command-line utilities
- **Frontend**: `../../benchmark_ui/` - Next.js dashboard

## Contributing to Documentation

When adding new documentation:
1. Place files in the appropriate category folder
2. Update this README.md with links to new documents
3. Follow the existing style and structure
4. Include code references with file paths and line numbers
5. Add cross-references to related documentation

---

**Last Updated**: 2025-10-22
