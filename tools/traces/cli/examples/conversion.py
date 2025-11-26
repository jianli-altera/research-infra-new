# this is an example of how to use the conversion tool, use Modal to convert production langsmith traces to conversation parquet files

from datetime import datetime

import pytz

# Set up date range
tz = pytz.timezone("America/Los_Angeles")
start = tz.localize(datetime(2025, 11, 10, 0, 0, 0))
end = tz.localize(datetime(2025, 11, 11, 0, 0, 0))  # Up to but not including 11/25

print(f"Running extraction for: {start.date()} to {end.date()}")
print(f"Date range in PST: {start} to {end}")

from tools.traces.modal.orchestrator import run_extraction

results = run_extraction(
    project_name="longcut-web",
    start_date=start,
    end_date=end,
    min_turns=1,
    only_successful=False,
    force=False,  # Skip already completed hours
    max_workers=100,
    dry_run=False,
)

print()
print("=" * 80)
print("FINAL RESULTS")
print("=" * 80)
print(f"Status: {results['status']}")
print(f"Total hour partitions: {results['total_hours']}")
print(f"Processed hours: {results['processed_hours']}")
print(f"Failed hours: {results['failed_hours']}")
print(f"Total conversations: {results['total_conversations']:,}")
print(f"Total turns: {results['total_turns']:,}")
if results.get("total_tokens", 0) > 0:
    print(f"Total tokens: {results['total_tokens']:,}")
if results.get("total_cost", 0) > 0:
    print(f"Total cost: \${results['total_cost']:.2f}")
