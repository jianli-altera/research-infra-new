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
        int, typer.Option("--port", help="Service port for the VM")
    ] = 8000,
    timeout: Annotated[
        int, typer.Option("--timeout", help="Timeout for the VM in seconds")
    ] = 600,
    cpu: Annotated[int, typer.Option("--cpu", help="CPU for the VM")] = 1,
    memory: Annotated[
        int, typer.Option("--memory", help="Memory for the VM in MB")
    ] = 1024,
):
    """
    Create a Modal VM (infrastructure only).

    This creates the VM and waits for it to be healthy,
    but does NOT start a browser session inside.

    Use 'start' command to initialize a browser session after creation.
    """
    # Generate session ID if not provided
    if not session_id:
        session_id = f"session-{uuid.uuid4().hex[:8]}"

    typer.echo(f"[INFO] Creating VM via API: {SESSION_API_URL}")
    typer.echo(f"[INFO] Session ID: {session_id}")

    try:
        with httpx.Client(timeout=120.0) as client:
            # Create VM
            response = client.post(
                f"{SESSION_API_URL}/vms",
                json={
                    "session_id": session_id,
                    "port": port,
                    "timeout": timeout,
                    "cpu": cpu,
                    "memory": memory,
                },
            )
            response.raise_for_status()
            result = response.json()

        typer.echo("\n" + "=" * 60)
        typer.echo("✓ VM created successfully!")
        typer.echo("=" * 60)
        typer.echo(f"VM ID:         {result['vm_id']}")
        typer.echo(f"VM Name:       {result['vm_name']}")
        typer.echo(f"Tunnel URL:    {result['tunnel_url']}")
        typer.echo(f"Port:          {result['port']}")
        if result.get("is_healthy") is not None:
            health = "✓ Healthy" if result["is_healthy"] else "✗ Not Healthy"
            typer.echo(f"Health:        {health}")
        typer.echo(f"Created At:    {result['created_at']}")
        typer.echo("=" * 60)
        typer.echo(f"\nNext: Use 'start {session_id}' to initialize a browser session")

        return result

    except httpx.HTTPStatusError as e:
        typer.echo(f"[ERROR] HTTP error: {e}", err=True)
        typer.echo(f"Response: {e.response.text}", err=True)
        raise typer.Exit(code=1)
    except Exception as e:
        typer.echo(f"[ERROR] Failed to create VM: {e}", err=True)
        raise typer.Exit(code=1)


@app.command()
def start(
    session_id: Annotated[str, typer.Argument(help="Session ID to start")],
    tunnel_url: Annotated[str, typer.Argument(help="VM tunnel URL")],
    input_file_uri: Annotated[
        str,
        typer.Option("--input-file", help="Initial file URI to load"),
    ] = "",
    api_url: Annotated[
        str, typer.Option("--api-url", help="Spreadsheet API URL")
    ] = "https://pr-403.shortcut.ai",
    agent_url: Annotated[
        str, typer.Option("--agent-url", help="Agent server/proxy API URL")
    ] = "https://longcut-xkfx.onrender.com/",
    record_video: Annotated[
        bool, typer.Option("--record-video", help="Record video of the session")
    ] = False,
):
    """
    Start a browser session in an existing VM.

    Calls the VM's /start_session endpoint to initialize the browser.
    """
    typer.echo(f"[INFO] Starting session: {session_id}")
    typer.echo(f"[INFO] VM URL: {tunnel_url}")

    try:
        with httpx.Client(timeout=120.0) as client:
            # Call VM's /start_session endpoint
            response = client.post(
                f"{tunnel_url}/start_session",
                json={
                    "session_id": session_id,
                    "input_file_uri": input_file_uri,
                    "frontend_url": api_url,
                    "agent_url": agent_url,
                    "record_video": record_video,
                    "video_dir": "session_videos",
                },
            )
            response.raise_for_status()
            result = response.json()

        typer.echo("\n" + "=" * 60)
        typer.echo("✓ Session started successfully!")
        typer.echo("=" * 60)
        typer.echo(f"Status:        {result.get('status', 'N/A')}")
        typer.echo(f"Message:       {result.get('message', 'N/A')}")
        typer.echo("=" * 60)

        return result

    except httpx.HTTPStatusError as e:
        typer.echo(f"[ERROR] HTTP error: {e}", err=True)
        typer.echo(f"Response: {e.response.text}", err=True)
        raise typer.Exit(code=1)
    except Exception as e:
        typer.echo(f"[ERROR] Failed to start session: {e}", err=True)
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
        typer.echo(f"VM ID:         {result.get('vm_id', 'N/A')}")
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
                typer.echo(f"  VM ID: {session.get('vm_id', 'N/A')}")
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
