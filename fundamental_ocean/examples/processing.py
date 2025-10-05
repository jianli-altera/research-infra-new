"""
Complete Example: Query → Select → Process → Retrieve

This example shows the full workflow using both CLI and SDK.
"""

# =============================================================================
# CLI WORKFLOW
# =============================================================================

"""
Step 1: Query data to see what's available
"""
# ocean db executions -r 4f334e4a_longcut_20251002_043708 --min-score 8.0 --format table

"""
Step 2: Create a manifest from the query
"""
# ocean select executions \
#   --dataset high-score-excel \
#   -r 4f334e4a_longcut_20251002_043708 \
#   --min-score 8.0 \
#   --env excel \
#   --sample 100

# Output:
# 📦 Manifest Created Successfully!
#    URI: ocean://staging/high-score-excel/train/manifests/2025-10-05T12-30-00Z.jsonl
#    Dataset: high-score-excel
#    Split: train
#    Entries: 100
#    Run ID: 2025-10-05T12-30-00Z
#
# 💡 Next steps:
#    View details: ocean list manifest-details 2025-10-05T12-30-00Z --dataset high-score-excel
#    Process data: ocean process submit --manifest ocean://staging/high-score-excel/train/manifests/2025-10-05T12-30-00Z.jsonl --script <your_script.py>

"""
Step 3: Submit processing job
"""
# ocean process submit \
#   --manifest ocean://staging/high-score-excel/train/manifests/2025-10-05T12-30-00Z.jsonl \
#   --script fundamental_ocean/processing/scripts/example_processor.py

# Output:
# ✓ Job submitted: proc_20251005_123045_abc123
#   Status: submitted
#   Output: ocean://staging/high-score-excel/train/processed/proc_20251005_123045_abc123/
#   Modal function ID: fc-xyz123
#
# Check status: ocean process status proc_20251005_123045_abc123
# View logs: ocean process logs

"""
Step 4: Monitor job
"""
# ocean process status proc_20251005_123045_abc123
# ocean process logs proc_20251005_123045_abc123

"""
Step 5: Retrieve results
"""
# List files first
# ocean process retrieve proc_20251005_123045_abc123 --list

# Download results
# ocean process retrieve proc_20251005_123045_abc123
# ocean process retrieve proc_20251005_123045_abc123 --output ./my-results/


# =============================================================================
# SDK WORKFLOW (Programmatic)
# =============================================================================

"""
from fundamental_ocean import Ocean

# Initialize
with Ocean() as ocean:
    # Step 1: Query data
    executions = ocean.executions.query(
        benchmark_run_id="4f334e4a_longcut_20251002_043708",
        min_score=8.0,
        code_execution_environment="excel",
        limit=100
    )
    
    print(f"Found {len(executions)} executions")
    
    # Step 2: Create manifest (via CLI for now)
    # ocean select executions --dataset my-data -r 4f334e4a_longcut_20251002_043708 --min-score 8.0
    
    # Step 3: Submit processing job
    job = ocean.process.submit(
        manifest="ocean://staging/my-data/train/manifests/2025-10-05T12-30-00Z.jsonl",
        script="my_processor.py",
        packages=["pandas>=2.0.0"]
    )
    
    print(f"Job ID: {job['run_id']}")
    print(f"Status: {job['status']}")
    print(f"Output: {job['output_path']}")
    
    # Step 4: Check status
    status = ocean.process.status(job['run_id'])
    print(f"Job status: {status['status']}")
    
    # Step 5: Get output info
    output = ocean.process.output(job['run_id'])
    print(f"Results at: {output['output_uri']}")
    print(f"Download with: {output['download_command']}")
"""


# =============================================================================
# EXAMPLE PROCESSOR SCRIPT
# =============================================================================

"""
# example_processor.py

def process(dataset, output_path):
    '''
    Process function that receives data and writes results.
    
    Args:
        dataset: List of dicts with execution/task/verification data
        output_path: Local directory path to write results
    
    Returns:
        Dict with processing summary
    '''
    import json
    from pathlib import Path
    
    output_dir = Path(output_path)
    
    # Process each item
    results = []
    for i, item in enumerate(dataset):
        # Your processing logic here
        result = {
            "trace_id": item.get("trace_id"),
            "task_id": item.get("task_id"),
            "score": item.get("avg_verification_score"),
            "processed": True
        }
        results.append(result)
    
    # Write results
    output_file = output_dir / "results.json"
    with open(output_file, "w") as f:
        json.dump(results, f, indent=2)
    
    # Return summary
    return {
        "processed_count": len(results),
        "output_file": str(output_file)
    }
"""
