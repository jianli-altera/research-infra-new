"""Chart Benchmark - Scoring utilities for Excel charting tasks.

This package provides tools for:
- Extracting chart data from Excel files via SpreadJS
- Scoring charts against expected properties and golden reference data

Usage:
    # Extract chart data from an Excel file
    from chart_benchmark.extraction import extract_chart_data

    result = extract_chart_data(Path("output.xlsx"))
    print(f"Found {result['totalCharts']} charts")

    # Score a chart against expected properties
    from chart_benchmark.scoring import score_chart

    score = score_chart(
        actual_chart=result["charts"][0],
        golden_chart=golden_result["charts"][0],
        expected_props={"chartType": "scatter", "seriesCount": 2},
    )
    print(f"Final score: {score['final_score']}/10")

    # Or use the high-level task verifier
    from chart_benchmark.verifier_chart import score_task

    result = score_task(task_spec, agent_output_path, task_dir)
"""

from .extraction import (
    CHART_TYPE_FAMILIES,
    CHART_TYPE_NAMES,
    CHART_TYPE_TO_FAMILY,
    extract_chart_data,
)
from .scoring import (
    score_chart,
    score_data,
    score_properties,
)

__all__ = [
    # Extraction
    "extract_chart_data",
    "CHART_TYPE_NAMES",
    "CHART_TYPE_FAMILIES",
    "CHART_TYPE_TO_FAMILY",
    # Scoring
    "score_chart",
    "score_properties",
    "score_data",
]
