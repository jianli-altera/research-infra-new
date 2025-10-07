import subprocess

from deployment.image import image
from deployment.secret import gcs_secret
from deployment.volume import gcp_test_bucket

import modal

app = modal.App()


@app.function(
    image=image,
    volumes={
        "/gcs_test": gcp_test_bucket,
    },
    secrets=[gcs_secret],
)
def f():
    subprocess.run(["ls", "/gcs_test"], check=True)
    with open("/gcs_test/test.txt", "w") as f:
        f.write("Hello, world!")
    subprocess.run(["ls", "/gcs_test"], check=True)
    subprocess.run(["rm", "/gcs_test/test.txt"], check=True)
    subprocess.run(["ls", "/gcs_test"], check=True)
