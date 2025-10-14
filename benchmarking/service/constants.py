import os

from dotenv import load_dotenv

load_dotenv()

SHORTCUT_RUNNER_APP_NAME = os.environ.get(
    "SHORTCUT_RUNNER_APP_NAME", "benchmark-service"
)

MAX_CONCURRENT_QUERIES = 300
