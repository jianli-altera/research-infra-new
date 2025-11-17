"""System prompts for task labeling."""

import json
from pathlib import Path


def _load_domains() -> dict:
    """Load domains from domains.json file."""
    domains_path = Path(__file__).parent / "domains.json"
    with open(domains_path) as f:
        return json.load(f)


def _generate_labels_list() -> str:
    """Generate formatted list of all available labels from domains.json."""
    domains = _load_domains()

    # Collect all unique sub-labels across all domains
    all_labels = set()
    for domain_labels in domains.values():
        all_labels.update(domain_labels)

    # Sort alphabetically for consistency
    sorted_labels = sorted(all_labels)

    # Format as bullet list
    return "\n".join(f"- {label}" for label in sorted_labels)


# Generate the prompt with labels from domains.json
_LABELS_LIST = _generate_labels_list()

LABELING_PROMPT = f"""
You are provided a spreadsheet task init file and an attached golden file (the expected solution).
Your goal is to analyze the task and 1) assign labels, 2) assign difficulty, and 3) determine an adequate prompt for the task.

## YOUR TASK

Create a new sheet called "_analysis" and output the following in these exact cells:
- Cell A1: Labels (comma-separated list)
- Cell A2: Difficulty (number 1-10)
- Cell A3: Prompt (1-2 sentence task description)

## AVAILABLE LABELS

{_LABELS_LIST}

## DIFFICULTY GUIDELINES

- Difficulty 1-3: straightforward, modular, self-contained tasks.
    - These range from a handful of calculations and formulas in a single-sheet task to many calculations (>50) requiring broader sheet understanding, some cross-sheet reference pulling, and more complex calculations.
- Difficulty 4-6: tasks that require financial knowledge, consisting of less than 4-5 sheets.
    - These generally require non-trivial data extraction and preparation, and good financial model building skills.
- Difficulty 7-10: very complex, requires broad sheet understanding, cross-sheet reference pulling, and contextual reasoning
    - These are complex model building tasks, including building full-fledge models (m&a, lbo, etc.) from blank templates.
    - Tasks are either extremely complex and involve a great deal of financial knowledge.
    - A lot of synthesis across multiple sheets.

## PROMPT GUIDELINES

- The query should be concise and doesn't need to be very detailed.
- The person should be able to understand the task from looking at the data.
- A brief 1-2 sentence description of what should be done to complete the task is generally good enough. Don't reveal how to complete the task, just what needs to be done.
- The user should be able to infer where to fill in the answers from looking at the data.

""".strip()
