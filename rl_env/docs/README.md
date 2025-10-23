# RL_ENV Documentation

📍 **[Root](../../README.md)** > **[RL Env](../README.MD)** > Docs

> **📖 Related Documentation**:
> - **Project overview**: [AGENT_GUIDE.md](../../AGENT_GUIDE.md) - See "RL Environment" section and cleanup status
> - **VM Control**: [Multicut](../../multicut/README.md) - Manages Windows VMs for Excel
> - **Benchmarking**: [Benchmarking Docs](../../benchmarking/docs/README.md) - Uses rl_env for task execution

> **Reinforcement Learning Environment for Excel AI Agents**
>
> **Version**: 1.0
> **Last Updated**: 2025-10-22
> **Maintained by**: Engineering Infrastructure Team

---

## Welcome

This is the comprehensive documentation for **rl_env**, the foundational reinforcement learning infrastructure powering our Excel AI agent platform. Whether you're a product engineer shipping features, a researcher training new models, or the CTO ensuring rock-solid infrastructure, you'll find everything you need here.

---

## Quick Navigation

### 🚀 Getting Started

- **New to rl_env?** Start with the [Quick Start Guide](QUICK_START.md)
- **Want to understand the system?** Read the [Architecture Overview](ARCHITECTURE.md)
- **Need detailed API docs?** Check the [API Reference](API_REFERENCE.md)

### 🏗️ For Platform Engineers

- **Deploying to production?** Follow the [Deployment Guide](DEPLOYMENT.md)
- **Concerned about reliability?** Review [Production Gaps](PRODUCTION_GAPS.md)
- **Need examples?** Browse `rl_env/envs/sheet_env/examples/`

### 📊 For CTOs & Team Leads

- **Architecture decisions:** [Architecture Overview](ARCHITECTURE.md)
- **Production readiness:** [Production Gaps Analysis](PRODUCTION_GAPS.md)
- **Deployment checklist:** [Deployment Guide](DEPLOYMENT.md)

---

## Documentation Structure

### [ARCHITECTURE.md](ARCHITECTURE.md)
**System Design & Architecture**

Comprehensive overview of the rl_env infrastructure:
- Executive summary and key statistics
- Three environment paradigms (spreadsheet_env, sheet_env, orchestrator_env)
- Core components and their interactions
- Data flow diagrams
- Integration points with external services
- Modal infrastructure details
- Design patterns

**Best for**: Understanding how everything fits together, onboarding new engineers, making architectural decisions.

---

### [API_REFERENCE.md](API_REFERENCE.md)
**Complete API Documentation**

Detailed reference for all classes, methods, and data models:
- Sheet Environment API (SpreadsheetEnv)
- Client components (SessionClient, AgentClient, BenchmarkClient, VerificationClient)
- Orchestrator Environment API (Modal endpoints)
- Kernel Manager API
- Agent Tool Patch (LangGraph integration)
- Data models and type definitions
- Error handling patterns
- Best practices

**Best for**: Daily development, implementing features, understanding method signatures.

---

### [QUICK_START.md](QUICK_START.md)
**Get Up and Running in 10 Minutes**

Practical guide to start using rl_env immediately:
- Installation instructions
- 5-minute tutorial (setup → execute → verify)
- Common workflows with code examples
  - Task-based evaluation
  - Iterative development
  - Multi-step solutions with checkpointing
  - LangGraph agent integration
  - Batch task evaluation
- Troubleshooting common issues
- Links to examples

**Best for**: New team members, quick reference, learning by example.

---

### [DEPLOYMENT.md](DEPLOYMENT.md)
**Production Deployment Guide**

Enterprise-grade deployment documentation:
- Prerequisites and required accounts
- Environment configuration
- Modal deployment procedures
- Service dependency management
- Monitoring and observability setup
- Performance tuning recommendations
- Disaster recovery procedures
- Security checklist
- Production readiness checklist

**Best for**: DevOps engineers, platform team, production deployments.

---

### [PRODUCTION_GAPS.md](PRODUCTION_GAPS.md)
**Critical Issues & Remediation Plan**

Comprehensive production readiness assessment:
- **Assessment Verdict**: NOT production-ready (with critical issues documented)
- 9 critical issues (including security vulnerabilities)
- 11 high-priority issues
- Immediate action items
- 4-week remediation plan
- Success criteria for production deployment
- Risk assessment

**Best for**: CTOs, engineering managers, prioritizing technical debt.

---

## Core Concepts

### What is rl_env?

**rl_env** is a Python package providing **three distinct environment abstractions** for reinforcement learning agents to interact with spreadsheets:

1. **sheet_env** (Production): HTTP-based client for agent integration
2. **orchestrator_env** (Research): Modal sandboxes with persistent Jupyter kernels
3. **spreadsheet_env** (Legacy): First-generation prototype

### Key Features

✅ **Task-Based Evaluation**: Load benchmark tasks and evaluate agent performance
✅ **Checkpoint System**: Save/restore spreadsheet state for fault tolerance
✅ **Verification Integration**: Validate output against golden files
✅ **LangGraph Ready**: Seamless integration with agent frameworks
✅ **Modal-Powered**: Serverless scaling for research experiments
✅ **Multi-Environment**: Support for dev, staging, production

---

## Common Use Cases

### 1. Evaluate Agent on Benchmark Task

```python
from rl_env.envs.sheet_env import SpreadsheetEnv

async def evaluate_agent():
    # Load task
    env, task_def = await SpreadsheetEnv.from_task("Task_3")
    await env.setup()

    # Execute solution
    result = await env.execute_code(solution_code)

    # Verify
    checkpoint_id = env.tool_call_sequence[-1]
    output_bytes = await env.get_checkpoint(checkpoint_id)
    verification = await env.verify_with_bytes(
        task_id="Task_3",
        file_bytes=output_bytes
    )

    print(f"Score: {verification['score']}")
    await env.teardown()
```

See [Quick Start Guide](QUICK_START.md) for complete example.

---

### 2. LangGraph Agent Integration

```python
from rl_env.envs.sheet_env import SpreadsheetEnv
from rl_env.agent_tool_patch.execute_code import execute_code_tool
from langgraph.prebuilt import create_react_agent

async def agent_solve_task(task_id: str):
    env, task_def = await SpreadsheetEnv.from_task(task_id)
    await env.setup()

    # Inject environment into agent config
    config = {"configurable": {"spreadsheet_env": env}}
    agent = create_react_agent(model=llm, tools=[execute_code_tool])

    # Agent autonomously solves task
    result = await agent.ainvoke(
        {"messages": [{"role": "user", "content": task_def["user_query"]}]},
        config=config
    )

    await env.teardown()
```

See [API Reference](API_REFERENCE.md#agent-tool-patch-api) for details.

---

### 3. Research Experiments with Persistent State

```python
import httpx

async def run_experiment():
    # Initialize Modal sandbox
    response = await httpx.post(
        "https://production--sheet-leader-env-init-sandbox.modal.run",
        json={
            "instance_id": "exp_1",
            "run_id": "run_001",
            "notebook_id": "main",
            "task_id": "Task_3"
        }
    )
    rpc_url = response.json()["rpc_url"]

    # Execute multiple cells
    for code in experiment_cells:
        await httpx.post(
            f"{rpc_url}/exec",
            json={"notebook_id": "main", "cell_content": code}
        )

    # Get Git diff of changes
    patch = await httpx.post(
        "https://production--sheet-leader-env-get-solution-patch.modal.run",
        json={"instance_id": "exp_1", "run_id": "run_001", "notebook_id": "main"}
    )
```

See [Architecture Guide](ARCHITECTURE.md#orchestrator-env) for details.

---

## Examples

All examples are in `rl_env/envs/sheet_env/examples/`:

| Example | Description | Command |
|---------|-------------|---------|
| `example_basic.py` | Basic initialization and code execution | `python -m rl_env.envs.sheet_env.examples.example_basic` |
| `example_from_task.py` | Load task from benchmark service | `python -m rl_env.envs.sheet_env.examples.example_from_task` |
| `example_verification.py` | Complete workflow with verification | `python -m rl_env.envs.sheet_env.examples.example_verification` |
| `example_benchmark.py` | Performance benchmarking | `python -m rl_env.envs.sheet_env.examples.example_benchmark` |

---

## Architecture at a Glance

```
┌─────────────────────────────────────────────────────────────┐
│                    RL_ENV PACKAGE                           │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────────────┐  ┌──────────────────┐               │
│  │ agent_tool_patch │  │ Three Environments│              │
│  │  (LangGraph)     │  │                   │              │
│  └─────────┬────────┘  ├──────────────────┤              │
│            │           │ 1. spreadsheet   │              │
│            │           │    _env (legacy) │              │
│            │           │                  │              │
│            └──────────►│ 2. sheet_env     │◄─────┐       │
│                        │    (production)  │      │       │
│                        │                  │      │       │
│                        │ 3. orchestrator  │      │       │
│                        │    _env (research)│     │       │
│                        └──────────────────┘      │       │
│                                                  │       │
└──────────────────────────────────────────────────┼───────┘
                                                   │
          ┌────────────────────────────────────────┘
          │
          ▼
┌─────────────────────────────────────────┐
│   External Modal Services               │
│   • Session Manager                     │
│   • Agent Proxy                         │
│   • Benchmark Service                   │
│   • Verification Service                │
└─────────────────────────────────────────┘
```

See [Architecture Guide](ARCHITECTURE.md) for detailed diagrams.

---

## Key Design Decisions

### Why Three Environments?

1. **sheet_env** (Production): Battle-tested, comprehensive, production-ready
2. **orchestrator_env** (Research): Cutting-edge, flexible, for experimentation
3. **spreadsheet_env** (Legacy): Historical, maintained for compatibility

### Why Modal?

- ✅ Serverless scaling (0 to 50 sandboxes in seconds)
- ✅ Persistent volumes for state management
- ✅ Encrypted tunnels for secure communication
- ✅ Built-in monitoring and logging
- ✅ Cost-effective (pay per use)

### Why LangGraph Integration?

- ✅ Industry-standard agent framework
- ✅ Clean tool injection pattern
- ✅ Graph-based workflow orchestration
- ✅ Built-in state management

---

## Production Readiness

### Current Status: ⚠️ **NOT PRODUCTION-READY**

**Critical Issues**: 9 (including hardcoded credentials)
**Estimated Time to Production**: 3-4 weeks

See [Production Gaps](PRODUCTION_GAPS.md) for:
- Complete issue list with severity ratings
- Immediate action items
- 4-week remediation roadmap
- Success criteria

**Immediate Action Required**:
1. 🔐 Rotate exposed Modal credentials
2. 📝 Replace print() statements with structured logging
3. 🔄 Add HTTP retry logic
4. ✅ Implement comprehensive testing

---

## Support & Contribution

### Getting Help

- **Documentation Issues**: Open issue with "docs:" prefix
- **Bug Reports**: Open issue with "bug:" prefix
- **Feature Requests**: Open issue with "feature:" prefix
- **Security Issues**: Email security@company.com (do NOT open public issue)

### Contributing

Before contributing:
1. Read the [Architecture Guide](ARCHITECTURE.md)
2. Review [Production Gaps](PRODUCTION_GAPS.md) for priority areas
3. Check existing issues and PRs
4. Ensure tests pass and coverage increases

### Team

- **Maintained by**: Engineering Infrastructure Team
- **Code Owners**: See CODEOWNERS file
- **On-Call**: See PagerDuty rotation

---

## Roadmap

### Q1 2025
- [ ] Fix critical security issues
- [ ] Achieve 60%+ test coverage
- [ ] Implement observability (metrics, tracing)
- [ ] Production deployment

### Q2 2025
- [ ] Performance optimization (connection pooling, caching)
- [ ] Enhanced error recovery
- [ ] Multi-region support
- [ ] Advanced checkpoint management

### Q3 2025
- [ ] Agent training infrastructure
- [ ] Automated benchmark suite
- [ ] Cost optimization
- [ ] SLA guarantees

---

## FAQ

### Q: Which environment should I use?

**A**: Use **sheet_env** for all production and development work. Use **orchestrator_env** only for research experiments requiring persistent Python execution.

### Q: How do I test locally?

**A**: Set environment variables to point to dev/staging services. See [Deployment Guide](DEPLOYMENT.md#environment-configuration).

### Q: What's the difference between checkpoint and verification?

**A**: **Checkpoint** = save spreadsheet state for later restore/download. **Verification** = compare output against golden file for scoring.

### Q: Can I use this with non-Excel spreadsheets?

**A**: Currently supports Excel (via Modal VMs). Google Sheets support planned for Q2 2025.

### Q: How do I handle rate limits?

**A**: Implement retry logic with exponential backoff. See [API Reference](API_REFERENCE.md#error-handling).

### Q: What's the cost per execution?

**A**: Varies by execution time. Typical task: $0.01-0.05. Contact ops for detailed cost analysis.

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2025-10-20 | Initial comprehensive documentation release |

---

## Additional Resources

- **Internal Wiki**: [Notion link]
- **Team Slack**: #rl-env-support
- **Modal Dashboard**: https://modal.com/apps
- **Monitoring**: [Grafana dashboard link]
- **Incident Response**: [PagerDuty runbook]

---

**Last Updated**: 2025-10-22
**Maintained by**: Engineering Infrastructure Team
**Questions?** Contact #rl-env-support on Slack

---

<div align="center">
<strong>Built with ❤️ by the Engineering Infrastructure Team</strong>
</div>
