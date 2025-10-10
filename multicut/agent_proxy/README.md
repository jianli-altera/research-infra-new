# Agent Proxy

Independent server for agent routes (stub implementation).

## Overview

Agent Proxy is a standalone FastAPI server deployed on Modal that provides stub endpoints for AI agent communication. This is a thin wrapper around session concepts.

## Architecture

- **agent_routes.py**: Stub endpoints for agent communication (to be implemented)
- **main.py**: Standalone FastAPI app setup
- **modal_deployment.py**: Deployment the FastAPI app on Modal
- **modal_data.py**: Modal image building and configuration
- **pyproject.toml**: Project dependencies

## API Endpoints (Stubs)

All endpoints currently return `pass` and need implementation:

- `GET /agent/{session_id}/events` - SSE endpoint for agent from a session
- `POST /agent/{tool_call_id}/exec` - Agent posts command result
- `POST /agent/sessions/{session_id}/message` - Send message to agent from a session

## Deployment

Deploy to Modal:

```bash
modal deploy agent_proxy/modal_deployment.py
```

## Historical Notes

These endpoints are designed to be similar to original `longcut_proxy` patterns, which is a proxy for the langgraph agent server that serves the longcut.
