import modal
import os
import subprocess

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
        "modal",
    )
)
# Define GPU requirements
gpu_config = "A100-40GB"  # Adjust based on model size

consolidate_checkpoint = modal.Function.from_name("checkpoint-consolidation", "consolidate_checkpoint")

@app.cls(
    image=vllm_image,
    gpu=gpu_config,
    secrets=[modal.Secret.from_name("hf_secrets")],  # If needed
    scaledown_window=300,  # Keep warm for 5 minutes
    volumes={
        "/checkpoints": modal.Volume.from_name("training-checkpoints")
    }
)
class VLLMInference:
    model_name: str = modal.parameter(default="Qwen2.5-Coder-14B-Instruct_bs512_len22000_ep8_leader_train_multiturn_mapper1_roshni_1b5f6b81-cbbf-495e-8041-ff1ec9b2bcb3_attlocal_net")
    
    @modal.enter()
    def setup(self):
        from vllm import LLM, SamplingParams

        # Ensure path starts with /checkpoints
        if not self.model_name.startswith("/checkpoints/"):
            self.model_name = f"/checkpoints/{self.model_name}"
        print(f"Model name: {self.model_name}")

        model_path = self.load_model()
        if model_path is None:
            raise RuntimeError("Failed to load model - no valid checkpoint found")
        
        print("Starting to load model from path: ", model_path)
        self.llm = LLM(
            model=model_path,
            tensor_parallel_size=1,  # Adjust for multi-GPU
            dtype="float16",  # or "bfloat16" for newer GPUs
            max_model_len=2048,  # Adjust based on your needs
        )
        
        self.sampling_params = SamplingParams(
            temperature=0.7,
            top_p=0.9,
            max_tokens=512,
        )
    
    def load_model(self):
        # Check if there is a config.json file in the directory model_name. If so, return right away.
        config_path = os.path.join(self.model_name, "config.json")
        if os.path.exists(config_path):
            return self.model_name
        
        # Look for a file called "latest_checkpointed_iteration.txt"
        latest_checkpoint_file = os.path.join(self.model_name, "latest_checkpointed_iteration.txt")
        if not os.path.exists(latest_checkpoint_file):
            print("Error: No model checkpoints are found - latest_checkpointed_iteration.txt not found")
            return None
        
        # Read the latest checkpoint number
        try:
            with open(latest_checkpoint_file, 'r') as f:
                latest_checkpoint = f.read().strip()
        except Exception as e:
            print(f"Error reading latest checkpoint file: {e}")
            return None

        print(f"Using latest checkpoint: {latest_checkpoint}")

        # Look for a directory called "global_step_<number>_consolidated"
        consolidated_dir = os.path.join(self.model_name, f"global_step_{latest_checkpoint}_consolidated")
        consolidated_config_path = os.path.join(consolidated_dir, "config.json")
        
        if os.path.exists(consolidated_config_path):
            return consolidated_dir
        
        # Look for a directory called "global_step_<number>"
        checkpoint_dir = os.path.join(self.model_name, f"global_step_{latest_checkpoint}")

        try:
            print(f"Starting consolidation for checkpoint: {checkpoint_dir}")
            result = consolidate_checkpoint.remote(checkpoint_path=checkpoint_dir)
            if result:
                print("Consolidation completed successfully")
                
                # Check if consolidated directory was created
                if os.path.exists(consolidated_config_path):
                    return consolidated_dir
                else:
                    print("Error: Consolidation completed but consolidated directory not found")
                    return None
            else:
                print("Error: Consolidation failed")
                return None
                
        except subprocess.CalledProcessError as e:
            print(f"Error running consolidation command: {e}")
            print(f"stdout: {e.stdout}")
            print(f"stderr: {e.stderr}")
            return None
        except Exception as e:
            print(f"Unexpected error during consolidation: {e}")
            return None
        
        # No valid checkpoint found
        print("Error: No model checkpoints are found")
        return None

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