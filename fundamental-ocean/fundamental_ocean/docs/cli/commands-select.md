# List both manifests
ocean list manifests --dataset multi-agent
```

## Manifest Inspection

After creating a manifest, inspect it:

```bash
# View manifest details
ocean list manifest-details run_20241021_120000 --dataset training-data

# List all manifests for dataset
ocean list manifests --dataset training-data

# Download and inspect locally
gsutil cp gs://fundamental-ocean/staging/training-data/train/manifests/run_20241021_120000.jsonl .
cat run_20241021_120000.jsonl | jq '.'
```

**See Also**: [List Commands](./commands-list.md)

### No Results Found

```bash
$ ocean select executions --dataset test --min-score 10.0
❌ No results found matching criteria
```

### Missing Required Option

```bash
$ ocean select executions --min-score 9.5
❌ Error: --dataset is required
```

### Invalid Filter

```bash
$ ocean select executions --dataset test --filter "INVALID SQL"
❌ Error: Invalid filter expression: syntax error at or near "INVALID"
```

### 1. Use Descriptive Dataset Names

```bash
# Good
ocean select executions --dataset longcut_spreadjs_v1
ocean select executions --dataset sft_high_quality_20241021

# Avoid
ocean select executions --dataset data
ocean select executions --dataset temp
```

### 2. Always Use Seeds for Reproducibility

```bash
# Reproducible
ocean select executions \
  --dataset training \
  --sample 5000 \
  --seed 42

# Non-reproducible
ocean select executions \
  --dataset training \
  --sample 5000
```

### 3. Version Your Datasets

```bash
# Use custom run IDs for versions
ocean select executions \
  --dataset training \
  --min-score 9.5 \
  --out-run-id v1_0_0

# Next version with different criteria
ocean select executions \
  --dataset training \
  --min-score 9.8 \
  --out-run-id v1_1_0
```

### 4. Preview Before Creating Manifest

```bash
# Query first to check count
ocean db count --min-score 9.5 --agent longcut

# Preview results
ocean db executions --min-score 9.5 --agent longcut --limit 10

# Then create manifest
ocean select executions \
  --dataset training \
  --min-score 9.5 \
  --agent longcut
```

### 5. Use Appropriate Splits

```bash
# Training data
ocean select executions --dataset model-data --split train --sample 8000

# Validation data (different seed!)
ocean select executions --dataset model-data --split val --sample 1000 --seed 999

# Test data (different seed!)
ocean select executions --dataset model-data --split test --sample 1000 --seed 777
```

## Related Commands

- **[ocean db](./commands-db.md)** - Query data before selection
- **[ocean list](./commands-list.md)** - Inspect created manifests
- **[ocean process](./commands-process.md)** - Process manifest data

## SDK Integration

All select commands use the Ocean SDK:

**Implementation**: [commands_select.py:41](../../cli/commands_select.py#L41)

```python
with Ocean(profile=profile, config_path=config) as ocean:
    manifest_uri = ocean.manifests.from_executions(
        dataset=dataset,
        min_score=min_score,
        # ... other parameters
    )
```

**See Also**:
- [ManifestInterface](../processing/api-reference.md#manifestinterface) - SDK manifest operations
- [Manifest System](../processing/architecture.md#manifest-system) - Architecture details
- [Processing Module](../processing/README.md) - Full processing workflow
