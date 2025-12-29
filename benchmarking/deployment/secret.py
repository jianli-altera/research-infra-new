"""
Benchmarking module secrets - using standardized Modal secret names.
"""

import modal

# Secrets using standardized names
# Note: environment_name is omitted so Modal automatically uses the deployment environment
anthropic_secret = modal.Secret.from_name(
    "anthropic-secret", required_keys=["ANTHROPIC_API_KEY"]
)
gcs_secret = modal.Secret.from_name(
    "googlecloud-secret",
    required_keys=[
        "GOOGLE_ACCESS_KEY_ID",
        "GOOGLE_ACCESS_KEY_SECRET",
        "POSTGRES_PASSWORD",
    ],
)
langsmith_secret = modal.Secret.from_name(
    "langsmith-secret", required_keys=["LANGCHAIN_API_KEY", "LANGSMITH_API_KEY"]
)
executor_secret = modal.Secret.from_name(
    "executor-secret", required_keys=["SPREADJS_EXECUTOR_ENDPOINT"]
)
benchmark_auth_secret = modal.Secret.from_name(
    "benchmark-api-key",
    required_keys=[
        "BENCHMARK_API_KEY",
        "JWT_SECRET_BACKEND_AUTH",
        "JWT_SECRET_AUTH_SERVICE",
    ],
)
github_token_secret = modal.Secret.from_name(
    "github-token", required_keys=["GITHUB_TOKEN"]
)
vercel_secret = modal.Secret.from_name(
    "vercel-secrets", required_keys=["VERCEL_BYPASS_HEADER"]
)
