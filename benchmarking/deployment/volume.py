from benchmarking.deployment.secret import gcs_secret

import modal

# Volume for storing outputs
outputs_volume = modal.Volume.from_name("slack-bot-outputs", create_if_missing=True)

gcp_test_bucket = modal.CloudBucketMount(
    bucket_name="shortcut_bg_task",
    bucket_endpoint_url="https://storage.googleapis.com",
    secret=gcs_secret,
)
