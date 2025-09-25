### Modal SFT Training (GCS-mounted)

This repo includes a Modal app (`modal_training_app.py`) that mirrors the SFT training launched in the shell script, mounts a Google Cloud Storage bucket into the container, and runs the SFT entrypoint via `torchrun -m verl.trainer.fsdp_sft_trainer` on H100 GPUs.

Reference: Modal Cloud Bucket Mounts docs: [Cloud bucket mounts](https://modal.com/docs/guide/cloud-bucket-mounts)

---

### 1) Prerequisites

Install uv:
`curl -LsSf https://astral.sh/uv/install.sh | sh`

Set up environment:
```
uv venv --python 3.12
source .venv/bin/activate
uv sync
```
You will need to run `source .venv/bin/activate` to activate the uv venv.

- Modal CLI installed and logged in (`pip install modal-client` → `modal setup`)
- Access to H100 GPUs on your Modal account
- GCS bucket and a service account JSON with access to the bucket
- Your training code (Python module `verl`) must be available in the image or on `PYTHONPATH`

---

### 2) Create Modal environment: `training`

You can create an environment in the Modal web console, then deploy/invoke to it with `--env training`.

If you already use environments, you can simply deploy with the `training` env:

```bash
modal deploy --env training modal_training_app.py
```

Then invoke with the same environment:

```bash
modal run --env training modal_training_app.py::run_sft_training
```

---

### 3) Create secrets

We use two secrets:

- `gcs-credentials`: holds S3-compatible HMAC keys for GCS (required: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`). These are GCS HMAC keys, not standard service account JSON. You can also include `GOOGLE_ACCESS_KEY_ID` and `GOOGLE_ACCESS_KEY_SECRET`; Modal will map either set.
- `training-env` (optional): holds tokens like `HF_TOKEN`, `WANDB_API_KEY`, etc.

Create them in the Modal console or via CLI. Example (CLI):

```bash
# Create a GCS HMAC key first (see below), then set as a Modal secret
modal secret create gcs-credentials \
  AWS_ACCESS_KEY_ID="<GCS_HMAC_ACCESS_KEY_ID>" \
  AWS_SECRET_ACCESS_KEY="<GCS_HMAC_SECRET_ACCESS_KEY>" \
  GOOGLE_ACCESS_KEY_ID="<GCS_HMAC_ACCESS_KEY_ID>" \
  GOOGLE_ACCESS_KEY_SECRET="<GCS_HMAC_SECRET_ACCESS_KEY>"

# Optional: training env vars
modal secret create training-env \
  HF_TOKEN="..." \
  WANDB_API_KEY="..."
```

---

### 4) Configure your bucket mount

`modal_training_app.py` mounts your bucket at `/gcs` using CloudBucketMount with the GCS endpoint. Set these environment variables before deploy/run or edit the defaults in the file:

- `GCS_BUCKET` (required): your bucket name (no `gs://` prefix)
- `GCS_PREFIX` (optional): key prefix to mount under the bucket. Must end with `/`.

Example:

```bash
export GCS_BUCKET=my-bucket-name
export GCS_PREFIX=home/tianhangzhu/
```

For usage details and limitations of bucket mounts (e.g., append/rename restrictions), see the docs: [Cloud bucket mounts](https://modal.com/docs/guide/cloud-bucket-mounts).

---

### 5a) Creating GCS HMAC keys (required for S3-compatible mount)

GCS HMAC keys are distinct from service account JSON and are needed for S3-compatible access:

```bash
PROJECT_ID=your-project
SA_EMAIL=modal-gcs-mounter@${PROJECT_ID}.iam.gserviceaccount.com

# Ensure the service account exists and has the right permissions on the bucket
gcloud iam service-accounts create modal-gcs-mounter --project $PROJECT_ID || true
gcloud storage buckets add-iam-policy-binding gs://$GCS_BUCKET \
  --member=serviceAccount:$SA_EMAIL \
  --role=roles/storage.objectAdmin

# Create HMAC key (requires Owner/Service Account Token Creator permissions on the SA)
gsutil hmac create -p $PROJECT_ID $SA_EMAIL
# Output will include AccessId and Secret
```

Use the AccessId as `AWS_ACCESS_KEY_ID` and Secret as `AWS_SECRET_ACCESS_KEY` in the `gcs-credentials` secret.

---

### 5) Deploy and run

Deploy the app (builds the image if needed):

```bash
modal deploy --env training modal_training_app.py
```

Run with defaults mirrored from the shell script:

```bash
modal run --env training modal_training_app.py::run_sft_training
```

Override parameters as needed (e.g., dataset paths relative to `/gcs`):

```bash
modal run --env training modal_training_app.py::run_sft_training \
  --train_file_rel "leader_shortcut_data_full/compacted_1b1/leader_train_multiturn_...jsonl" \
  --test_file_rel  "leader_shortcut_data_full/compacted_1b1/leader_test_multiturn_...jsonl" \
  --initial_model_path "Qwen/Qwen2.5-Coder-0.5B-Instruct" \
  --lr 4e-4 \
  --micro_batch_size_per_gpu 1 \
  --train_batch_size 512 \
  --max_length 22000 \
  --total_epochs 8
```

The function launches `torchrun` with `-m verl.trainer.fsdp_sft_trainer` and logs to the console. Checkpoints/logs default to `/gcs/output_new/<experiment_name>`.

---

### 6) Notes on training code and image

- Ensure your training package `verl` is available in the image. You can
  - bake it into the image (e.g., `pip_install(".")` if your repo contains it),
  - `git clone` it during image build, or
  - set `pythonpath_extra` when invoking to add its path.
- If you hit CloudBucketMount write limitations, set `output_root` to a local path (e.g., `/root/output`), then copy results to `/gcs` after training.


