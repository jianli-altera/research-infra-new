#!/bin/bash

# Check required environment variables
if [ -z "$MODAL_ENV" ]; then
    echo "Error: MODAL_ENV environment variable is required"
    exit 1
fi

if [ -z "$SHORTCUT_RUNNER_APP_NAME" ]; then
    echo "Error: SHORTCUT_RUNNER_APP_NAME environment variable is required" 
    exit 1
fi

if [ -z "$VERIFICATION_APP_NAME" ]; then
    echo "Error: VERIFICATION_APP_NAME environment variable is required"
    exit 1
fi
BASE_QUEUE_NAME="runner-q"

echo "Tearing down Modal resources in environment: $MODAL_ENV"
echo "================================================"

# Stop the benchmark service app
echo "Stopping benchmark API: $SHORTCUT_RUNNER_APP_NAME..."
if modal app stop --env "$MODAL_ENV" "$SHORTCUT_RUNNER_APP_NAME"; then
    echo "✓ Successfully stopped $SHORTCUT_RUNNER_APP_NAME"
else
    echo "⚠ Warning: Failed to stop $SHORTCUT_RUNNER_APP_NAME (may not exist or already stopped)"
fi

# Stop the verification service app
echo "Stopping verification API: $VERIFICATION_APP_NAME..."
if modal app stop --env "$MODAL_ENV" "$VERIFICATION_APP_NAME"; then
    echo "✓ Successfully stopped $VERIFICATION_APP_NAME"
else
    echo "⚠ Warning: Failed to stop $VERIFICATION_APP_NAME (may not exist or already stopped)"
fi

# Clean up playwright queues associated with this deployment
echo "Cleaning up playwright queues for $SHORTCUT_RUNNER_APP_NAME..."
queue_pattern="${BASE_QUEUE_NAME}-${SHORTCUT_RUNNER_APP_NAME}"

# List all queues and filter for ones matching our app name
queue_list=$(modal queue list --env "$MODAL_ENV" --json 2>/dev/null || echo "[]")

if command -v jq &> /dev/null; then
    # If jq is available, use it to parse JSON
    matching_queues=$(echo "$queue_list" | jq -r ".[] | select(.Name | contains(\"$queue_pattern\")) | .Name" 2>/dev/null)
else
    # Fallback: use grep to find queue names (less reliable but works without jq)
    matching_queues=$(echo "$queue_list" | grep -o "\"Name\":[[:space:]]*\"[^\"]*$queue_pattern[^\"]*\"" | grep -o "\"$queue_pattern[^\"]*\"" | tr -d '"' || echo "")
fi

if [ -z "$matching_queues" ]; then
    echo "ℹ No playwright queues found for $SHORTCUT_RUNNER_APP_NAME"
else
    echo "$matching_queues" | while IFS= read -r queue_name; do
        if [ -n "$queue_name" ]; then
            echo "Deleting queue: $queue_name..."
            if modal queue delete --yes --allow-missing --env "$MODAL_ENV" "$queue_name" 2>/dev/null; then
                echo "✓ Successfully deleted queue: $queue_name"
            else
                echo "⚠ Warning: Failed to delete queue $queue_name (may not exist or already deleted)"
            fi
        fi
    done
fi

echo "================================================"
echo "✓ Teardown complete"
