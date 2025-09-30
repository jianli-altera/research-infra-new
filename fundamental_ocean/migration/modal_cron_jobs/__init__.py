"""
Modal cron jobs for fundamental-ocean.

This package contains scheduled jobs that run on Modal's infrastructure:
- langsmith_trace_retrieval_cron: Hourly retrieval of LangSmith traces
"""

from .modal_app import app

__all__ = ["app"]
