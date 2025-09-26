#!/usr/bin/env python3
"""
Configuration for CloudSQL and GCS connections.
"""

# CloudSQL Configuration for shortcut-infra
CLOUDSQL_CONFIG = {
    "host": "34.187.155.101",
    "port": 5432,
    "database": "postgres",  # or create a specific database for traces
    "user": "postgres",
    "password": "J|erJ;t{3o}IE,}V",
}

# Connection string
CLOUDSQL_CONNECTION_STRING = f"postgresql://{CLOUDSQL_CONFIG['user']}:{CLOUDSQL_CONFIG['password']}@{CLOUDSQL_CONFIG['host']}:{CLOUDSQL_CONFIG['port']}/{CLOUDSQL_CONFIG['database']}"

# GCS Configuration
GCS_BUCKET = "shortcut_bg_task"

# Task folder prefix in GCS
GCS_TASK_PREFIX = "task/"
