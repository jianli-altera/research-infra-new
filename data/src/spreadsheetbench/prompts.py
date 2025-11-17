#!/usr/bin/env python3
"""Prompt templates and query builders for SpreadsheetBench analysis."""

import logging

logger = logging.getLogger(__name__)

MULTI_RUN_ANALYSIS_PROMPT = """
You are analyzing multiple runs of an agent attempting to complete an Excel spreadsheet task.

The workbook contains:
- Sheets not prefixed with anything are the initial state before agent processing
- Sheets prefixed with "golden_" showing the expected correct solution
- Sheets prefixed with "agent_run1_", "agent_run2_", etc. showing the agent's output from each independent run

The original task query given to the agent was:
{original_query}

The answer position (cells containing the expected result) is: {answer_position}

Only the values at the answer positions are checked to evaluate the agent output. Formulas, formatting, and styles are not compared.
The answer positions are specified as cells with green borders.
Cells that are evaluated and whose values deviate from the golden solution are highlighted in red.
Cells that are evaluated and whose values are correct are not highlighted.

Your goal is to figure out why the agent failed to complete the task and propose a solution that would make the task fully programmatic verifiable.
Fully programmatic verifiable means that if the task is given to an Excel professional, they would be able to complete the task without any additional instructions in exactly the way the golden solution is completed.

TASK INSTRUCTIONS:

=== SETUP ===
- Create a new sheet called "Analysis" with your findings and put that in the first sheet.
- Under the heading "Query", just output the original query VERBATIM again for reference

=== ANALYSIS ===
- Under the heading "Analysis", pinpoint why the agent failed to complete the task. This could be due to multiple reasons:
  - The original query was ill-defined or insufficient to complete the task, as defined by the golden solution.
  - A mistake in the agent's outputs
  - Mistakes in the golden solution
  - Mistakes in the answer position. If the answer position is wrong (wrong sheet name for example), you would not see any green borders in the agent output sheets.

=== PROPOSAL ===
- Under the heading "Proposal", suggest modifications that would make the task fully programmatic verifiable.
- Generally speaking, modifications to the query is the easiest way to fix the task.
- If there are no issues with the task and the agent just can't do it given adequate instructions, then there's no fix needed.

=== NEW QUERY ===
- Under the heading "New_Query", output the new query that would make the task fully programmatic verifiable.
- Directly output the new query in the cell underneath the heading "New_Query" without any other text or formatting. This will be automatically extracted for future use.

Note on prompt modifications:
- Tasks are meant to be challenging, so do not provide any "hand holding" in its query suggestions.
- The change in query should be the most minimal possible to fix the task. Generally speaking these are logical fixes or clarifications over where outputs should be placed if they are ambiguous.
- You should never add suggestions in the query for the steps to complete the task, such as what formulas to use, etc. The agent should figure out the steps themselves.

Be concise and clear. Do not include any other information in the analysis sheet.
"""


def build_analysis_query(original_query: str, task_metadata: dict | None = None) -> str:
    """Build analysis query with original query + answer metadata.

    Args:
        original_query: The original task query given to the agent
        task_metadata: Task metadata dict containing 'answer_position' and optionally 'answer_sheet'

    Returns:
        Formatted analysis query string
    """
    # Extract answer_position from task_metadata (same logic as SpreadsheetBench verifier)
    if task_metadata and "answer_position" in task_metadata:
        answer_position = task_metadata["answer_position"]
        # If answer_sheet is provided and answer_position doesn't already have sheet name
        if "answer_sheet" in task_metadata and "!" not in answer_position:
            answer_sheet = task_metadata["answer_sheet"]
            answer_position = f"{answer_sheet}!{answer_position}"
    else:
        logger.warning("No task metadata / answer position found, using A1")
        answer_position = "A1"

    return MULTI_RUN_ANALYSIS_PROMPT.format(
        original_query=original_query,
        answer_position=answer_position,
    )
