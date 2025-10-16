import os

from dotenv import load_dotenv

load_dotenv()

SHORTCUT_RUNNER_APP_NAME = os.environ.get(
    "SHORTCUT_RUNNER_APP_NAME", "shuying-test-benchmark-service"
)
VERIFICATION_APP_NAME = os.environ.get(
    "VERIFICATION_APP_NAME", "shuying-test-verification-api"
)
MAX_CONCURRENT_QUERIES = 300

# Pagination constants
MAX_PAGE_SIZE = 500
DEFAULT_PAGE_SIZE = 500
