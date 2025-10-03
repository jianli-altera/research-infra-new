"""
Database access layer for Ocean SDK.

Provides two-layer query interface:
- Layer 1: database.Database - Raw SQL queries
- Layer 2: executions/tasks/verifications - Domain-specific queries
"""

from fundamental_ocean.db.database import Database
from fundamental_ocean.db.executions import ExecutionQueries
from fundamental_ocean.db.tasks import TaskQueries
from fundamental_ocean.db.verifications import VerificationQueries

__all__ = ["Database", "ExecutionQueries", "TaskQueries", "VerificationQueries"]
