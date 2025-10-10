"""
This script is used to build the longcut_py_volume that contains the longcut library and repo.

Usage:
modal run --env training2 rl_env/envs/orchestrator_env/utils/build_longcut_volume.py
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
def seed_repo(repo_url: str):
    import os
    import shutil
    import subprocess
    from datetime import datetime, timezone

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

    base_dir = "/mnt"
    os.makedirs(base_dir, exist_ok=True)

    tmp_dir = os.path.join(base_dir, "_tmp_clone")
    if os.path.exists(tmp_dir):
        shutil.rmtree(tmp_dir)

    # Clone shallow copy of default branch
    subprocess.check_call(["git", "clone", "--depth", "1", repo_url, tmp_dir])

    # Resolve commit hash
    commit_hash = (
        subprocess.check_output(["git", "-C", tmp_dir, "rev-parse", "HEAD"])  # nosec B603
        .decode()
        .strip()
    )

    final_dir = os.path.join(base_dir, commit_hash)
    if os.path.exists(final_dir):
        shutil.rmtree(final_dir)

    # Remove VCS metadata and move to final destination
    shutil.rmtree(os.path.join(tmp_dir, ".git"), ignore_errors=True)
    shutil.move(tmp_dir, final_dir)

    # Rewrite /mnt/latest as a real directory copy (no symlink)
    latest_dir = os.path.join(base_dir, "latest")
    if os.path.exists(latest_dir):
        shutil.rmtree(latest_dir)
    shutil.copytree(final_dir, latest_dir)

    # Write a new per-run changelog file (no append, S3-safe)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d-%H-%M-%S")
    changelog_path = os.path.join(base_dir, f"CHANGELOG-{timestamp}.txt")
    content = f"timestamp={timestamp}\ncommit={commit_hash}\nrepo={repo_url}\n"
    with open(changelog_path, "w", encoding="utf-8") as f:
        f.write(content)

    longcut_py_volume.commit()


@app.local_entrypoint()
def main():
    # Use your private repo URL here
    seed_repo.remote("https://github.com/lyfegame/longcut.git")
