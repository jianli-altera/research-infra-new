from typing import Optional, Dict, Any
from fundamental_ocean import Ocean


def get_tools_from_repodata(
    repo_name: str,
    repo_commit: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Retrieve tools from repodata metadata.

    This function implements a fallback mechanism:
    1. If metadata contains 'tools', return those tools directly
    2. If metadata contains 'last_commit_id_with_tools', fetch that commit's tools
    3. Otherwise, return None

    Args:
        repo_name: Name of the repository
        repo_commit: Specific commit hash to look up. If None, uses latest commit.

    Returns:
        Dictionary of tools if found, None otherwise

    Example:
        tools = get_tools_from_repodata(
            "fundamental-ocean",
            "abc123def456"
        )
    """
    # Get the specific commit or latest
    with Ocean() as ocean:
        if repo_commit:
            entries = ocean.repodata.query(
                repo_name=repo_name, repo_commit=repo_commit, limit=1
            )
            repodata = entries[0] if entries else None
        else:
            repodata = ocean.repodata.get_latest(repo_name)

        if not repodata or not repodata.metadata:
            return None

        # Check if metadata has 'tools' directly
        if "tools" in repodata.metadata:
            return repodata.metadata["tools"]

        # Check if metadata has 'last_commit_id_with_tools'
        if "last_commit_id_with_tools" in repodata.metadata:
            last_commit_id = repodata.metadata["last_commit_id_with_tools"]

            # Fetch the referenced commit
            referenced_entries = ocean.repodata.query(
                repo_name=repo_name, repo_commit=last_commit_id, limit=1
            )

            if referenced_entries and referenced_entries[0].metadata:
                return referenced_entries[0].metadata.get("tools")

    return None
