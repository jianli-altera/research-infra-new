"""AWS provider secrets."""

import modal

# This secret is in fairies/training2 environment
aws_secret = modal.Secret.from_name(
    "aws-secret",
    environment_name="training2",
    required_keys=["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_DEFAULT_REGION"],
)
