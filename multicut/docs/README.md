# Multicut Documentation

📍 **[Root](../../README.md)** > **[Multicut](../README.md)** > Docs

> **📖 Related Documentation**:
> - **Project overview**: [AGENT_GUIDE.md](../../AGENT_GUIDE.md) - See "VM Control Plane" section
> - **RL Environment**: [rl_env](../../rl_env/README.MD) - Multicut provides VMs for Excel simulation
> - **Deployment**: [ARCHITECTURE_DIAGRAM.md](../../ARCHITECTURE_DIAGRAM.md) - Overall deployment context

Welcome to the Multicut documentation! Multicut is a distributed system for managing spreadsheet environments (Excel, SpreadJS) across multiple VMs/Containers.

## 📚 Documentation Structure

### 🚀 [User Guide](./user_guide/)

Start here if you're new to Multicut or want to use it:

- **[Quick Start](./user_guide/quick_start.md)** - Get running in 5 minutes
- **[Operations Guide](./user_guide/operations.md)** - Deployment, configuration, monitoring, troubleshooting

### 🏗️ [System Design](./system_design/)

Understand how Multicut works internally:

- **[Architecture Overview](./system_design/architecture.md)** - System design and components
- **[API Server](./system_design/api_server.md)** - Control plane details
- **[Scheduler](./system_design/scheduler.md)** - Session placement and algorithms
- **[Cutlet](./system_design/cutlet.md)** - VM agent implementation
- **[Communication Patterns](./system_design/sequences.md)** - Sequence diagrams and lifecycles

### 👨‍💻 [Development](./development/)

Contributing to Multicut:

- **[Future Enhancements](./development/future.md)** - Roadmap and planned features

## 🎯 Quick Navigation

### I want to...

**...get started quickly**
→ [Quick Start Guide](./user_guide/quick_start.md)

**...deploy to production**
→ [Operations Guide - Deployment](./user_guide/operations.md#deployment)

**...understand the architecture**
→ [Architecture Overview](./system_design/architecture.md)

**...troubleshoot an issue**
→ [Operations Guide - Troubleshooting](./user_guide/operations.md#troubleshooting)

**...contribute a feature**
→ [Future Enhancements](./development/future.md)

**...configure my setup**
→ [Operations Guide - Configuration](./user_guide/operations.md#configuration)

## 🌟 Key Concepts

### System Components

- **API Server**: Control plane that manages VMs and sessions
- **Scheduler**: Assigns sessions to VMs using round-robin
- **Cutlet**: VM agent that manages session lifecycle
- **CutletSession**: Individual session manager (runs in thread)

### Communication

- **Heartbeat**: Lightweight lease for liveness detection (every 10s)
- **Watch API**: SSE streaming for real-time session events
- **Self-Reporting**: VMs auto-register on first heartbeat

### Design Patterns

Inspired by Kubernetes:
- Cutlet ≈ kubelet (VM agent)
- CutletSession ≈ Pod Controller (session manager)
- Scheduler ≈ kube-scheduler (placement)
- Watch API ≈ Kubernetes watch (event streaming)

## 📖 Documentation by Role

### For Operators

1. [Quick Start](./user_guide/quick_start.md) - Installation and first session
2. [Deployment](./user_guide/operations.md#deployment) - Production setup
3. [Configuration](./user_guide/operations.md#configuration) - Environment variables
4. [Monitoring](./user_guide/operations.md#monitoring) - Health checks and logs
5. [Troubleshooting](./user_guide/operations.md#troubleshooting) - Common issues

### For Developers

1. [Architecture](./system_design/architecture.md) - System overview
2. [API Server](./system_design/api_server.md) - API implementation
3. [Scheduler](./system_design/scheduler.md) - Scheduling logic
4. [Cutlet](./system_design/cutlet.md) - Agent implementation
5. [Future Enhancements](./development/future.md) - Contribution areas

### For System Designers

1. [Architecture](./system_design/architecture.md) - High-level design
2. [Communication Patterns](./system_design/sequences.md) - Sequence diagrams
3. [Design Patterns](./system_design/architecture.md#design-patterns) - Kubernetes patterns
4. [Future Roadmap](./development/future.md) - Evolution plans

## 🔗 External Resources

- **API Reference**: http://localhost:8000/docs (when running)
- **GitHub Issues**: [Report bugs or request features](https://github.com/your-org/multicut/issues)
- **Discussions**: [Ask questions and share ideas](https://github.com/your-org/multicut/discussions)

## 📝 Documentation Contributions

Found an issue or want to improve the docs?

1. Documentation source: `multicut/docs/`
2. Create a pull request with your changes
3. Follow existing structure and style

### Documentation Standards

- Use markdown format
- Include code examples
- Add sequence diagrams where helpful
- Link related documents
- Keep it concise and actionable

## 🏷️ Version

This documentation is for Multicut v0.1.0 (MVP).

For older versions, check the git tags: `git tag -l "v*"`

---

**Need help?** Check the [Quick Start](./user_guide/quick_start.md) or [Troubleshooting](./user_guide/operations.md#troubleshooting) guides!
