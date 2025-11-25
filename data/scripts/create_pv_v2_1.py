"""
Create pv_v2_1 dataset: curated subset of 70 tasks from pv_v2.

Selection criteria:
- Target: ~70 tasks total
- Distribution: 20% easy (>0.7), 60% medium (0.3-0.7), 20% hard (<0.3)
- Emphasis on medium difficulty tasks
- SMB relevance crucial
- Human review ("Done" status) = strong quality signal
- Low variance preferred (std < 0.15)
- ~10% PDF tasks (~7 tasks)
"""

import shutil
from pathlib import Path

import pandas as pd

# Load data
v2_staging_csv = Path("scripts/v2_vs_staging_accuracy.csv")
status_csv = Path("data/generated/status.csv")

df = pd.read_csv(v2_staging_csv)
status_df = pd.read_csv(status_csv)

# Clean status task names for matching
status_df["task_clean"] = status_df["task"].str.replace("v2_", "", regex=False).str.lower()

# Calculate variance across v2 runs
df["v2_variance"] = df[["v2_accuracy_run1", "v2_accuracy_run2", "v2_accuracy_run3"]].std(axis=1)

# Merge with status
df = df.merge(
    status_df[["task_clean", "Status and comments"]],
    left_on="task",
    right_on="task_clean",
    how="left",
)
df.rename(columns={"Status and comments": "status_full"}, inplace=True)
df.drop(columns=["task_clean"], inplace=True)


# Categorize SMB relevance based on task name patterns
def categorize_smb_relevance(task_name):
    """Categorize tasks by SMB relevance."""
    task_lower = task_name.lower()

    # High SMB relevance
    if any(
        x in task_lower
        for x in [
            "projection",
            "forecast",
            "3_statement",
            "simple",
            "cohort",
            "customer",
            "revenue",
            "workcap",
            "cashflow",
            "breakeven",
            "ebitda",
        ]
    ):
        return "high"

    # Medium SMB relevance
    if any(
        x in task_lower
        for x in [
            "valuation",
            "dcf",
            "real_estate",
            "cre_",
            "financial_model",
            "extracting_historicals",
            "pdf_historicals",
            "balance_sheet",
            "income",
        ]
    ):
        return "medium"

    # Low SMB relevance (complex IB)
    if any(
        x in task_lower
        for x in [
            "lbo",
            "ipo",
            "merger",
            "accretion",
            "dilution",
            "m&a",
            "correction",  # Multi-turn correction tasks
        ]
    ):
        return "low"

    # Multi-turn creation can be medium if not complex
    if "turn" in task_lower and "creation" in task_lower:
        return "medium"

    return "medium"  # Default to medium


df["smb_relevance"] = df["task"].apply(categorize_smb_relevance)

# Calculate adjusted score
df["base_score"] = df["avg_v2_accuracy"]
df["adjusted_score"] = df["base_score"].copy()

# Boost for human review
df.loc[df["status_category"] == "Done", "adjusted_score"] += 0.2
df.loc[df["status_category"] == "Done with notes", "adjusted_score"] += 0.1

# Boost for low variance
df.loc[df["v2_variance"] < 0.1, "adjusted_score"] += 0.1

# Filter for SMB relevance (exclude low relevance)
smb_df = df[df["smb_relevance"].isin(["high", "medium"])].copy()

print(f"Total tasks: {len(df)}")
print(f"SMB-relevant tasks: {len(smb_df)}")
print(f"\nSMB relevance distribution:")
print(smb_df["smb_relevance"].value_counts())


# Categorize by difficulty using adjusted score
def categorize_difficulty(score):
    if score > 0.7:
        return "easy"
    elif score >= 0.3:
        return "medium"
    else:
        return "hard"


smb_df["difficulty"] = smb_df["adjusted_score"].apply(categorize_difficulty)

print(f"\nDifficulty distribution (before selection):")
print(smb_df["difficulty"].value_counts())

# Selection targets
TOTAL_TASKS = 70
EASY_TARGET = 15
MEDIUM_TARGET = 40
HARD_TARGET = 15
PDF_TARGET = 7

# Separate by difficulty
easy_tasks = smb_df[smb_df["difficulty"] == "easy"].copy()
medium_tasks = smb_df[smb_df["difficulty"] == "medium"].copy()
hard_tasks = smb_df[smb_df["difficulty"] == "hard"].copy()


# Sort each group by adjusted score (descending), prioritizing "Done" status
def sort_by_priority(df_subset):
    """Sort by: Done > Done with notes > adjusted_score > low variance"""
    return df_subset.sort_values(
        by=["status_category", "adjusted_score", "v2_variance"],
        ascending=[True, False, True],  # Done sorts first alphabetically
    )


easy_tasks = sort_by_priority(easy_tasks)
medium_tasks = sort_by_priority(medium_tasks)
hard_tasks = sort_by_priority(hard_tasks)

# Select tasks
selected_easy = easy_tasks.head(EASY_TARGET)
selected_medium = medium_tasks.head(MEDIUM_TARGET)
selected_hard = hard_tasks.head(HARD_TARGET)

# Combine selected tasks
selected_tasks = pd.concat([selected_easy, selected_medium, selected_hard])

print(f"\nSelected {len(selected_tasks)} tasks:")
print(f"  Easy: {len(selected_easy)}")
print(f"  Medium: {len(selected_medium)}")
print(f"  Hard: {len(selected_hard)}")

# Check PDF distribution
pdf_count = selected_tasks["has_pdf"].sum()
print(f"\nPDF tasks: {pdf_count} ({100 * pdf_count / len(selected_tasks):.1f}%)")

# If too many PDFs, replace some with non-PDF tasks
if pdf_count > PDF_TARGET:
    print(f"\nAdjusting PDF count from {pdf_count} to {PDF_TARGET}...")

    pdfs_to_remove_total = pdf_count - PDF_TARGET

    # Get all PDFs from selected tasks, sorted by score (lowest first)
    selected_pdfs = selected_tasks[selected_tasks["has_pdf"]].sort_values("adjusted_score")

    # Get replacement non-PDF tasks from the pool
    available_non_pdfs = smb_df[
        (~smb_df["has_pdf"]) & (~smb_df["task"].isin(selected_tasks["task"]))
    ]
    available_non_pdfs = sort_by_priority(available_non_pdfs)

    # Remove lowest-scoring PDFs and replace with non-PDFs of same difficulty
    removed_tasks = []
    added_tasks = []

    for _, pdf_task in selected_pdfs.head(pdfs_to_remove_total).iterrows():
        # Find a non-PDF replacement of the same difficulty
        difficulty = pdf_task["difficulty"]
        replacements = available_non_pdfs[available_non_pdfs["difficulty"] == difficulty]

        if len(replacements) > 0:
            replacement = replacements.iloc[0]
            removed_tasks.append(pdf_task["task"])
            added_tasks.append(replacement)
            # Remove this replacement from available pool
            available_non_pdfs = available_non_pdfs[
                available_non_pdfs["task"] != replacement["task"]
            ]

    # Apply removals and additions
    selected_tasks = selected_tasks[~selected_tasks["task"].isin(removed_tasks)]
    selected_tasks = pd.concat([selected_tasks, pd.DataFrame(added_tasks)])

    print(f"  Removed {len(removed_tasks)} PDF tasks, added {len(added_tasks)} non-PDF tasks")

# If too few PDFs, add some high-quality PDF tasks
elif pdf_count < PDF_TARGET:
    print(f"\nAdjusting PDF count from {pdf_count} to {PDF_TARGET}...")

    # Get high-quality PDF tasks not yet selected
    available_pdfs = smb_df[(smb_df["has_pdf"]) & (~smb_df["task"].isin(selected_tasks["task"]))]
    available_pdfs = sort_by_priority(available_pdfs)

    pdfs_to_add = PDF_TARGET - pdf_count
    if len(available_pdfs) >= pdfs_to_add:
        new_pdfs = available_pdfs.head(pdfs_to_add)

        # For each new PDF, remove a non-PDF of same difficulty if needed to maintain count
        for _, pdf_task in new_pdfs.iterrows():
            difficulty = pdf_task["difficulty"]

            # Find lowest-scoring non-PDF of same difficulty to replace
            diff_non_pdfs = selected_tasks[
                (selected_tasks["difficulty"] == difficulty) & (~selected_tasks["has_pdf"])
            ]

            if len(diff_non_pdfs) > 0:
                task_to_remove = diff_non_pdfs.sort_values("adjusted_score").iloc[0]["task"]
                selected_tasks = selected_tasks[selected_tasks["task"] != task_to_remove]

        # Add new PDF tasks
        selected_tasks = pd.concat([selected_tasks, new_pdfs])

print(f"\nFinal selection: {len(selected_tasks)} tasks")
print(f"  Easy: {(selected_tasks['difficulty'] == 'easy').sum()}")
print(f"  Medium: {(selected_tasks['difficulty'] == 'medium').sum()}")
print(f"  Hard: {(selected_tasks['difficulty'] == 'hard').sum()}")
print(f"  PDFs: {selected_tasks['has_pdf'].sum()}")

# Status breakdown
print(f"\nStatus breakdown:")
print(selected_tasks["status_category"].value_counts())

# Export selection report with ALL tasks (not just selected)
# Add 'selected' column to full SMB dataset
smb_df["selected"] = smb_df["task"].isin(selected_tasks["task"])

report_df = smb_df[
    [
        "task",
        "selected",
        "difficulty",
        "base_score",
        "adjusted_score",
        "v2_variance",
        "status_category",
        "has_pdf",
        "smb_relevance",
    ]
].copy()

report_df = report_df.sort_values(
    ["selected", "difficulty", "adjusted_score"], ascending=[False, True, False]
)

# Save to scripts/ directory
report_filename_scripts = Path("scripts/pv_v2_1_selection_report.csv")
report_df.to_csv(report_filename_scripts, index=False)
print(f"\nSelection report saved to: {report_filename_scripts}")
print(f"  Total tasks in report: {len(report_df)}")
print(f"  Selected tasks: {report_df['selected'].sum()}")
print(f"  Not selected: {(~report_df['selected']).sum()}")

# Create pv_v2_1 directory structure
pv_v2_source = Path("data/sources/pv_v2")
pv_v2_1_dest = Path("data/sources/pv_v2_1")

if pv_v2_1_dest.exists():
    print(f"\nWarning: {pv_v2_1_dest} already exists. Skipping directory creation.")
    print("To recreate, manually delete the directory and run again.")
else:
    print(f"\nCreating {pv_v2_1_dest}...")
    pv_v2_1_dest.mkdir(parents=True, exist_ok=True)

    # Copy task directories
    # Build a mapping from lowercase names to actual directory names
    all_v2_dirs = {
        d.name.lower(): d.name
        for d in pv_v2_source.iterdir()
        if d.is_dir() and d.name.startswith("v2_")
    }

    copied_count = 0
    not_found = []
    for task in selected_tasks["task"]:
        # Look up actual directory name (case-insensitive)
        lookup_name = f"v2_{task}".lower()

        if lookup_name in all_v2_dirs:
            actual_dir_name = all_v2_dirs[lookup_name]
            source_dir = pv_v2_source / actual_dir_name
            dest_dir = pv_v2_1_dest / actual_dir_name

            shutil.copytree(source_dir, dest_dir)
            copied_count += 1
        else:
            not_found.append(task)

    print(f"Copied {copied_count} task directories to {pv_v2_1_dest}")
    if not_found:
        print(f"Warning: {len(not_found)} tasks not found in pv_v2:")
        for task in not_found[:5]:
            print(f"  - {task}")
        if len(not_found) > 5:
            print(f"  ... and {len(not_found) - 5} more")

    # Create task list file
    task_list_file = pv_v2_1_dest / "task_list.txt"
    with open(task_list_file, "w") as f:
        for task in sorted(selected_tasks["task"]):
            f.write(f"v2_{task}\n")
    print(f"Created task list: {task_list_file}")

    # Copy selection report to pv_v2_1 directory
    selection_report_dest = pv_v2_1_dest / "selection_report.csv"
    report_df.to_csv(selection_report_dest, index=False)
    print(f"Copied selection report to: {selection_report_dest}")

    # Create README
    readme_file = pv_v2_1_dest / "README.md"
    with open(readme_file, "w") as f:
        f.write("# PV V2.1 - Curated Task Dataset\n\n")
        f.write("Selected subset of 70 high-quality tasks from pv_v2.\n\n")
        f.write("## Selection Criteria\n\n")
        f.write("- **Total tasks**: 70 (half of pv_v2's 143 tasks)\n")
        f.write(
            "- **Difficulty distribution**: 20% easy (>0.7), 60% medium (0.3-0.7), 20% hard (<0.3)\n"
        )
        f.write("- **Emphasis**: Medium difficulty tasks (60% of dataset)\n")
        f.write(
            "- **SMB relevance**: Crucial - focus on projections, forecasting, 3-statements, cohort analysis\n"
        )
        f.write("- **Quality signals**:\n")
        f.write("  - Human review: 'Done' status = +0.2 boost, 'Done with notes' = +0.1 boost\n")
        f.write("  - Low variance: std < 0.1 = +0.1 boost\n")
        f.write("  - Balanced accuracy across runs\n")
        f.write("- **PDF tasks**: ~10% (~7 tasks)\n\n")
        f.write("## Dataset Statistics\n\n")
        f.write(f"- Easy tasks: {(selected_tasks['difficulty'] == 'easy').sum()}\n")
        f.write(f"- Medium tasks: {(selected_tasks['difficulty'] == 'medium').sum()}\n")
        f.write(f"- Hard tasks: {(selected_tasks['difficulty'] == 'hard').sum()}\n")
        f.write(f"- PDF tasks: {selected_tasks['has_pdf'].sum()}\n")
        f.write(
            f"- Tasks with 'Done' status: {(selected_tasks['status_category'] == 'Done').sum()}\n"
        )
        f.write(
            f"- Tasks with 'Done with notes' status: {(selected_tasks['status_category'] == 'Done with notes').sum()}\n\n"
        )
        f.write("## Files\n\n")
        f.write("- `selection_report.csv` - Detailed selection report with metrics for all tasks\n")
        f.write("- `task_list.txt` - List of all selected tasks\n")
        f.write("- Individual task directories (v2_*) - Task data from pv_v2\n\n")
        f.write("## Generation\n\n")
        f.write("Created by `scripts/create_pv_v2_1.py`\n")
        f.write(
            "Selection report available in: `scripts/pv_v2_1_selection_report.csv` and `selection_report.csv`\n"
        )

    print(f"Created README: {readme_file}")

print("\n" + "=" * 60)
print("pv_v2_1 dataset creation complete!")
print("=" * 60)
