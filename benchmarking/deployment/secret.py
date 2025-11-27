"""
Benchmarking module secrets - using standardized Modal secret names.
"""

import modal

# Secrets using standardized names
# Note: environment_name is omitted so Modal automatically uses the deployment environment
shortcut_secret = modal.Secret.from_name(
    "shortcut-secrets", required_keys=["SHORTCUT_URL", "EVENT_SERVER_URL"]
)
anthropic_secret = modal.Secret.from_name(
    "anthropic-secret", required_keys=["ANTHROPIC_API_KEY"]
)
vercel_secret = modal.Secret.from_name(
    "vercel-secrets", required_keys=["VERCEL_BYPASS_HEADER"]
)
better_auth_secret = modal.Secret.from_name(
    "better-auth-secrets", required_keys=["BETTER_AUTH_EMAIL", "BETTER_AUTH_PASSWORD"]
)
supabase_secrets = modal.Secret.from_name(
    "supabase-secrets", required_keys=["SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY"]
)
gcs_secret = modal.Secret.from_name(
    "googlecloud-secret",
    required_keys=[
        "GOOGLE_ACCESS_KEY_ID",
        "GOOGLE_ACCESS_KEY_SECRET",
        "POSTGRES_PASSWORD",
    ],
)
sendgrid_secret = modal.Secret.from_name(
    "sendgrid-secret", required_keys=["SENDGRID_API_KEY", "HOST_DOMAIN"]
)
polar_secret = modal.Secret.from_name(
    "polar-secrets",
    required_keys=[
        "POLAR_ACCESS_TOKEN",
        "POLAR_ENVIRONMENT",
        "POLAR_PREMIUM_PRODUCT_ID",
        "POLAR_MAX_PRODUCT_ID",
        "POLAR_METER_ID",
    ],
)
langsmith_secret = modal.Secret.from_name(
    "langsmith-secret", required_keys=["LANGCHAIN_API_KEY", "LANGSMITH_API_KEY"]
)
executor_secret = modal.Secret.from_name(
    "executor-secret", required_keys=["SPREADJS_EXECUTOR_ENDPOINT"]
)
benchmark_auth_secret = modal.Secret.from_name(
    "benchmark-api-key", required_keys=["BENCHMARK_API_KEY", "JWT_SECRET_BACKEND_AUTH"]
)
github_token_secret = modal.Secret.from_name(
    "github-token", required_keys=["GITHUB_TOKEN"]
)

# TODO: add the following when we use gmail service
# gmail_secret = modal.Secret.from_name(
#     "gmail-secrets",
#     required_keys=[
#         "GOOGLE_SERVICE_ACCOUNT_INFO",
#         "GOOGLE_DELEGATED_EMAIL",
#         "GOOGLE_PROJECT_ID",
#     ],
# )
