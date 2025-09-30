# Checkpoint Generation with vLLM

This module provides a Modal-based inference service for running text generation using trained model checkpoints with vLLM.

## Overview

The `checkpoint_generation.py` file implements a scalable inference service that:
- Loads model checkpoints from a Modal volume
- Provides both CLI and HTTP API interfaces
- Uses vLLM for efficient GPU-accelerated inference
- Supports configurable sampling parameters

## Prerequisites

- Modal account and CLI setup
- Access to the model checkpoint volume (`roshni-checkpoints`)
- Hugging Face secrets configured (if required for model access)

## Usage

### 1. CLI Inference (One-time)

Run inference directly from the command line:

```bash
modal run agent/generation/checkpoint_generation.py
```

This will use the default prompt "Hello, how are you?" and generate a response.

To use a custom prompt:

```bash
modal run agent/generation/checkpoint_generation.py --prompt "Your custom prompt here"
```

### 2. HTTP API Endpoint (Deployed Service)

Deploy the inference service as a persistent endpoint:

```bash
modal deploy agent/generation/checkpoint_generation.py
```

Once deployed, make POST requests to the endpoint:

```bash
curl -X POST https://fairies-training--vllm-inference-inference-endpoint.modal.run \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Your prompt here",
    "temperature": 0.7,
    "max_tokens": 512
  }'
```

#### API Parameters

- `prompt` (string, required): The input text to generate from
- `temperature` (float, optional): Controls randomness (default: 0.7)
- `max_tokens` (int, optional): Maximum tokens to generate (default: 512)

#### API Response

```json
{
  "generated_text": "Generated response text here"
}
```

## Configuration

### Model Configuration

The service is configured to use:
- **Model Path**: `/models/global_step_400` (default checkpoint)
- **GPU**: A100-40GB
- **Max Model Length**: 2048 tokens
- **Data Type**: float16
- **Tensor Parallel Size**: 1 (single GPU)

### Sampling Parameters

Default sampling parameters:
- **Temperature**: 0.7
- **Top-p**: 0.9
- **Max Tokens**: 512

These can be overridden via the API or CLI arguments.

### Scaling and Performance

- **Scale-down Window**: 5 minutes (keeps warm instances)
- **Volume Mount**: `/models` → `roshni-checkpoints` volume
- **Secrets**: Uses `hf_secrets` for Hugging Face access if needed

## Customization

To modify the service for your needs:

1. **Change Model Path**: Update `model_name` parameter in the `VLLMInference` class
2. **Adjust GPU Requirements**: Modify `gpu_config` variable
3. **Update Sampling Parameters**: Change defaults in the `setup()` method
4. **Modify Model Configuration**: Adjust parameters in the `LLM()` initialization

## Troubleshooting

- Ensure the Modal volume contains your model checkpoint
- Verify GPU availability for the specified configuration
- Check that all dependencies are properly installed in the image
- Monitor Modal logs for any initialization or inference errors

## Dependencies

The service uses:
- vLLM 0.5.3
- PyTorch 2.3.1
- Transformers
- FastAPI
- Modal SDK
