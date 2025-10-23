from modal import App

from fundamental_ocean.modal_utils.app_names import get_app_name
from fundamental_ocean.modal_utils.constants import OCEAN_MIGRATION_CRON
from fundamental_ocean.utils.modal_utils import base_image

# Create the main Modal app that will be shared across all cron jobs
# Use environment-aware naming
APP_NAME = get_app_name(OCEAN_MIGRATION_CRON)
app = App(APP_NAME, image=base_image)
