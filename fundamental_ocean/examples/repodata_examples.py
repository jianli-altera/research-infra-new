#!/usr/bin/env python3
"""
Examples of using the RepoData functionality in the Ocean SDK.

This module demonstrates how to:
- Query repository data
- Create new repository entries
- Update repository metadata
- Track commits and versions
"""

from datetime import datetime, timedelta
from fundamental_ocean import Ocean
from fundamental_ocean.db.repodata_tools import (
    get_tools_from_repodata,
)


def basic_usage_examples():
    """Basic examples of RepoData functionality."""

    # Initialize Ocean
    ocean = Ocean()

    # Example 1: Get the latest commit for a repository
    print("Example 1: Get latest commit")
    latest = ocean.repodata.get_latest("fundamental-ocean")
    if latest:
        print(f"Latest commit: {latest.repo_commit}")
        print(f"Committed at: {latest.repo_commit_timestamp}")
        print(f"Metadata: {latest.metadata}")

    # Example 2: Query commits by time range
    print("\nExample 2: Query commits from last 7 days")
    commits = ocean.repodata.query(
        repo_name="fundamental-ocean",
        start_timestamp=datetime.now() - timedelta(days=7),
        limit=10,
    )
    for commit in commits:
        print(f"- {commit.repo_commit[:8]} at {commit.repo_commit_timestamp}")

    # Example 3: Create a new repository entry
    print("\nExample 3: Create new repo entry")
    new_entry = ocean.repodata.create(
        repo_name="my-project",
        repo_url="https://github.com/myorg/my-project",
        repo_commit="abc123def456789",
        repo_commit_timestamp=datetime.now(),
        metadata={
            "branch": "main",
            "author": "developer@example.com",
            "message": "Add new feature",
            "tags": ["v1.0.0", "release"],
        },
    )
    print(f"Created entry with ID: {new_entry.id}")

    # Example 4: Update metadata for an existing entry
    print("\nExample 4: Update metadata")
    updated = ocean.repodata.update_metadata(
        id=new_entry.id,
        metadata={"ci_status": "passed", "deployed": True},
        merge=True,  # Merge with existing metadata
    )
    if updated:
        print(f"Updated metadata: {updated.metadata}")


def advanced_query_examples():
    """Advanced querying examples."""

    ocean = Ocean()

    # Example 5: Query with custom SQL filter
    print("Example 5: Custom SQL filter for specific branch")
    commits = ocean.repodata.query(
        repo_name="fundamental-ocean", filter="metadata->>'branch' = 'main'", limit=5
    )
    print(f"Found {len(commits)} commits on main branch")

    # Example 6: Get commits between two specific commits
    print("\nExample 6: Get commits between two hashes")
    commits_range = ocean.repodata.get_by_commit_range(
        repo_name="fundamental-ocean", start_commit="abc123", end_commit="def456"
    )
    print(f"Found {len(commits_range)} commits in range")

    # Example 7: Get all commits since a specific commit
    print("\nExample 7: Get commits since a specific commit")
    new_commits = ocean.repodata.get_commits_since(
        repo_name="fundamental-ocean", since_commit="abc123", include_start=False
    )
    print(f"Found {len(new_commits)} new commits")


def cli_examples():
    """Examples of CLI usage for repodata."""

    cli_examples = """
    # CLI Examples for RepoData
    
    # 1. Query repository data via raw SQL
    ocean db raw "SELECT * FROM repodata WHERE repo_name = 'fundamental-ocean' ORDER BY repo_commit_timestamp DESC LIMIT 10"
    
    # 2. Find commits with specific metadata
    ocean db raw "SELECT * FROM repodata WHERE metadata->>'branch' = 'main' AND repo_name = 'fundamental-ocean'"
    
    # 3. Get commit count by repository
    ocean db raw "SELECT repo_name, COUNT(*) as commit_count FROM repodata GROUP BY repo_name"
    
    # 4. Find commits with specific tags
    ocean db raw "SELECT * FROM repodata WHERE metadata->'tags' ? 'v1.0.0'"
    
    # 5. Export repository data to JSON
    ocean db raw "SELECT * FROM repodata WHERE repo_name = 'my-project'" --format json > repo_history.json
    
    # 6. Find commits by author
    ocean db raw "SELECT * FROM repodata WHERE metadata->>'author' LIKE '%@altera.ai'"
    
    # 7. Get commits from last 24 hours
    ocean db raw "SELECT * FROM repodata WHERE repo_commit_timestamp > NOW() - INTERVAL '24 hours' ORDER BY repo_commit_timestamp DESC"
    """
    print(cli_examples)


def integration_examples():
    """Examples of integrating repodata with other Ocean features."""

    ocean = Ocean()

    print("Integration Example: Link executions to repository commits")

    # Get latest commit
    latest_commit = ocean.repodata.get_latest("fundamental-ocean")

    if latest_commit:
        # Find executions that might be related to this commit
        # (assuming metadata contains commit info)
        executions = ocean.executions.query(
            filter=f"metadata->>'repo_commit' = '{latest_commit.repo_commit}'", limit=10
        )

        print(
            f"Found {len(executions)} executions for commit {latest_commit.repo_commit[:8]}"
        )

        # You could also store commit info when creating executions
        # This would be done in your execution creation code:
        # execution_metadata = {
        #     "repo_commit": latest_commit.repo_commit,
        #     "repo_name": latest_commit.repo_name,
        #     "commit_timestamp": latest_commit.repo_commit_timestamp.isoformat()
        # }


def migration_example():
    """Example of migrating existing repository data."""

    ocean = Ocean()

    # Example: Import commits from git log
    import subprocess
    import json

    def import_git_commits(repo_path: str, repo_name: str, repo_url: str):
        """Import git commits into repodata table."""

        # Get git log as JSON
        git_log_cmd = [
            "git",
            "-C",
            repo_path,
            "log",
            '--pretty=format:{"hash":"%H","author":"%ae","date":"%aI","message":"%s","branch":"%d"}',
            "--max-count=100",
        ]

        result = subprocess.run(git_log_cmd, capture_output=True, text=True)

        for line in result.stdout.strip().split("\n"):
            if not line:
                continue

            try:
                commit_data = json.loads(line)

                # Parse branch info from reflog
                branch = "main"  # default
                if "HEAD ->" in commit_data.get("branch", ""):
                    branch = (
                        commit_data["branch"].split("HEAD ->")[1].strip().split(",")[0]
                    )

                # Create repodata entry
                ocean.repodata.create(
                    repo_name=repo_name,
                    repo_url=repo_url,
                    repo_commit=commit_data["hash"],
                    repo_commit_timestamp=datetime.fromisoformat(
                        commit_data["date"].replace("Z", "+00:00")
                    ),
                    metadata={
                        "author": commit_data["author"],
                        "message": commit_data["message"],
                        "branch": branch,
                    },
                )

            except Exception as e:
                print(f"Error importing commit: {e}")
                continue

        print(f"Imported commits for {repo_name}")


def tools_retrieval_examples():
    """Examples of retrieving tools from repodata metadata."""

    ocean = Ocean()

    print("Tools Retrieval Examples")
    print("-" * 30)

    # Example 1: Get tools from latest commit
    print("\nExample 1: Get tools from latest commit")
    tools = get_tools_from_repodata(ocean.repodata, "fundamental-ocean")
    if tools:
        print(f"Found tools: {list(tools.keys())}")
    else:
        print("No tools found in latest commit")

    # Example 2: Get tools from specific commit
    print("\nExample 2: Get tools from specific commit")
    tools = get_tools_from_repodata(
        ocean.repodata,
        "fundamental-ocean",
        "abc123def456",  # specific commit hash
    )
    if tools:
        print(f"Found tools in commit: {list(tools.keys())}")

    # Example 3: Create commits with tool references
    print("\nExample 3: Create commits with tool references")

    # First, create a commit with tools
    commit_with_tools = ocean.repodata.create(
        repo_name="my-project",
        repo_url="https://github.com/myorg/my-project",
        repo_commit="commit_with_tools_123",
        repo_commit_timestamp=datetime.now(),
        metadata={
            "branch": "main",
            "tools": {
                "calculator": {"version": "1.0.0", "enabled": True},
                "analyzer": {"version": "2.1.0", "enabled": True},
                "formatter": {"version": "1.5.0", "enabled": False},
            },
        },
    )
    print(f"Created commit with tools: {commit_with_tools.repo_commit[:8]}")

    # Then, create a new commit that references the previous one
    new_commit = ocean.repodata.create(
        repo_name="my-project",
        repo_url="https://github.com/myorg/my-project",
        repo_commit="new_commit_456",
        repo_commit_timestamp=datetime.now() + timedelta(minutes=5),
        metadata={
            "branch": "main",
            "last_commit_id_with_tools": commit_with_tools.repo_commit,
            "changes": ["Updated README", "Fixed bug #123"],
        },
    )
    print(f"Created new commit referencing tools: {new_commit.repo_commit[:8]}")

    # Now retrieve tools from the new commit (will follow reference)
    retrieved_tools = get_tools_from_repodata(
        "lyfegame/longcut", new_commit.repo_commit
    )
    if retrieved_tools:
        print(f"Retrieved tools via reference: {list(retrieved_tools.keys())}")


if __name__ == "__main__":
    print("=== Ocean SDK RepoData Examples ===\n")

    # Run examples
    basic_usage_examples()
    print("\n" + "=" * 50 + "\n")

    advanced_query_examples()
    print("\n" + "=" * 50 + "\n")

    cli_examples()
    print("\n" + "=" * 50 + "\n")

    integration_examples()
    print("\n" + "=" * 50 + "\n")

    tools_retrieval_examples()
