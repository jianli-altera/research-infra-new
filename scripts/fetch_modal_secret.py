#!/usr/bin/env python3
"""Fetch a secret value from Modal.

All secrets are stored in workspace 'shortcut', environment 'longdev'.

Usage:
    modal profile activate shortcut && modal run --env longdev --quiet scripts/fetch_modal_secret.py --secret-name auth-jwt-token --key JWT_SECRET_BACKEND_AUTH
    modal profile activate shortcut && modal run --env longdev --quiet scripts/fetch_modal_secret.py --secret-name googlecloud-secret --key POSTGRES_PASSWORD
    modal profile activate shortcut && modal run --env longdev --quiet scripts/fetch_modal_secret.py --secret-name benchmark-api-key --key BENCHMARK_API_KEY
"""

import modal
import sys
import os

app = modal.App("fetch-secret")

# Note: We can't use dynamic secrets in decorators, so we'll create functions for common secrets
# and select which one to use based on the secret-name parameter


@app.function(secrets=[modal.Secret.from_name("auth-jwt-token")])
def get_auth_jwt_token(key: str):
    return os.environ.get(key)


@app.function(secrets=[modal.Secret.from_name("googlecloud-secret")])
def get_googlecloud_secret(key: str):
    return os.environ.get(key)


@app.function(secrets=[modal.Secret.from_name("benchmark-api-key")])
def get_benchmark_api_key(key: str):
    return os.environ.get(key)


@app.function(secrets=[modal.Secret.from_name("github-token")])
def get_github_token(key: str):
    return os.environ.get(key)


@app.local_entrypoint()
def main(secret_name: str, key: str):
    """Fetch a secret from Modal by spawning a container."""
    # Map secret names to their corresponding functions
    secret_functions = {
        "auth-jwt-token": get_auth_jwt_token,
        "googlecloud-secret": get_googlecloud_secret,
        "benchmark-api-key": get_benchmark_api_key,
        "github-token": get_github_token,
    }

    if secret_name not in secret_functions:
        print(
            f"Error: Unknown secret '{secret_name}'. Supported secrets: {list(secret_functions.keys())}",
            file=sys.stderr,
        )
        sys.exit(1)

    # Call the appropriate function
    func = secret_functions[secret_name]
    secret_value = func.remote(key)

    if secret_value:
        print(secret_value, end="")
    else:
        print(
            f"Error: Key '{key}' not found in secret '{secret_name}'", file=sys.stderr
        )
        sys.exit(1)
