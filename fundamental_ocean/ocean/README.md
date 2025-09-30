# Ocean Architecture

## Overview

Ocean is structured to separate concerns between the CLI interface and core processing functionality:

```
fundamental_ocean/
├── cli/                        # Existing query CLI (ocean db commands)
│   ├── query_cli.py           # Database query functionality
│   ├── main.py                # CLI entry point
│   └── helpers/               # Query helpers
│
├── processing/                 # Core processing functionality
│   ├── manifest.py            # Manifest creation and management
│   ├── selector.py            # Data selection from database
│   ├── modal_processor.py     # Modal job submission
│   └── scripts/               # Processing scripts
│       └── final_sft_data_generator.py
│
└── ocean/                     # Ocean CLI wrapper
    ├── core/                  # Core Ocean classes
    │   ├── config.py         # TOML configuration
    │   └── ocean.py          # Main Ocean class
    └── cli/                  # Ocean CLI commands
        └── main.py           # CLI entry point

examples/
└── process_sft_data.py       # Example processing script
```

## Design Principles

1. **Full Import Paths**: All imports use full paths (e.g., `from fundamental_ocean.processing.manifest import Manifest`)
2. **Empty `__init__.py`**: Most `__init__.py` files are kept empty (except existing CLI for compatibility)
3. **Separation of Concerns**: 
   - CLI code lives in `ocean/`
   - Processing implementation lives in `processing/`
   - Existing query functionality remains in `cli/`

## Usage

### Command Line Interface

```bash
# Using the Ocean CLI
python ocean_cli.py --help

# Database queries (existing functionality)
python ocean_cli.py db executions --filter "AVG(vr.score) > 8" --limit 10

# Create manifest for processing
python ocean_cli.py select executions \
    --filter "AVG(vr.score) > 8" \
    --sample 1000 \
    --dataset myproject \
    --out manifest.jsonl

# Submit processing job
python ocean_cli.py process submit \
    --manifest manifest.jsonl \
    --script examples/process_sft_data.py \
    --out ocean://staging/myproject/train/parquet/ \
    --freeform
```

### Python API

```python
from fundamental_ocean.ocean.core.ocean import Ocean
from fundamental_ocean.processing.manifest import Manifest

# Initialize Ocean
ocean = Ocean()

# Select data and create manifest
manifest = ocean.select.select_executions(
    filter="AVG(vr.score) > 8",
    sample=1000,
    dataset="myproject",
    split="train"
)

# Save manifest
manifest.save("manifest.jsonl")

# Submit processing job (when implemented)
from fundamental_ocean.processing.modal_processor import ModalProcessor
processor = ModalProcessor(ocean.config)
result = processor.submit(
    manifest=manifest,
    script="process_sft_data.py",
    output_path="ocean://staging/myproject/train/parquet/",
    freeform=True
)
```

## Configuration

Ocean uses TOML configuration files (default: `~/.ocean/config.toml`):

```toml
[profile.prod]
store.scheme = "gcs"
store.bucket = "ml-lake"
store.root = "/"

[profile.prod.templates]
curated = "{root}/curated/{version}/{project}/{split}/{format}/"
staging = "{root}/staging/{project}/{split}/{format}/"
manifests = "{root}/staging/{project}/{split}/manifests/"

[profile.prod.registry]
dsn = "postgresql://user:pass@host:5432/ocean"
```

## Next Steps

1. Implement validation framework in `processing/validation.py`
2. Create publishing system in `processing/publishing.py`
3. Build registry system for dataset versioning
4. Add actual Modal integration (currently mocked)
5. Implement fsspec-based file I/O for ocean:// URIs
