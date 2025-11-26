#!/usr/bin/env python3
"""
Analyze the structure of exported LangSmith traces to understand the data format.
"""

import json

import pandas as pd

# Load sample trace
df = pd.read_parquet("/tmp/sample_trace.parquet")

print("=" * 80)
print("TRACE STRUCTURE ANALYSIS")
print("=" * 80)

print(f"\nTotal runs in sample: {len(df)}")
print(f"Unique traces: {df['trace_id'].nunique()}")

print("\n" + "=" * 80)
print("COLUMNS")
print("=" * 80)
for col in df.columns:
    print(f"  - {col} ({df[col].dtype})")

print("\n" + "=" * 80)
print("RUN TYPES")
print("=" * 80)
print(df["run_type"].value_counts())

print("\n" + "=" * 80)
print("SAMPLE RUN (First LLM call)")
print("=" * 80)

# Find first LLM call
llm_runs = df[df["run_type"] == "llm"]
if len(llm_runs) > 0:
    sample = llm_runs.iloc[0]

    print(f"\nRun ID: {sample['id']}")
    print(f"Name: {sample['name']}")
    print(f"Run Type: {sample['run_type']}")
    print(f"Status: {sample.get('status', 'N/A')}")

    print("\n--- INPUTS ---")
    if isinstance(sample["inputs"], dict):
        print(json.dumps(sample["inputs"], indent=2)[:1000])
    else:
        print(str(sample["inputs"])[:1000])

    print("\n--- OUTPUTS ---")
    if isinstance(sample["outputs"], dict):
        print(json.dumps(sample["outputs"], indent=2)[:1000])
    else:
        print(str(sample["outputs"])[:1000])

    print("\n--- METADATA ---")
    if isinstance(sample.get("extra", {}), dict):
        extra = sample.get("extra", {})
        if extra:
            print(json.dumps(extra, indent=2)[:500])

    # Check for other potential fields
    print("\n--- ALL FIELDS ---")
    for key in sample.index:
        value = sample[key]
        if key not in ["inputs", "outputs", "extra", "metadata"]:
            if pd.notna(value) and str(value).strip():
                print(f"{key}: {str(value)[:100]}")

print("\n" + "=" * 80)
print("INPUT/OUTPUT STRUCTURE ANALYSIS")
print("=" * 80)

# Analyze inputs structure
print("\nInput field types:")
for idx, row in df.head(10).iterrows():
    inp = row["inputs"]
    print(f"  {row['run_type']}: {type(inp).__name__}", end="")
    if isinstance(inp, dict):
        print(f" - keys: {list(inp.keys())[:5]}")
    else:
        print()

print("\nOutput field types:")
for idx, row in df.head(10).iterrows():
    out = row["outputs"]
    print(f"  {row['run_type']}: {type(out).__name__}", end="")
    if isinstance(out, dict):
        print(f" - keys: {list(out.keys())[:5]}")
    else:
        print()

# Check for message format
print("\n" + "=" * 80)
print("CHECKING FOR MESSAGE FORMAT (OpenAI/Anthropic style)")
print("=" * 80)

for idx, row in llm_runs.head(5).iterrows():
    inp = row["inputs"]
    out = row["outputs"]

    print(f"\n--- Run {idx} ({row['name']}) ---")

    # Check inputs
    if isinstance(inp, dict):
        if "messages" in inp:
            print("✅ Has 'messages' in inputs")
            msgs = inp["messages"]
            if isinstance(msgs, list) and len(msgs) > 0:
                print(f"   First message type: {type(msgs[0])}")
                if isinstance(msgs[0], dict):
                    print(f"   First message keys: {list(msgs[0].keys())}")
        elif "prompts" in inp or "prompt" in inp:
            print("✅ Has 'prompt/prompts' in inputs")

        # Show all input keys
        print(f"   Input keys: {list(inp.keys())}")

    # Check outputs
    if isinstance(out, dict):
        if "generations" in out:
            print("✅ Has 'generations' in outputs")
        elif "content" in out or "text" in out:
            print("✅ Has 'content/text' in outputs")

        # Show all output keys
        print(f"   Output keys: {list(out.keys())}")

print("\n" + "=" * 80)
print("DONE")
print("=" * 80)
