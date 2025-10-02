from fundamental_ocean.utils.modal_utils import App  # type: ignore
from fundamental_ocean.utils.modal_utils import base_image

# Create the main Modal app that will be shared across all cron jobs
app = App("fundamental-ocean-cron", image=base_image)
