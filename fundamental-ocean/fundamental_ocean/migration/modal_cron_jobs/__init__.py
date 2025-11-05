"""
Modal cron jobs for fundamental-ocean.

This package contains scheduled jobs that run on Modal's infrastructure:
- langsmith_to_cloudsql_cron: Hourly retrieval of LangSmith traces
- shortcut_gcs_to_cloudsql_cron: Periodic migration of GCS data to CloudSQL
- programmatic_verification_cron: Periodic migration of programmatic verification scores
"""

# Import modal_app first to ensure app is created
from . import modal_app

# Then import cron modules which will register functions with the app
from . import langsmith_to_cloudsql_cron

__all__ = [
    "modal_app",
    "langsmith_to_cloudsql_cron",
]
