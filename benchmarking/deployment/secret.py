import modal

# slack_secret = modal.Secret.from_name(
#     "slack-secrets",
#     required_keys=[
#         "SLACK_BOT_TOKEN",
#         "SLACK_SIGNING_SECRET",
#     ],
# )

shortcut_secret = modal.Secret.from_name(
    "shortcut-secrets",
    required_keys=[
        # staging: https://staging.tryshortcut.ai
        # production: https://www.tryshortcut.ai
        "SHORTCUT_URL",
        # staging: https://shortcut-staging--shortcut-event-server-shortcut-event-server.modal.run
        # production: https://shortcut--shortcut-event-server-shortcut-event-server.modal.run
        "EVENT_SERVER_URL",
    ],
)

anthropic_secret = modal.Secret.from_name(
    "anthropic-api-key",
    required_keys=[
        "ANTHROPIC_API_KEY",
    ],
)

vercel_secret = modal.Secret.from_name(
    "vercel-secrets",
    required_keys=[
        "VERCEL_BYPASS_HEADER",
    ],
)


better_auth_secret = modal.Secret.from_name(
    "better-auth-secrets",
    required_keys=[
        "BETTER_AUTH_EMAIL",
        "BETTER_AUTH_PASSWORD",
    ],
)

supabase_secrets = modal.Secret.from_name(
    "supabase-secrets",
    required_keys=[
        "SUPABASE_URL",
        "SUPABASE_SERVICE_ROLE_KEY",
    ],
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

gcs_secret = modal.Secret.from_name(
    "gcp-credentials",
    required_keys=[
        "GOOGLE_ACCESS_KEY_ID",
        "GOOGLE_ACCESS_KEY_SECRET",
        "POSTGRES_PASSWORD",  # PostgreSQL password for GCP Cloud SQL
        "GCP_CREDENTIALS_JSON",  # for google cloud storage
    ],
)

sendgrid_secret = modal.Secret.from_name(
    "sendgrid-secret",
    required_keys=[
        "SENDGRID_API_KEY",
        # production: tryshortcut.ai
        # staging: inbound.altera.al
        "HOST_DOMAIN",  # e.g., "inbound.altera.al"
    ],
)

polar_secret = modal.Secret.from_name(
    "polar-secrets",
    required_keys=[
        "POLAR_ACCESS_TOKEN",  # API access token
        "POLAR_ENVIRONMENT",  # "production" or "sandbox"
        "POLAR_PREMIUM_PRODUCT_ID",  # Premium product ID
        "POLAR_MAX_PRODUCT_ID",  # Max product ID
        "POLAR_METER_ID",  # Meter ID for message tracking
    ],
)

langsmith_secret = modal.Secret.from_name(
    "langsmith-secret",
    required_keys=["LANGCHAIN_API_KEY", "LANGSMITH_API_KEY"],
)
