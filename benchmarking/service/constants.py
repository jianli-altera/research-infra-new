import os

from dotenv import load_dotenv

load_dotenv()

# Modal app names with automatic username prefixing for local dev
# Allow environment variables to override for testing (CI/CD can set specific names)
# Import is delayed to avoid import errors during Modal deployment parsing
def _get_app_names():
    from fundamental_ocean.modal_utils.app_names import get_app_name
    from fundamental_ocean.modal_utils.constants import BENCHMARK_SERVICE, VERIFICATION_API

    return (
        os.getenv("SHORTCUT_RUNNER_APP_NAME") or get_app_name(BENCHMARK_SERVICE),
        os.getenv("VERIFICATION_APP_NAME") or get_app_name(VERIFICATION_API),
    )

SHORTCUT_RUNNER_APP_NAME, VERIFICATION_APP_NAME = _get_app_names()
MAX_CONCURRENT_QUERIES = 300

# Pagination constants
MAX_PAGE_SIZE = 500
DEFAULT_PAGE_SIZE = 500
