from pathlib import Path

import modal

import longcut_proxy

IGNORE_FILES = [
    "*.venv",
    "__pycache__",
    ".pytest_cache",
    "*.pyc",
    "*.pyo",
]


def build_proxy_image() -> modal.Image:
    return (
        modal.Image.debian_slim(python_version="3.12")
        .workdir("/longcut_proxy")
        .pip_install_from_pyproject(Path(__file__).parent / "pyproject.toml")
        .pip_install(
            "websockets>=11.0.0",
        )
        .add_local_python_source(longcut_proxy.__name__)
    )


longcut_proxy_image = build_proxy_image()

gcs_secret = modal.Secret.from_name(
    "googlecloud-secret",
    environment_name="main",
    required_keys=["GOOGLE_ACCESS_KEY_ID", "GOOGLE_ACCESS_KEY_SECRET"],
)

gcp_test_bucket = modal.CloudBucketMount(
    bucket_name="shortcut_bg_task",
    bucket_endpoint_url="https://storage.googleapis.com",
    secret=gcs_secret,
)
