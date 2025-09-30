"""Modal-based processing for Ocean.

This module handles submitting and managing processing jobs on Modal.
"""

import os
import json
import tempfile
from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime
import uuid

from fundamental_ocean.processing.manifest import Manifest
from fundamental_ocean.ocean.core.config import OceanConfig


class ModalProcessor:
    """Handles processing jobs on Modal."""

    def __init__(self, config: OceanConfig, profile: Optional[str] = None):
        """Initialize processor with configuration.

        Args:
            config: Ocean configuration
            profile: Profile name to use
        """
        self.config = config
        self.profile_config = config.get_profile(profile)

    def submit(
        self,
        manifest: Manifest,
        script: str,
        output_path: str,
        input_schema: Optional[str] = None,
        output_schema: Optional[str] = None,
        resources: Optional[Dict[str, Any]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        env_from: Optional[str] = None,
        freeform: bool = False,
    ) -> Dict[str, Any]:
        """Submit a processing job to Modal.

        Args:
            manifest: Manifest of input data
            script: Path to processing script
            output_path: Output path (ocean:// URI)
            input_schema: Optional input schema file
            output_schema: Optional output schema (for schema-based transforms)
            resources: Resource requirements (cpu, mem, gpu)
            env_vars: Environment variables
            env_from: File to load env vars from
            freeform: If True, script handles all I/O (no schema transform)

        Returns:
            Job submission details including run_id
        """
        # Generate run ID
        run_id = f"proc_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}Z_{uuid.uuid4().hex[:8]}"

        # Prepare job configuration
        job_config = {
            "run_id": run_id,
            "manifest": {
                "run_id": manifest.run_id,
                "entry_count": len(manifest),
                "dataset": manifest.dataset,
                "split": manifest.split,
            },
            "script": script,
            "output_path": output_path,
            "input_schema": input_schema,
            "output_schema": output_schema,
            "resources": resources or {"cpu": 4, "mem": "8g", "gpu": 0},
            "env_vars": env_vars or {},
            "freeform": freeform,
            "submitted_at": datetime.now().isoformat(),
        }

        # Load environment variables from file if specified
        if env_from:
            env_path = Path(env_from)
            if env_path.exists():
                with open(env_path) as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            key, value = line.split("=", 1)
                            job_config["env_vars"][key.strip()] = value.strip()

        # Create Modal function code
        modal_code = self._generate_modal_code(
            job_config=job_config,
            manifest=manifest,
            script_path=script,
            freeform=freeform,
        )

        # Write Modal function to temporary file
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write(modal_code)
            modal_file = f.name

        try:
            # Submit to Modal (would use Modal SDK in production)
            # For now, just simulate submission
            print(f"🚀 Submitting job {run_id} to Modal...")
            print(f"   Script: {script}")
            print(f"   Input: {len(manifest)} entries from manifest {manifest.run_id}")
            print(f"   Output: {output_path}")
            print(f"   Resources: {job_config['resources']}")

            # In production, would use modal.Function.spawn() here
            # For now, return mock result
            result = {
                "run_id": run_id,
                "status": "submitted",
                "modal_function_id": f"ocean-proc-{run_id}",
                "submitted_at": job_config["submitted_at"],
                "job_config": job_config,
            }

            return result

        finally:
            # Clean up temporary file
            if os.path.exists(modal_file):
                os.unlink(modal_file)

    def _generate_modal_code(
        self,
        job_config: Dict[str, Any],
        manifest: Manifest,
        script_path: str,
        freeform: bool,
    ) -> str:
        """Generate Modal function code for processing.

        Args:
            job_config: Job configuration
            manifest: Input manifest
            script_path: Path to user script
            freeform: Whether script handles all I/O

        Returns:
            Python code for Modal function
        """
        # Read the user script
        with open(script_path) as f:
            user_script = f.read()

        # Generate Modal function
        if freeform:
            # Freeform mode - script handles everything
            modal_template = '''
import modal
import json
import os
from pathlib import Path

# Modal app
app = modal.App("ocean-processing-{run_id}")

# Define image with dependencies
image = modal.Image.debian_slim().pip_install(
    "pandas", "pyarrow", "polars", "numpy", "fsspec", "s3fs", "gcsfs"
)

# Define volume for caching
volume = modal.Volume.from_name("ocean-cache", create_if_missing=True)

@app.function(
    image=image,
    volumes={{"/cache": volume}},
    cpu={cpu},
    memory={memory},
    gpu={gpu},
    timeout=3600,
    env={env_vars}
)
def process_data():
    """Run user processing script."""
    
    # Set up environment
    os.environ["OCEAN_MANIFEST_PATH"] = "/tmp/manifest.jsonl"
    os.environ["OCEAN_OUTPUT_PATH"] = "{output_path}"
    os.environ["OCEAN_RUN_ID"] = "{run_id}"
    
    # Write manifest to file
    manifest_data = {manifest_json}
    with open("/tmp/manifest.jsonl", "w") as f:
        # Write metadata
        f.write(json.dumps({{
            "run_id": manifest_data["run_id"],
            "created_at": manifest_data["created_at"],
            "entry_count": len(manifest_data["entries"])
        }}) + "\\n")
        # Write entries
        for entry in manifest_data["entries"]:
            f.write(json.dumps(entry) + "\\n")
    
    # User script (freeform mode)
{user_script_indented}
    
    print("✅ Processing complete")

if __name__ == "__main__":
    with app.run():
        process_data.remote()
'''
        else:
            # Schema-based transform mode
            modal_template = '''
import modal
import json
import os
import pandas as pd
import pyarrow.parquet as pq
from pathlib import Path

# Modal app  
app = modal.App("ocean-processing-{run_id}")

# Define image with dependencies
image = modal.Image.debian_slim().pip_install(
    "pandas", "pyarrow", "polars", "numpy", "fsspec", "s3fs", "gcsfs", "pydantic"
)

# Define volume for caching
volume = modal.Volume.from_name("ocean-cache", create_if_missing=True)

@app.function(
    image=image,
    volumes={{"/cache": volume}},
    cpu={cpu},
    memory={memory},
    gpu={gpu},
    timeout=3600,
    env={env_vars}
)
def process_data():
    """Run schema-based transform."""
    
    # Load manifest
    manifest_data = {manifest_json}
    
    # Process each entry
    results = []
    for entry in manifest_data["entries"]:
        # Load data from entry URI
        # In production, would use fsspec to read from ocean:// URIs
        print(f"Processing {{entry['uri']}}...")
        
        # Apply user transform function
        result = transform_entry(entry)
        if result:
            results.append(result)
    
    # Write results to output path
    output_path = "{output_path}"
    print(f"Writing {{len(results)}} results to {{output_path}}")
    
    # Convert to DataFrame and save as Parquet
    df = pd.DataFrame(results)
    
    # In production, would use fsspec to write to ocean:// URIs
    # For now, just print summary
    print(f"✅ Processed {{len(results)}} records")
    print(f"Columns: {{list(df.columns)}}")
    print(f"Sample:\\n{{df.head()}}")

# User transform function
def transform_entry(entry):
    """Transform a single entry."""
{user_script_indented}

if __name__ == "__main__":
    with app.run():
        process_data.remote()
'''

        # Format the template
        resources = job_config["resources"]

        # Parse resources
        cpu = resources.get("cpu", 4)
        memory = resources.get("mem", "8g")
        if isinstance(memory, str) and memory.endswith("g"):
            memory = int(memory[:-1]) * 1024  # Convert GB to MB
        gpu = resources.get("gpu", 0)

        # Indent user script
        user_script_lines = user_script.split("\n")
        user_script_indented = "\n".join("    " + line for line in user_script_lines)

        # Serialize manifest
        manifest_dict = {
            "run_id": manifest.run_id,
            "created_at": manifest.created_at.isoformat(),
            "entries": [
                {"uri": e.uri, "sha256": e.sha256, "bytes": e.bytes, "meta": e.meta}
                for e in manifest.entries
            ],
        }

        modal_code = modal_template.format(
            run_id=job_config["run_id"],
            cpu=cpu,
            memory=memory,
            gpu=gpu,
            env_vars=json.dumps(job_config["env_vars"]),
            output_path=job_config["output_path"],
            manifest_json=json.dumps(manifest_dict),
            user_script_indented=user_script_indented,
        )

        return modal_code

    def logs(self, run_id: str) -> str:
        """Get logs for a processing run.

        Args:
            run_id: Processing run ID

        Returns:
            Log output
        """
        # In production, would fetch from Modal
        return f"[Mock logs for {run_id}]\nProcessing in progress..."

    def list_runs(self, limit: int = 20) -> List[Dict[str, Any]]:
        """List recent processing runs.

        Args:
            limit: Maximum number of runs to return

        Returns:
            List of run details
        """
        # In production, would query Modal or database
        return [
            {
                "run_id": "proc_2025-01-01_00-00-00Z_mock",
                "status": "completed",
                "submitted_at": "2025-01-01T00:00:00Z",
                "completed_at": "2025-01-01T00:05:00Z",
            }
        ]
