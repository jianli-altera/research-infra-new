"""Tests for repodata tools retrieval functionality."""

import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock
from fundamental_ocean.db.repodata_tools import (
    get_tools_from_repodata,
    get_tools_with_history,
    set_tools_with_reference
)
from fundamental_ocean.models import RepoData


class TestRepoDataTools:
    """Test suite for repodata tools functionality."""
    
    def test_get_tools_direct(self):
        """Test retrieving tools directly from metadata."""
        # Mock repodata queries
        mock_queries = MagicMock()
        
        # Create mock repodata with tools
        mock_repodata = RepoData(
            repo_name="test-repo",
            repo_url="https://github.com/test/repo",
            repo_commit="abc123",
            repo_commit_timestamp=datetime.now().isoformat(),
            metadata={
                "tools": {
                    "tool1": {"version": "1.0.0"},
                    "tool2": {"version": "2.0.0"}
                }
            }
        )
        
        mock_queries.get_latest.return_value = mock_repodata
        
        # Test retrieval
        tools = get_tools_from_repodata(mock_queries, "test-repo")
        
        assert tools is not None
        assert "tool1" in tools
        assert "tool2" in tools
        assert tools["tool1"]["version"] == "1.0.0"
    
    def test_get_tools_via_reference(self):
        """Test retrieving tools via last_commit_id_with_tools reference."""
        mock_queries = MagicMock()
        
        # Create mock repodata with reference
        mock_repodata_with_ref = RepoData(
            repo_name="test-repo",
            repo_url="https://github.com/test/repo",
            repo_commit="def456",
            repo_commit_timestamp=datetime.now().isoformat(),
            metadata={
                "last_commit_id_with_tools": "abc123",
                "changes": ["Some changes"]
            }
        )
        
        # Create mock repodata with actual tools
        mock_repodata_with_tools = RepoData(
            repo_name="test-repo",
            repo_url="https://github.com/test/repo",
            repo_commit="abc123",
            repo_commit_timestamp=(datetime.now() - timedelta(hours=1)).isoformat(),
            metadata={
                "tools": {
                    "tool1": {"version": "1.0.0"},
                    "tool2": {"version": "2.0.0"}
                }
            }
        )
        
        # Configure mocks
        mock_queries.get_latest.return_value = mock_repodata_with_ref
        mock_queries.query.return_value = [mock_repodata_with_tools]
        
        # Test retrieval
        tools = get_tools_from_repodata(mock_queries, "test-repo")
        
        assert tools is not None
        assert "tool1" in tools
        assert "tool2" in tools
        # Verify query was called with the referenced commit
        mock_queries.query.assert_called_with(
            repo_name="test-repo",
            repo_commit="abc123",
            limit=1
        )
    
    def test_get_tools_no_tools_found(self):
        """Test behavior when no tools are found."""
        mock_queries = MagicMock()
        
        # Create mock repodata without tools or reference
        mock_repodata = RepoData(
            repo_name="test-repo",
            repo_url="https://github.com/test/repo",
            repo_commit="ghi789",
            repo_commit_timestamp=datetime.now().isoformat(),
            metadata={
                "branch": "main",
                "author": "test@example.com"
            }
        )
        
        mock_queries.get_latest.return_value = mock_repodata
        
        # Test retrieval
        tools = get_tools_from_repodata(mock_queries, "test-repo")
        
        assert tools is None
    
    def test_get_tools_with_specific_commit(self):
        """Test retrieving tools from a specific commit."""
        mock_queries = MagicMock()
        
        mock_repodata = RepoData(
            repo_name="test-repo",
            repo_url="https://github.com/test/repo",
            repo_commit="specific123",
            repo_commit_timestamp=datetime.now().isoformat(),
            metadata={
                "tools": {"tool1": {"enabled": True}}
            }
        )
        
        mock_queries.query.return_value = [mock_repodata]
        
        # Test retrieval with specific commit
        tools = get_tools_from_repodata(mock_queries, "test-repo", "specific123")
        
        assert tools is not None
        assert "tool1" in tools
        # Verify query was called with specific commit
        mock_queries.query.assert_called_with(
            repo_name="test-repo",
            repo_commit="specific123",
            limit=1
        )
    
    def test_get_tools_with_history(self):
        """Test recursive tool retrieval with multiple references."""
        mock_queries = MagicMock()
        
        # Create a chain of commits
        commit3 = RepoData(
            repo_name="test-repo",
            repo_url="https://github.com/test/repo",
            repo_commit="commit3",
            repo_commit_timestamp=datetime.now().isoformat(),
            metadata={"last_commit_id_with_tools": "commit2"}
        )
        
        commit2 = RepoData(
            repo_name="test-repo",
            repo_url="https://github.com/test/repo",
            repo_commit="commit2",
            repo_commit_timestamp=(datetime.now() - timedelta(hours=1)).isoformat(),
            metadata={"last_commit_id_with_tools": "commit1"}
        )
        
        commit1 = RepoData(
            repo_name="test-repo",
            repo_url="https://github.com/test/repo",
            repo_commit="commit1",
            repo_commit_timestamp=(datetime.now() - timedelta(hours=2)).isoformat(),
            metadata={
                "tools": {
                    "tool1": {"version": "1.0.0"},
                    "tool2": {"version": "2.0.0"}
                }
            }
        )
        
        # Configure mocks to return commits in sequence
        def mock_query(repo_name, repo_commit, limit):
            if repo_commit == "commit3":
                return [commit3]
            elif repo_commit == "commit2":
                return [commit2]
            elif repo_commit == "commit1":
                return [commit1]
            return []
        
        mock_queries.query.side_effect = mock_query
        
        # Test retrieval
        tools = get_tools_with_history(mock_queries, "test-repo", "commit3")
        
        assert tools is not None
        assert "tool1" in tools
        assert tools["tool1"]["version"] == "1.0.0"
    
    def test_get_tools_with_history_cycle_prevention(self):
        """Test that cycles are prevented in recursive retrieval."""
        mock_queries = MagicMock()
        
        # Create a cycle: commit1 -> commit2 -> commit1
        commit1 = RepoData(
            repo_name="test-repo",
            repo_url="https://github.com/test/repo",
            repo_commit="commit1",
            repo_commit_timestamp=datetime.now().isoformat(),
            metadata={"last_commit_id_with_tools": "commit2"}
        )
        
        commit2 = RepoData(
            repo_name="test-repo",
            repo_url="https://github.com/test/repo",
            repo_commit="commit2",
            repo_commit_timestamp=datetime.now().isoformat(),
            metadata={"last_commit_id_with_tools": "commit1"}
        )
        
        def mock_query(repo_name, repo_commit, limit):
            if repo_commit == "commit1":
                return [commit1]
            elif repo_commit == "commit2":
                return [commit2]
            return []
        
        mock_queries.query.side_effect = mock_query
        
        # Test retrieval - should not infinitely loop
        tools = get_tools_with_history(mock_queries, "test-repo", "commit1")
        
        assert tools is None
    
    def test_set_tools_with_reference(self):
        """Test setting a reference to a commit with tools."""
        mock_queries = MagicMock()
        
        updated_repodata = RepoData(
            repo_name="test-repo",
            repo_url="https://github.com/test/repo",
            repo_commit="new_commit",
            repo_commit_timestamp=datetime.now().isoformat(),
            metadata={
                "last_commit_id_with_tools": "commit_with_tools",
                "other_data": "preserved"
            }
        )
        
        mock_queries.update_metadata.return_value = updated_repodata
        
        # Test update
        result = set_tools_with_reference(
            mock_queries,
            "some-uuid",
            "commit_with_tools"
        )
        
        assert result is not None
        assert result.metadata["last_commit_id_with_tools"] == "commit_with_tools"
        
        # Verify update was called correctly
        mock_queries.update_metadata.assert_called_with(
            id="some-uuid",
            metadata={"last_commit_id_with_tools": "commit_with_tools"},
            merge=True
        )
