# Longcut Refactoring Roadmap

## Migration Phases

| Phase | Description | Duration | Status |
|-------|-------------|----------|--------|
| **Phase 1** | Decouple AWS logic into service layer | 1-2 weeks | ✅ Complete |
| **Phase 2** | Replace AWS EC2 with Multicut VMs | 3-4 weeks | Next |
| **Phase 3** | Intermediate status storage in Ocean | 1-2 weeks | Future improvement |

**Note**: Event-driven status updates (originally Phase 2) will be skipped - going straight to Multicut migration. Ocean integration improvements can be done after Multicut is stable.

---

## Phase 1: AWS Service Layer (✅ Complete)

### Changes
- **New**: `longcut_config.py` - 7 env vars for AWS config
- **New**: `longcut_aws_service.py` - AWS operations (STS, SQS, DynamoDB)
- **Refactored**: `main.py:run_longcut_impl()` - 242 lines → 105 lines (56% reduction)

### Benefits
- Configurable via environment variables (no hardcoded resources)
- Testable (service layer can be mocked)
- Better logging (structured with run_id)
- Backward compatible (defaults unchanged)

### Configuration
```bash
# Optional overrides
LONGCUT_AWS_REGION=us-west-1
LONGCUT_SQS_QUEUE_URL=https://sqs.us-west-1.amazonaws.com/...
LONGCUT_DYNAMODB_TABLE=longcut-zweihander-ddb
LONGCUT_IAM_ROLE_ARN=arn:aws:iam::411731113094:role/...
LONGCUT_POLL_INTERVAL=10
LONGCUT_MAX_TIMEOUT=6000
LONGCUT_OUTPUT_DIR=/data/benchmark_runs
```

## Related Documentation

- [longcut_details.md](./longcut_details.md) - Original implementation details
- [workflow_longcut.md](../architecture/workflow_longcut.md) - End-to-end workflow
- [shortcut_details.md](./shortcut_details.md) - Comparison with shortcut approach

## Rollback Plan

If issues arise:

1. **Revert commits**: Git history preserved for easy rollback
2. **No schema changes**: Database and Ocean schemas unchanged
3. **No API changes**: External interfaces unchanged
4. **Same AWS resources**: No infrastructure changes

## Questions & Troubleshooting

### Q: How do I change the polling interval?

Set environment variable:
```bash
export LONGCUT_POLL_INTERVAL=5  # Poll every 5 seconds
```

### Q: How do I use a different AWS account?

Set all AWS resource environment variables:
```bash
export LONGCUT_SQS_QUEUE_URL="https://sqs.region.amazonaws.com/ACCOUNT_ID/queue.fifo"
export LONGCUT_DYNAMODB_TABLE="my-table"
export LONGCUT_IAM_ROLE_ARN="arn:aws:iam::ACCOUNT_ID:role/my-role"
```

### Q: How do I debug authentication issues?

Check logs for:
```
Authenticating with AWS using role arn:aws:iam::...
```

Common issues:
- `MODAL_IDENTITY_TOKEN` not set (should be automatic in Modal)
- IAM role doesn't trust Modal's OIDC provider
- Role permissions missing for SQS/DynamoDB

### Q: Tests are failing locally

Unit tests should work locally. Integration tests require:
- AWS credentials configured
- Access to test resources
- Mock instead with `@patch`

## Changelog

### 2025-10-23 - Phase 1 Complete

**Added**:
- `benchmarking/service/longcut_config.py` - Configuration management
- `benchmarking/service/longcut_aws_service.py` - AWS service layer
- `benchmarking/docs/task_running/longcut_refactoring.md` - This document

**Changed**:
- `benchmarking/service/main.py` - Refactored `run_longcut_impl` to use service

**Improved**:
- Structured logging with %s formatting
- Type hints and dataclasses
- Error handling with context
- Docstrings for all public methods

**No Breaking Changes**:
- Function signatures unchanged
- Return values unchanged
- AWS resources unchanged
- Ocean integration unchanged
