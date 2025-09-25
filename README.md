### Modal SFT Training (GCS-mounted)

This repo includes a Modal app (`modal_training_app.py`) that mirrors the SFT training launched in the shell script, mounts a Google Cloud Storage bucket into the container, and runs the SFT entrypoint via `torchrun -m verl.trainer.fsdp_sft_trainer` on H100 GPUs.

Reference: Modal Cloud Bucket Mounts docs: [Cloud bucket mounts](https://modal.com/docs/guide/cloud-bucket-mounts)

---

### 1) Prerequisites

You have access to Modal and Google cloud bucket

### 2) Example command

```bash
modal run --env training modal_training_app.py::run_sft_training
```