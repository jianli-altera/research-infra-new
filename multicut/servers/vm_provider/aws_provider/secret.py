import modal

# this secret is in fairies/training2 environment
aws_secret = modal.Secret.from_name(
    "aws-vm-manager",
    required_keys=["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_DEFAULT_REGION"],
    # Note: we currently use the fairies/training2 environment for the aws credentials
    environment_name="training2",
)
