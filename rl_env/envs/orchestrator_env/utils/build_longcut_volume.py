"""
modal run --env training2 /rl_env/envs/orchestrator_env/utils/build_longcut_volume.py
"""

import modal

longcut_py_volume = modal.Volume.from_name("longcut_py_volume", create_if_missing=True)
app = modal.App("build-longcut-volume")
image = modal.Image.debian_slim().apt_install("git")


@app.function(
    image=image,
    volumes={"/mnt": longcut_py_volume},
    secrets=[modal.Secret.from_name("github-secret")],
)
def seed_repo(repo_url: str, dest_dir: str = "longcut/"):
    import os
    import shutil
    import subprocess

    # If a token is provided via secret, rewrite https://github.com URLs to include auth
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        subprocess.check_call(
            [
                "git",
                "config",
                "--global",
                f"url.https://x-access-token:{token}@github.com/.insteadOf",
                "https://github.com/",
            ]
        )

    dest = f"/mnt/{dest_dir}"
    if os.path.exists(dest):
        shutil.rmtree(dest)
    subprocess.check_call(["git", "clone", "--depth", "1", repo_url, dest])
    shutil.rmtree(os.path.join(dest, ".git"), ignore_errors=True)
    longcut_py_volume.commit()


@app.local_entrypoint()
def main():
    # Use your private repo URL here
    seed_repo.remote("https://github.com/lyfegame/longcut.git", "longcut/")
