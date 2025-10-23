### Modal App Not Found

```bash
$ ocean process logs ap-nonexistent
❌ Failed to fetch logs: Modal app not found

💡 Tips:
  - Check if the Modal app ID is correct
  - Run 'modal app list' to see all apps
  - Ephemeral apps may have already terminated
```

### Retrieve Failed

```bash
$ ocean process retrieve proc_nonexistent --dataset training-data
❌ Error: Output directory not found

💡 Tips:
  - Verify run ID is correct
  - Check job completed successfully with: ocean process list
  - Ensure dataset and split are correct
```

## Performance & Limits

### Modal Configuration

**Implementation**: [modal_processor.py:36-181](../../processing/modal_processor.py#L36-L181)

- **Timeout**: 4 hours maximum
- **Memory**: 2 GB per container
- **CPU**: 1 vCPU per container
- **Concurrency**: Automatic scaling
- **Ephemeral**: Apps are temporary, deleted after completion

## Related Commands

- **[ocean select](./commands-select.md)** - Create manifests for processing
- **[ocean list](./commands-list.md)** - Inspect manifests before processing
- **[ocean db](./commands-db.md)** - Query source data

## SDK Integration

All process commands use the Ocean SDK:

**Implementation**: [commands_process.py:30](../../cli/commands_process.py#L30)

```python
with Ocean(profile=profile, config_path=config) as ocean:
    job = ocean.process.submit(
        manifest=manifest,
        script=script,
        packages=packages
    )
```

**See Also**:
- [ProcessInterface](../processing/api-reference.md#processinterface) - SDK processing operations
- [Processing Architecture](../processing/architecture.md) - System design
- [Processing Module](../processing/README.md) - Full documentation
