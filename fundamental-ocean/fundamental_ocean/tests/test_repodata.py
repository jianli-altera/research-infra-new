"""
Tests for repodata tools retrieval functionality.

uv pytest fundamental_ocean/tests/test_repodata.py -v -s
"""

import json
from datetime import datetime
import pytest
from fundamental_ocean import Ocean
from fundamental_ocean.db.utils import get_tools_from_repodata


@pytest.fixture
def ocean():
    """Provide Ocean instance for tests."""
    o = Ocean()
    yield o
    o.close()


@pytest.fixture
def cleanup_repodata(ocean):
    """Cleanup fixture to remove test data after each test."""
    repo_names = []

    def _cleanup(repo_name):
        if repo_name:
            repo_names.append(repo_name)
        return repo_name

    yield _cleanup

    # Cleanup after test
    for repo_name in repo_names:
        try:
            ocean.db.execute("DELETE FROM repodata WHERE repo_name = %s", (repo_name,))
            ocean.db.conn.commit()
        except Exception:
            ocean.db.conn.rollback()


class TestRepoData:
    """Test suite for repodata tools functionality."""

    def test_get_tools_direct(self, ocean, cleanup_repodata):
        """Test retrieving tools directly from metadata."""
        repo_name = "test-repo-direct"
        cleanup_repodata(repo_name)

        # Insert test data
        ocean.db.execute(
            """
            INSERT INTO repodata (repo_name, repo_url, repo_commit, repo_commit_timestamp, metadata)
            VALUES (%s, %s, %s, %s, %s::jsonb)
            """,
            (
                "test-repo-direct",
                "https://github.com/test/repo",
                "abc123",
                datetime.now(),
                json.dumps(
                    {
                        "tools": {
                            "tool1": {"version": "1.0.0"},
                            "tool2": {"version": "2.0.0"},
                        }
                    }
                ),
            ),
        )
        ocean.db.conn.commit()

        # Test retrieval
        tools = get_tools_from_repodata("test-repo-direct")

        assert tools is not None
        assert "tool1" in tools
        assert "tool2" in tools
        assert tools["tool1"]["version"] == "1.0.0"

    def test_get_tools_via_reference(self, ocean, cleanup_repodata):
        """Test retrieving tools via last_commit_id_with_tools reference."""
        repo_name = "test-repo-ref"
        cleanup_repodata(repo_name)

        # Insert commit with tools
        ocean.db.execute(
            """
            INSERT INTO repodata (repo_name, repo_url, repo_commit, repo_commit_timestamp, metadata)
            VALUES (%s, %s, %s, %s, %s::jsonb)
            """,
            (
                "test-repo-ref",
                "https://github.com/test/repo",
                "abc123",
                datetime.now(),
                json.dumps(
                    {
                        "tools": {
                            "tool1": {"version": "1.0.0"},
                            "tool2": {"version": "2.0.0"},
                        }
                    }
                ),
            ),
        )

        # Insert newer commit with reference
        ocean.db.execute(
            """
            INSERT INTO repodata (repo_name, repo_url, repo_commit, repo_commit_timestamp, metadata)
            VALUES (%s, %s, %s, %s, %s::jsonb)
            """,
            (
                "test-repo-ref",
                "https://github.com/test/repo",
                "def456",
                datetime.now(),
                json.dumps(
                    {"last_commit_id_with_tools": "abc123", "changes": ["Some changes"]}
                ),
            ),
        )
        ocean.db.conn.commit()

        # Test retrieval
        tools = get_tools_from_repodata("test-repo-ref")

        assert tools is not None
        assert "tool1" in tools
        assert "tool2" in tools

    def test_get_tools_no_tools_found(self, ocean, cleanup_repodata):
        """Test behavior when no tools are found."""
        repo_name = "test-repo-notools"
        cleanup_repodata(repo_name)

        # Insert test data without tools
        ocean.db.execute(
            """
            INSERT INTO repodata (repo_name, repo_url, repo_commit, repo_commit_timestamp, metadata)
            VALUES (%s, %s, %s, %s, %s::jsonb)
            """,
            (
                "test-repo-notools",
                "https://github.com/test/repo",
                "ghi789",
                datetime.now(),
                json.dumps({"branch": "main", "author": "test@example.com"}),
            ),
        )
        ocean.db.conn.commit()

        # Test retrieval
        tools = get_tools_from_repodata("test-repo-notools")

        assert tools is None

    def test_get_tools_with_specific_commit(self, ocean, cleanup_repodata):
        """Test retrieving tools from a specific commit."""
        repo_name = "test-repo-specific"
        cleanup_repodata(repo_name)

        # Insert older commit with tools
        ocean.db.execute(
            """
            INSERT INTO repodata (repo_name, repo_url, repo_commit, repo_commit_timestamp, metadata)
            VALUES (%s, %s, %s, %s, %s::jsonb)
            """,
            (
                "test-repo-specific",
                "https://github.com/test/repo",
                "specific123",
                datetime.now(),
                json.dumps({"tools": {"tool1": {"enabled": True}}}),
            ),
        )

        # Insert newer commit without tools
        ocean.db.execute(
            """
            INSERT INTO repodata (repo_name, repo_url, repo_commit, repo_commit_timestamp, metadata)
            VALUES (%s, %s, %s, %s, %s::jsonb)
            """,
            (
                "test-repo-specific",
                "https://github.com/test/repo",
                "latest456",
                datetime.now(),
                json.dumps({"changes": ["updates"]}),
            ),
        )
        ocean.db.conn.commit()

        # Test retrieval with specific commit
        tools = get_tools_from_repodata("test-repo-specific", "specific123")

        assert tools is not None
        assert "tool1" in tools
        assert tools["tool1"]["enabled"] is True
