# Checkpoint Generation with vLLM

This module provides a Modal-based inference service for running text generation using trained model checkpoints with vLLM.

## Overview

The `checkpoint_generation.py` file implements a scalable inference service that:
- Loads model checkpoints from a Modal volume
- Provides both CLI and HTTP API interfaces
- Uses vLLM for efficient GPU-accelerated inference
- Supports configurable sampling parameters
- Uses environment-specific configuration via `.env` files

## Prerequisites

- Modal account and CLI setup
- Access to the model checkpoint volume (`training-checkpoints`) in the `fairies` team's `training` environment
- Hugging Face secrets configured (if required for model access)
- Ensure that `consolidate_checkpoint` function is running on Modal

## Environment Configuration

The service supports different environments via the `ENV` environment variable and `.env` files:

- **Development**: `ENV=dev` - Uses `.env.dev` configuration
- **Production**: `ENV=prod` - Uses `.env.prod` configuration

Environment files are located in `agent/generation/utils/`:
- `agent/generation/utils/.env.dev` - Development configuration
- `agent/generation/utils/.env.prod` - Production configuration

## Usage

### 1. CLI Inference (One-time)

Run inference directly from the command line:

**For development:**
```bash
ENV=dev modal run agent/generation/checkpoint_generation.py
```

**For production:**
```bash
ENV=prod modal run agent/generation/checkpoint_generation.py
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

### Environment Variables

The service reads configuration from environment files. Key variables include:

- `MODEL_NAME` - Name of the model to serve
- `APPLICATION_NAME` - Modal application name
- `CHECKPOINT_CONSOLIDATION_URL` - URL for checkpoint consolidation service

### Model Configuration

The service is configured to use:
- **Model Path**: Loaded from `MODEL_NAME` environment variable
- **GPU**: Configurable via `GPU_CONFIG` (default: A100-40GB)
- **Max Model Length**: 32768 tokens
- **Data Type**: bfloat16
- **Tensor Parallel Size**: Configurable via `N_GPU` (default: 1)

### Sampling Parameters

Default sampling parameters:
- **Temperature**: 0.7
- **Top-p**: 0.9
- **Max Tokens**: 512

These can be overridden via the API or CLI arguments.

### Scaling and Performance

- **Scale-down Window**: 15 minutes (keeps warm instances)
- **Volume Mount**: `/checkpoints` → `training-checkpoints` volume
- **Secrets**: Uses environment-specific secrets

## Configuration Management

The service uses Pydantic settings (`agent/generation/utils/settings.py`) for type-safe configuration:

1. **Local Development**: Looks for `.env` files in `agent/generation/utils/`
2. **Modal Deployment**: Falls back to `.env` files mounted at container root (`/`)
3. **Environment-Specific**: Automatically loads `.env.dev`, `.env.prod`, etc.

This ensures consistent, type-validated configuration across different deployment contexts.

## Customization

To modify the service for your needs:

1. **Change Model Path**: Update `MODEL_NAME` in the appropriate `.env` file
2. **Adjust GPU Requirements**: Modify `GPU_CONFIG` and `N_GPU` in `.env` files
3. **Update Sampling Parameters**: Change defaults in the `serve()` function
4. **Modify Model Configuration**: Adjust parameters in the vLLM command

## Troubleshooting

- Ensure the Modal volume contains your model checkpoint
- Verify GPU availability for the specified configuration
- Check that all dependencies are properly installed in the image
- Monitor Modal logs for any initialization or inference errors
- Verify environment variables are loaded correctly by checking the dotenv loader output

## Dependencies

The service uses:
- vLLM 0.10.1.1
- PyTorch 2.7.1
- Transformers
- FastAPI
- Modal SDK
- pydantic-settings