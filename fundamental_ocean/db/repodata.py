"""RepoData queries (Layer 2) - Domain-specific query interface."""

from typing import List, Optional, Dict, Any
from datetime import datetime

from fundamental_ocean.db.database import Database
from fundamental_ocean.models import RepoData
from fundamental_ocean import Ocean


class RepoDataQueries:
    """Query interface for repository data.

    This is Layer 2 of the Ocean SDK - provides domain-specific queries
    with common filters as parameters.
    """

    def __init__(self, db: Database):
        """Initialize with database connection.

        Args:
            db: Database instance
        """
        self.db = db

    def query(
        self,
        *,
        repo_name: Optional[str] = None,
        repo_commit: Optional[str] = None,
        branch: Optional[str] = None,
        author_name: Optional[str] = None,
        start_timestamp: Optional[datetime] = None,
        end_timestamp: Optional[datetime] = None,
        filter: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[RepoData]:
        """Query repository data.

        Args:
            repo_name: Filter by repository name
            repo_commit: Filter by specific commit hash
            branch: Filter by branch where commit exists
            author_name: Filter by commit author name
            start_timestamp: Filter commits after this timestamp
            end_timestamp: Filter commits before this timestamp
            filter: Raw SQL WHERE clause (escape hatch)
            limit: Maximum number of results

        Returns:
            List of RepoData models

        Example:
            repodata = ocean.repodata.query(
                repo_name="fundamental-ocean",
                branch="main",
                limit=10
            )
        """
        # Build WHERE clauses
        where_clauses = []
        params = []

        if repo_name:
            where_clauses.append("repo_name = %s")
            params.append(repo_name)

        if repo_commit:
            where_clauses.append("repo_commit = %s")
            params.append(repo_commit)

        if branch:
            where_clauses.append("branch = %s")
            params.append(branch)

        if author_name:
            where_clauses.append("commit_author_name = %s")
            params.append(author_name)

        if start_timestamp:
            where_clauses.append("repo_commit_timestamp >= %s")
            params.append(start_timestamp)

        if end_timestamp:
            where_clauses.append("repo_commit_timestamp <= %s")
            params.append(end_timestamp)

        if filter:
            where_clauses.append(f"({filter})")

        # Build query
        query = "SELECT * FROM repodata"
        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)

        query += " ORDER BY repo_commit_timestamp DESC"

        if limit:
            query += f" LIMIT {limit}"

        # Execute query
        results = self.db.execute(query, tuple(params) if params else None)

        # Convert to models
        return [RepoData(**row) for row in results]

    def get_by_id(self, id: str) -> Optional[RepoData]:
        """Get a specific repodata entry by ID.

        Args:
            id: UUID of the repodata entry

        Returns:
            RepoData model or None if not found
        """
        results = self.db.execute("SELECT * FROM repodata WHERE id = %s", (id,))

        if not results:
            return None

        return RepoData(**results[0])

    def get_latest(self, repo_name: str) -> Optional[RepoData]:
        """Get the latest commit for a repository.

        Args:
            repo_name: Name of the repository

        Returns:
            RepoData model or None if not found
        """
        results = self.db.execute(
            """
            SELECT * FROM repodata 
            WHERE repo_name = %s 
            ORDER BY repo_commit_timestamp DESC 
            LIMIT 1
            """,
            (repo_name,),
        )

        if not results:
            return None

        return RepoData(**results[0])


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
        repodata_queries: RepoDataQueries instance
        repo_name: Name of the repository
        repo_commit: Specific commit hash to look up. If None, uses latest commit.

    Returns:
        Dictionary of tools if found, None otherwise

    Example:
        ocean = Ocean()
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
