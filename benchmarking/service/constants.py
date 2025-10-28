import os
from dotenv import load_dotenv
from benchmarking.deployment.modal_constants import BENCHMARK_SERVICE, VERIFICATION_API
from benchmarking.deployment.modal_utils import get_app_name

load_dotenv()


def get_shortcut_runner_app_name():
    """Get the shortcut runner app name dynamically (for runtime usage)."""
    # Allow environment variable override for CI/test environments
    return os.getenv("SHORTCUT_RUNNER_APP_NAME") or get_app_name(BENCHMARK_SERVICE)


def get_verification_app_name():
    """Get the verification app name dynamically (for runtime usage)."""
    # Allow environment variable override for CI/test environments
    return os.getenv("VERIFICATION_APP_NAME") or get_app_name(VERIFICATION_API)


# These constants are computed at module import time
# The app names are used by Modal app definitions which need constants at import
SHORTCUT_RUNNER_APP_NAME = get_shortcut_runner_app_name()
VERIFICATION_APP_NAME = get_verification_app_name()
MAX_CONCURRENT_QUERIES = 300

# Pagination constants
MAX_PAGE_SIZE = 500
DEFAULT_PAGE_SIZE = 500
