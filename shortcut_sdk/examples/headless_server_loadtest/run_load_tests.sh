#!/bin/bash
# Run load tests with increasing concurrency from 1 to 60 sessions
# and save results for analysis

set -e

INPUT_FILE="data/execute_code_traces.json"
BASE_URL="https://shortcut-headless.fly.dev"
SESSION_START_DELAY=0.5
EXECUTION_DELAY=0.5
BETWEEN_TEST_DELAY=5.0
OUTPUT_DIR="load_test_results"

# Create output directory
mkdir -p "$OUTPUT_DIR"

echo "Starting load tests with concurrency levels: 1, 2, 5, 10, 20, 50, 100"
echo "Results will be saved to $OUTPUT_DIR/"
echo ""

# Run tests for specific concurrency levels
for i in 1 2 4 8 16 32 64 100; do
    echo "================================================"
    echo "Running test with $i concurrent session(s)..."
    echo "================================================"

    uv run load_test_execute_code.py \
        --input "$INPUT_FILE" \
        --base-url "$BASE_URL" \
        --concurrent-sessions $i \
        --session-start-delay $SESSION_START_DELAY \
        --execution-delay $EXECUTION_DELAY \
        --output "$OUTPUT_DIR/results_${i}_sessions.json"

    echo ""
    echo "✓ Completed test with $i sessions"
    echo ""

    # Small delay between tests to avoid overwhelming the server
    sleep $BETWEEN_TEST_DELAY
done

echo "================================================"
echo "All load tests completed!"
echo "Results saved to $OUTPUT_DIR/"
echo ""
echo "Run the analysis script to generate report:"
echo "  python3 analyze_load_test_results.py --input-dir $OUTPUT_DIR"
