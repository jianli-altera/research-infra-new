#!/usr/bin/env python3
"""CLI for managing Modal sandboxes via Session API

NOTE: This uses the deployed session API to manage sandboxes.
"""

import os
import uuid

import httpx
import typer
from dotenv import load_dotenv
from typing_extensions import Annotated

app = typer.Typer(
    help="CLI for managing Modal sandboxes via Session API",
    no_args_is_help=True,
)

load_dotenv()

# Session API URL
SESSION_API_URL = os.getenv(
    "SESSION_API_URL",
    "https://fairies-training2--spreadsheet-session-api-session-api.modal.run",
)


@app.command()
def create(
    session_id: Annotated[
        str,
        typer.Option(
            "--session-id", help="Session ID (auto-generated if not provided)"
        ),
    ] = None,
    port: Annotated[
        int, typer.Option("--port", help="Service port for the sandbox")
    ] = 8000,
    timeout: Annotated[
        int, typer.Option("--timeout", help="Timeout for the sandbox in seconds")
    ] = 600,
    cpu: Annotated[int, typer.Option("--cpu", help="CPU for the sandbox")] = 1,
    memory: Annotated[
        int, typer.Option("--memory", help="Memory for the sandbox in MB")
    ] = 1024,
    api_url: Annotated[
        str, typer.Option("--api-url", help="Spreadsheet API URL")
    ] = "https://pr-403.shortcut.ai",
    agent_url: Annotated[
        str, typer.Option("--agent-url", help="Agent server/proxy API URL")
    ] = "https://longcut-xkfx.onrender.com/",
):
    """
    Create a new session via Session API.

    Returns tunnel URL, sandbox ID, sandbox name, and session details.
    """
    # Generate session ID if not provided
    if not session_id:
        session_id = f"session-{uuid.uuid4().hex[:8]}"

    typer.echo(f"[INFO] Creating session via API: {SESSION_API_URL}")
    typer.echo(f"[INFO] Session ID: {session_id}")

    try:
        with httpx.Client(timeout=120.0) as client:
            # Create session
            response = client.post(
                f"{SESSION_API_URL}/sessions",
                json={
                    "session_id": session_id,
                    "port": port,
                    "timeout": timeout,
                    "cpu": cpu,
                    "memory": memory,
                    "api_url": api_url,
                    "agent_url": agent_url,
                },
            )
            response.raise_for_status()
            result = response.json()

        typer.echo("\n" + "=" * 60)
        typer.echo("✓ Session created successfully!")
        typer.echo("=" * 60)
        typer.echo(f"Session ID:    {result['session_id']}")
        typer.echo(f"Sandbox ID:    {result['sandbox_id']}")
        typer.echo(f"Sandbox Name:  {result['sandbox_name']}")
        typer.echo(f"Tunnel URL:    {result['tunnel_url']}")
        typer.echo(f"Status:        {result['status']}")
        typer.echo(f"Port:          {result['port']}")
        if result.get("is_healthy") is not None:
            health = "✓ Healthy" if result["is_healthy"] else "✗ Not Healthy"
            typer.echo(f"Health:        {health}")
        typer.echo("=" * 60)

        return result

    except httpx.HTTPStatusError as e:
        typer.echo(f"[ERROR] HTTP error: {e}", err=True)
        typer.echo(f"Response: {e.response.text}", err=True)
        raise typer.Exit(code=1)
    except Exception as e:
        typer.echo(f"[ERROR] Failed to create session: {e}", err=True)
        raise typer.Exit(code=1)


@app.command()
def check(
    session_id: Annotated[str, typer.Argument(help="Session ID to check")],
):
    """
    Check the status of an existing session.

    Returns session status, tunnel URL, health status, and other info.
    """
    typer.echo(f"[INFO] Checking session: {session_id}")
    typer.echo(f"[INFO] API: {SESSION_API_URL}")

    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.get(f"{SESSION_API_URL}/sessions/{session_id}")
            response.raise_for_status()
            result = response.json()

        typer.echo("\n" + "=" * 60)
        typer.echo("Session Status")
        typer.echo("=" * 60)
        typer.echo(f"Session ID:    {result['session_id']}")
        typer.echo(f"Sandbox ID:    {result['sandbox_id']}")
        typer.echo(f"Sandbox Name:  {result.get('sandbox_name', 'N/A')}")
        typer.echo(f"Status:        {result['status']}")
        typer.echo(f"Tunnel URL:    {result.get('tunnel_url', 'N/A')}")
        typer.echo(f"Port:          {result.get('port', 'N/A')}")

        if result.get("is_running") is not None:
            running = "✓ Running" if result["is_running"] else "✗ Stopped"
            typer.echo(f"Running:       {running}")

        if result.get("is_healthy") is not None:
            health = "✓ Healthy" if result["is_healthy"] else "✗ Not Healthy"
            typer.echo(f"Health:        {health}")

        typer.echo(f"Created At:    {result.get('created_at', 'N/A')}")
        typer.echo("=" * 60)

        return result

    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            typer.echo(f"[ERROR] Session not found: {session_id}", err=True)
        else:
            typer.echo(f"[ERROR] HTTP error: {e}", err=True)
            typer.echo(f"Response: {e.response.text}", err=True)
        raise typer.Exit(code=1)
    except Exception as e:
        typer.echo(f"[ERROR] Failed to check session: {e}", err=True)
        raise typer.Exit(code=1)


@app.command()
def list():
    """
    List all sessions.
    """
    typer.echo(f"[INFO] Listing all sessions from: {SESSION_API_URL}")

    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.get(f"{SESSION_API_URL}/sessions")
            response.raise_for_status()
            result = response.json()

        typer.echo("\n" + "=" * 60)
        typer.echo(f"Total Sessions: {result['total']}")
        typer.echo("=" * 60)

        if result["total"] == 0:
            typer.echo("No sessions found.")
        else:
            for session in result["sessions"]:
                status_icon = {"active": "✓", "creating": "⏳", "stopped": "✗"}.get(
                    session["status"], "?"
                )

                health = ""
                if session.get("is_healthy") is not None:
                    health = " 💚" if session["is_healthy"] else " 💔"

                typer.echo(f"\n{status_icon} {session['session_id']}")
                typer.echo(f"  Status: {session['status']}{health}")
                typer.echo(f"  Sandbox ID: {session.get('sandbox_id', 'N/A')}")
                typer.echo(f"  Tunnel: {session.get('tunnel_url', 'N/A')}")

        typer.echo("=" * 60)
        return result

    except httpx.HTTPStatusError as e:
        typer.echo(f"[ERROR] HTTP error: {e}", err=True)
        typer.echo(f"Response: {e.response.text}", err=True)
        raise typer.Exit(code=1)
    except Exception as e:
        typer.echo(f"[ERROR] Failed to list sessions: {e}", err=True)
        raise typer.Exit(code=1)


@app.command()
def delete(
    session_id: Annotated[str, typer.Argument(help="Session ID to delete")],
):
    """
    Delete a session and terminate its sandbox.
    """
    typer.echo(f"[INFO] Deleting session: {session_id}")
    typer.echo(f"[INFO] API: {SESSION_API_URL}")

    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.delete(f"{SESSION_API_URL}/sessions/{session_id}")
            response.raise_for_status()
            result = response.json()

        typer.echo("\n" + "=" * 60)
        typer.echo("✓ Session deleted successfully!")
        typer.echo("=" * 60)
        typer.echo(f"Message: {result['message']}")
        typer.echo("=" * 60)

        return result

    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            typer.echo(f"[ERROR] Session not found: {session_id}", err=True)
        else:
            typer.echo(f"[ERROR] HTTP error: {e}", err=True)
            typer.echo(f"Response: {e.response.text}", err=True)
        raise typer.Exit(code=1)
    except Exception as e:
        typer.echo(f"[ERROR] Failed to delete session: {e}", err=True)
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
