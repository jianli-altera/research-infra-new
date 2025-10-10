"""RepoData queries (Layer 2) - Domain-specific query interface."""

from typing import List, Optional
from datetime import datetime

from fundamental_ocean.db.database import Database
from fundamental_ocean.models import RepoData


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
        models = []
        for row in results:
            # Convert datetime to string if needed
            if "repo_commit_timestamp" in row and hasattr(
                row["repo_commit_timestamp"], "isoformat"
            ):
                row["repo_commit_timestamp"] = row["repo_commit_timestamp"].isoformat()
            models.append(RepoData(**row))
        return models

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

        row = results[0]
        # Convert datetime to string if needed
        if "repo_commit_timestamp" in row and hasattr(
            row["repo_commit_timestamp"], "isoformat"
        ):
            row["repo_commit_timestamp"] = row["repo_commit_timestamp"].isoformat()
        return RepoData(**row)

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

        row = results[0]
        # Convert datetime to string if needed
        if "repo_commit_timestamp" in row and hasattr(
            row["repo_commit_timestamp"], "isoformat"
        ):
            row["repo_commit_timestamp"] = row["repo_commit_timestamp"].isoformat()
        return RepoData(**row)
