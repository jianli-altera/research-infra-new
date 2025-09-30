import modal

# Define the Modal app
app = modal.App("vllm-inference")

# Create a custom image with vLLM and dependencies
vllm_image = (
    modal.Image.debian_slim(python_version="3.10")
    .pip_install(
        "vllm==0.5.3",  # or latest version
        "torch==2.3.1",
        "transformers",
        "accelerate",
        "ray",
        "fastapi[standard]",
    )
)
# Define GPU requirements
gpu_config = "A100-40GB"  # Adjust based on model size

@app.cls(
    image=vllm_image,
    gpu=gpu_config,
    secrets=[modal.Secret.from_name("hf_secrets")],  # If needed
    scaledown_window=300,  # Keep warm for 5 minutes
    volumes={
        "/models": modal.Volume.from_name("roshni-checkpoints")
    }
)
class VLLMInference:
    model_name: str = modal.parameter(default="/models/global_step_400")
    
    @modal.enter()
    def setup(self):
        from vllm import LLM, SamplingParams
        
        self.llm = LLM(
            model=self.model_name,
            tensor_parallel_size=1,  # Adjust for multi-GPU
            dtype="float16",  # or "bfloat16" for newer GPUs
            max_model_len=2048,  # Adjust based on your needs
        )
        
        self.sampling_params = SamplingParams(
            temperature=0.7,
            top_p=0.9,
            max_tokens=512,
        )
    
    @modal.method()
    def generate(self, prompt: str, **kwargs):
        from vllm import SamplingParams
        
        # Override default sampling params if provided
        sampling_params = SamplingParams(
            temperature=kwargs.get("temperature", self.sampling_params.temperature),
            top_p=kwargs.get("top_p", self.sampling_params.top_p),
            max_tokens=kwargs.get("max_tokens", self.sampling_params.max_tokens),
        )
        
        outputs = self.llm.generate([prompt], sampling_params)
        return outputs[0].outputs[0].text
    
    @modal.method()
    def batch_generate(self, prompts: list, **kwargs):
        from vllm import SamplingParams
        
        sampling_params = SamplingParams(
            temperature=kwargs.get("temperature", this.sampling_params.temperature),
            top_p=kwargs.get("top_p", this.sampling_params.top_p),
            max_tokens=kwargs.get("max_tokens", this.sampling_params.max_tokens),
        )
        
        outputs = self.llm.generate(prompts, sampling_params)
        return [output.outputs[0].text for output in outputs]

# Create an HTTP endpoint
@app.function(image=vllm_image, gpu=gpu_config)
@modal.fastapi_endpoint(method="POST")
def inference_endpoint(request: dict):
    prompt = request.get("prompt", "")
    temperature = request.get("temperature", model.sampling_params.temperature)
    top_p = request.get("top_p", model.sampling_params.top_p)
    max_tokens = request.get("max_tokens", model.sampling_params.max_tokens)
    
    model = VLLMInference()
    response = model.generate.remote(
        prompt, 
        temperature=temperature,
        top_p=top_p,
        max_tokens=max_tokens
    )
    
    return {"generated_text": response}

# CLI interface for testing
@app.local_entrypoint()
def main(prompt: str = modal.parameter(default="Hello, how are you?")):
    model = VLLMInference()
    response = model.generate.remote(prompt)
    print(f"Prompt: {prompt}")
    print(f"Response: {response}")