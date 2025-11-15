"""Core operations for running agent queries."""

from typing import Any

from shortcut_sdk.client import WorkbookClient
from shortcut_sdk.config import WorkbookClientConfig


def run_agent_query(
    client: WorkbookClient,
    query: str,
    agent_url: str | None = None,
    timeout: int = 600,
    verbose: bool = False,
    output_file: str | None = None,
    include_share_data: bool = False,
) -> dict[str, Any]:
    """
    Run an agent query and wait for completion.

    This is the most basic operation - just runs a query on an existing session.
    Assumes any required files are already uploaded.

    Args:
        client: WorkbookClient with an active session
        query: Query text to execute
        agent_url: Optional custom agent URL
        timeout: Maximum time to wait for completion in seconds (default 600s = 10 minutes)
        verbose: Whether to print status updates
        output_file: Optional path to save result. If provided, downloads the result.
        include_share_data: Whether to fetch share link and conversation data

    Returns:
        Query result dict with queryId, status, durationMs, and optionally:
        - share_link: Public URL for sharing (if include_share_data=True)
        - share_id: Unique share identifier (if include_share_data=True)
        - conversation: Full message history (if include_share_data=True)
        - console_errors: Errors during execution (if include_share_data=True)

    Raises:
        WorkbookClientError: If query fails
        QueryTimeoutError: If query times out

    Example:
        >>> with WorkbookClient(base_url) as client:
        ...     client.upload_file("data.xlsx")
        ...     # Without download
        ...     result = run_agent_query(client, "Calculate sum")
        ...     # With download and share data
        ...     result = run_agent_query(
        ...         client, "Calculate sum",
        ...         output_file="result.xlsx",
        ...         include_share_data=True
        ...     )
        ...     print(f"Share link: {result['share_link']}")
    """
    # Start query with server-side timeout (in seconds)
    query_res = client.run_query(query, agent_url=agent_url, timeout_sec=timeout)
    query_id = query_res["queryId"]

    if verbose:
        print(f"Query started: {query_id}")

    # Wait for completion with client-side timeout (add 30s buffer for network overhead)
    result = client.wait_for_query_completion(
        query_id, max_wait_seconds=timeout + 30, verbose=verbose
    )

    # Build base response
    response: dict[str, Any] = {
        "queryId": query_id,
        "status": result.get("status"),
        "durationMs": result.get("durationMs"),
    }

    # Get share data if requested
    if include_share_data:
        if verbose:
            print("Fetching share link and conversation data...")
        query_data = client.get_query_data(query_id)
        response["share_link"] = query_data.get("share_link")
        response["share_id"] = query_data.get("share_id")
        response["conversation"] = query_data.get("conversation")
        response["console_errors"] = query_data.get("console_errors")

    # Download if output_file is provided
    if output_file:
        if verbose:
            print(f"Downloading result to: {output_file}")
        client.download_file(output_file)

    return response


def run_agent_with_file(
    client_config: WorkbookClientConfig,
    input_file: str,
    query: str,
    output_file: str | None = None,
    timeout: int = 600,
    verbose: bool = False,
) -> dict[str, Any]:
    """
    Complete workflow: Upload file -> Run query -> Optionally download result.

    This creates a new session, uploads a file, runs a query, and optionally
    downloads the result. The difference from run_agent_query() is that this
    handles session creation and file upload for you.

    Args:
        client_config: WorkbookClientConfig for creating clients
        input_file: Path to input file to upload
        query: Query text to execute
        output_file: Optional path to save result. If None, result is not downloaded.
        timeout: Maximum time to wait for completion in seconds
        verbose: Whether to print status updates

    Returns:
        Result dict with sessionId, queryId, and durationMs

    Raises:
        WorkbookClientError: If any step fails
        QueryTimeoutError: If query times out

    Example:
        >>> config = WorkbookClientConfig(base_url="http://localhost:3000/api")
        >>> result = run_agent_with_file(
        ...     client_config=config,
        ...     input_file="input.xlsx",
        ...     query="Format all cells"
        ... )
    """
    with client_config.create_client() as client:
        if verbose:
            print(f"Session created: {client.session_id}")
            print(f"Uploading: {input_file}")

        # Upload file
        client.upload_file(input_file)

        if verbose:
            print("Running query...")

        # Run query (uses composition!)
        query_result = run_agent_query(
            client,
            query,
            timeout=timeout,
            verbose=verbose,
            output_file=output_file,
        )

        return {
            "sessionId": client.session_id,
            "queryId": query_result["queryId"],
            "durationMs": query_result["durationMs"],
        }
