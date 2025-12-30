#!/usr/bin/env python3
"""Chart scoring logic for the Chart Benchmark.

This module contains all the scoring functions for comparing extracted chart data
against expected properties and golden reference data.

Scoring is split into two components:
- Property Score (50%): Chart properties match expected values
- Data Score (50%): Series values match golden reference data

Usage:
    from chart_benchmark.scoring import score_chart

    result = score_chart(
        actual_chart=extracted_chart,
        golden_chart=golden_extracted,
        expected_props={"chartType": "scatter", "seriesCount": 2},
        weight_overrides={"chartType": 2},
    )
    # result = {"property_score": 8.5, "data_score": 10.0, "final_score": 9.25, ...}
"""

import re

from .extraction import CHART_TYPE_NAMES, CHART_TYPE_TO_FAMILY

# =============================================================================
# PROPERTY MATCHER CONFIG
# =============================================================================

# Maps property names to their matcher type
PROPERTY_MATCHERS = {
    "chartType": "chart_type_family",
    "title": "fuzzy_keywords",
    "seriesCount": "gte",
    # Axis titles use fuzzy matching
    "xAxis.title": "fuzzy_keywords",
    "yAxis.title": "fuzzy_keywords",
    # Numeric properties
    "xAxis.min": "numeric",
    "xAxis.max": "numeric",
    "yAxis.min": "numeric",
    "yAxis.max": "numeric",
    "yAxis.majorUnit": "numeric",
    "xAxis.majorUnit": "numeric",
    # Boolean properties
    "secondaryAxis": "boolean",
    "legend.visible": "boolean",
    # String properties (exact match)
    "legend.position": "exact_string",
    "yAxis.scale": "exact_string",
    "yAxis.displayUnit": "exact_string",
    # Series-level properties (check across all series)
    "trendline": "series_boolean",
    "smooth": "series_boolean_or_chart_type",
    "errorBars": "series_boolean",
}


# =============================================================================
# MATCHERS - Each returns (score, explanation)
# =============================================================================


def match_chart_type_family(actual: int, expected: str) -> tuple[float, str]:
    """Match chart type with family-based partial credit."""
    actual_family = CHART_TYPE_TO_FAMILY.get(actual, "unknown")
    expected_family = expected.lower()

    if actual_family == expected_family:
        return 1.0, f"PASS - {CHART_TYPE_NAMES.get(actual, actual)} ({actual_family})"

    # Partial credit for related families
    related = {
        ("scatter", "line"),
        ("line", "scatter"),
        ("column", "bar"),
        ("bar", "column"),
        ("area", "line"),
        ("line", "area"),
    }
    if (actual_family, expected_family) in related:
        return (
            0.5,
            f"PARTIAL - {CHART_TYPE_NAMES.get(actual, actual)} ({actual_family}), expected {expected_family}",
        )

    return (
        0.0,
        f"FAIL - {CHART_TYPE_NAMES.get(actual, actual)} ({actual_family}), expected {expected_family}",
    )


def match_fuzzy_keywords(actual: str | None, expected: str) -> tuple[float, str]:
    """Match using keyword extraction."""
    if not actual:
        return 0.0, f"FAIL - No value (expected: '{expected}')"

    stop_words = {
        "the",
        "a",
        "an",
        "and",
        "or",
        "of",
        "for",
        "to",
        "in",
        "on",
        "by",
        "vs",
        "-",
        "–",
    }

    def extract_keywords(text):
        words = re.findall(r"\w+", text.lower())
        return {w for w in words if w not in stop_words and len(w) > 2}

    actual_kw = extract_keywords(actual)
    expected_kw = extract_keywords(expected)

    if not expected_kw:
        return 0.5, f"PARTIAL - '{actual}' (no keywords to match)"

    matched = actual_kw & expected_kw
    ratio = len(matched) / len(expected_kw)

    if ratio >= 0.6:
        return 1.0, f"PASS - '{actual}'"
    elif ratio >= 0.3:
        return 0.5, f"PARTIAL - '{actual}' (matched: {matched})"
    return 0.0, f"FAIL - '{actual}' (expected keywords: {expected_kw})"


def match_gte(actual: int | None, expected: int) -> tuple[float, str]:
    """Match where actual >= expected is PASS."""
    if actual is None:
        actual = 0
    if actual >= expected:
        return 1.0, f"PASS - {actual} (expected: {expected})"
    elif actual > 0:
        return 0.5, f"PARTIAL - {actual} (expected: {expected})"
    return 0.0, f"FAIL - {actual} (expected: {expected})"


def match_numeric(actual: float | None, expected: float, tolerance: float = 5) -> tuple[float, str]:
    """Match numeric within tolerance."""
    if actual is None:
        return 0.0, f"FAIL - No value (expected: {expected})"
    if abs(actual - expected) <= tolerance:
        return 1.0, f"PASS - {actual}"
    elif abs(actual - expected) <= tolerance * 2:
        return 0.5, f"PARTIAL - {actual} (expected: {expected})"
    return 0.0, f"FAIL - {actual} (expected: {expected})"


def match_boolean(actual: bool | None, expected: bool) -> tuple[float, str]:
    """Match boolean."""
    if actual is None:
        actual = False
    if actual == expected:
        return 1.0, f"PASS - {actual}"
    return 0.0, f"FAIL - {actual} (expected: {expected})"


def match_exact_string(actual: str | None, expected: str) -> tuple[float, str]:
    """Match exact string (case-insensitive)."""
    if not actual:
        return 0.0, f"FAIL - No value (expected: '{expected}')"
    if actual.lower() == expected.lower():
        return 1.0, f"PASS - {actual}"
    return 0.0, f"FAIL - {actual} (expected: {expected})"


def match_series_boolean(chart: dict, prop_name: str, expected: bool) -> tuple[float, str]:
    """Check if any series has the property set."""
    series_list = chart.get("series", [])
    has_prop = any(s.get(prop_name) for s in series_list)

    if has_prop == expected:
        return 1.0, f"PASS - {has_prop}"
    return 0.0, f"FAIL - {has_prop} (expected: {expected})"


def match_smooth(chart: dict, expected: bool) -> tuple[float, str]:
    """Special matcher for smooth - also checks chart type."""
    series_list = chart.get("series", [])
    has_smooth = any(s.get("smooth") for s in series_list)

    # XYScatterSmooth (33, 34) are inherently smooth
    if chart.get("chartType") in [33, 34]:
        has_smooth = True

    if has_smooth == expected:
        return 1.0, f"PASS - {has_smooth}"
    return 0.0, f"FAIL - {has_smooth} (expected: {expected})"


# =============================================================================
# PROPERTY SCORING
# =============================================================================


def flatten_expected_properties(expected_props: dict, prefix: str = "") -> dict:
    """Flatten nested expected_properties to dot notation."""
    flat = {}

    # Skip these keys - they're metadata, not actual chart properties
    # Also skip complex nested structures like series arrays and axis configs
    skip_keys = {
        "dataRange",
        "data_spec",
        "note",
        "categories",
        "values",
        "series",
        "primaryYAxis",
        "secondaryYAxis",
    }

    for key, value in expected_props.items():
        if key in skip_keys:
            continue

        full_key = f"{prefix}.{key}" if prefix else key

        # Handle nested dicts that should be flattened to dot notation
        # These are axis configs, legend, and special chart features
        flatten_keys = (
            "xAxis",
            "yAxis",
            "legend",
            "trendline",
            "errorBars",
            "secondaryAxis",
            "primaryAxis",
        )
        if isinstance(value, dict) and key in flatten_keys:
            # For trendline/errorBars dicts, we care about visible/type
            if key in ("trendline", "errorBars"):
                # Extract the visible flag (default True if dict exists)
                flat[key] = value.get("visible", True)
                # Also extract type if present
                if "type" in value:
                    flat[f"{key}.type"] = value["type"]
            else:
                flat.update(flatten_expected_properties(value, full_key))
        elif isinstance(value, dict):
            # Skip complex nested objects that aren't axis/legend/feature config
            continue
        else:
            flat[full_key] = value
    return flat


def get_matcher_type(prop_name: str) -> str:
    """Infer matcher type from property name."""
    if prop_name in PROPERTY_MATCHERS:
        return PROPERTY_MATCHERS[prop_name]

    # Infer from naming patterns
    if prop_name.endswith(".title"):
        return "fuzzy_keywords"
    if prop_name.endswith(".min") or prop_name.endswith(".max"):
        return "numeric"
    if prop_name.endswith(".visible"):
        return "boolean"

    # Default to exact string
    return "exact_string"


def score_property(
    chart: dict, prop_name: str, expected_value, matcher_type: str
) -> tuple[float, str]:
    """Score a single property using the appropriate matcher."""

    # Series-level properties need special handling
    if matcher_type == "series_boolean":
        exp_bool = expected_value if isinstance(expected_value, bool) else True
        return match_series_boolean(chart, prop_name, exp_bool)

    if matcher_type == "series_boolean_or_chart_type":
        exp_bool = expected_value if isinstance(expected_value, bool) else True
        return match_smooth(chart, exp_bool)

    # Get actual value from chart
    actual = chart.get(prop_name)

    # Apply matcher
    if matcher_type == "chart_type_family":
        return match_chart_type_family(actual or -1, str(expected_value))
    elif matcher_type == "fuzzy_keywords":
        return match_fuzzy_keywords(actual, str(expected_value))
    elif matcher_type == "gte":
        return match_gte(actual, int(expected_value))
    elif matcher_type == "numeric":
        return match_numeric(actual, float(expected_value))
    elif matcher_type == "boolean":
        return match_boolean(actual, bool(expected_value))
    elif matcher_type == "exact_string":
        return match_exact_string(actual, str(expected_value))
    else:
        # Unknown matcher - try exact string
        return match_exact_string(str(actual) if actual else None, str(expected_value))


def score_properties(
    chart: dict, expected_props: dict, weight_overrides: dict | None = None
) -> tuple[float, list]:
    """Score all properties in expected_props against chart.

    Args:
        chart: Extracted chart data dict
        expected_props: Expected property values
        weight_overrides: Optional weight overrides per property

    Returns:
        Tuple of (normalized_score 0-10, details list).
        Details is a list of (prop_name, score, weight, explanation) tuples.
    """
    weight_overrides = weight_overrides or {}
    flat_props = flatten_expected_properties(expected_props)
    details = []

    for prop_name, expected_value in flat_props.items():
        matcher_type = get_matcher_type(prop_name)
        score, explanation = score_property(chart, prop_name, expected_value, matcher_type)

        # Get weight (chartType=2, others=1, with overrides)
        weight = weight_overrides.get(prop_name, 2 if prop_name == "chartType" else 1)
        details.append((prop_name, score, weight, explanation))

    if not details:
        return 10.0, details

    total_weighted = sum(s * w for _, s, w, _ in details)
    max_weighted = sum(w for _, _, w, _ in details)

    return (total_weighted / max_weighted) * 10 if max_weighted > 0 else 0, details


# =============================================================================
# DATA SCORING
# =============================================================================


def get_series_values(series: dict) -> list:
    """Extract numeric values from a series (tries values, yValues, xValues)."""
    vals = series.get("values") or series.get("yValues") or series.get("xValues") or []
    return [v for v in vals if isinstance(v, (int, float))]


def compare_values(
    actual_values: list, golden_values: list, tolerance: float = 0.01
) -> tuple[int, list]:
    """Compare two value lists cell-by-cell. Returns (match_count, mismatches)."""
    matches = 0
    mismatches = []

    for j, golden_val in enumerate(golden_values):
        if j < len(actual_values):
            actual_val = actual_values[j]
            # Use relative tolerance for large numbers, absolute for small
            if golden_val == 0:
                is_match = abs(actual_val) <= tolerance
            else:
                rel_diff = abs(actual_val - golden_val) / abs(golden_val)
                is_match = rel_diff <= tolerance

            if is_match:
                matches += 1
            else:
                if len(mismatches) < 3:
                    mismatches.append(f"[{j}]: {actual_val} vs {golden_val}")
        else:
            if len(mismatches) < 3:
                mismatches.append(f"[{j}]: MISSING vs {golden_val}")

    return matches, mismatches


def compare_series_data(
    actual_series: list, golden_series: list, tolerance: float = 0.01
) -> tuple[float, list]:
    """Compare actual vs golden series data cell-by-cell.

    Order-independent: finds best matching actual series for each golden series.
    Returns (score 0-10, details list).
    """
    details = []

    if not golden_series:
        details.append("No golden series data to compare")
        return 5.0, details

    if not actual_series:
        details.append(f"No actual series (expected {len(golden_series)} series)")
        return 0.0, details

    total_matches = 0
    total_expected = 0
    used_actual_indices = set()

    for i, golden_s in enumerate(golden_series):
        golden_values = get_series_values(golden_s)
        golden_name = golden_s.get("name") or f"Golden Series {i}"

        if not golden_values:
            continue

        total_expected += len(golden_values)

        # Find best matching actual series (not yet used)
        best_match_idx = -1
        best_match_count = -1
        best_match_mismatches = []

        for a_idx, actual_s in enumerate(actual_series):
            if a_idx in used_actual_indices:
                continue

            actual_values = get_series_values(actual_s)
            matches, mismatches = compare_values(actual_values, golden_values, tolerance)

            if matches > best_match_count:
                best_match_count = matches
                best_match_idx = a_idx
                best_match_mismatches = mismatches

        if best_match_idx >= 0:
            used_actual_indices.add(best_match_idx)
            total_matches += best_match_count
            pct = best_match_count / len(golden_values) * 100

            actual_name = actual_series[best_match_idx].get("name") or f"Series {best_match_idx}"
            if best_match_count == len(golden_values):
                details.append(
                    f"{actual_name}: {best_match_count}/{len(golden_values)} values match (100%)"
                )
            else:
                details.append(
                    f"{actual_name}: {best_match_count}/{len(golden_values)} values match ({pct:.0f}%)"
                )
                if best_match_mismatches:
                    details.append(f"  Mismatches: {', '.join(best_match_mismatches)}")
        else:
            details.append(
                f"{golden_name}: NO MATCHING SERIES FOUND (expected {len(golden_values)} values)"
            )

    # Note extra series in actual
    extra_count = len(actual_series) - len(used_actual_indices)
    if extra_count > 0:
        details.append(f"Extra series in output: {extra_count}")

    if total_expected == 0:
        return 5.0, details

    score = (total_matches / total_expected) * 10
    return score, details


def score_data(actual_chart: dict, golden_chart: dict | None) -> tuple[float, list]:
    """Score data correctness by comparing actual vs golden chart data.

    Args:
        actual_chart: Extracted chart data from agent output
        golden_chart: Extracted chart data from golden file (or None)

    Returns:
        Tuple of (normalized_score 0-10, details list).
    """
    details = []

    actual_series = actual_chart.get("series", [])

    if golden_chart is None:
        # No golden chart to compare - check if actual has data
        has_data = any(get_series_values(s) for s in actual_series)
        if has_data:
            details.append("No golden chart for comparison - actual has data")
            return 5.0, details  # Give partial credit, can't verify
        else:
            details.append("No golden chart and no data in actual")
            return 0.0, details

    golden_series = golden_chart.get("series", [])

    return compare_series_data(actual_series, golden_series)


# =============================================================================
# COMBINED SCORING
# =============================================================================


def score_chart(
    actual_chart: dict,
    golden_chart: dict | None,
    expected_props: dict,
    weight_overrides: dict | None = None,
    property_weight: float = 0.5,
    data_weight: float = 0.5,
) -> dict:
    """Score a chart against expected properties and golden data.

    This is the main scoring function that combines property and data scores.

    Args:
        actual_chart: Extracted chart data from agent output
        golden_chart: Extracted chart data from golden file (or None)
        expected_props: Expected property values from task config
        weight_overrides: Optional weight overrides for specific properties
        property_weight: Weight for property score (default 0.5 = 50%)
        data_weight: Weight for data score (default 0.5 = 50%)

    Returns:
        Dictionary with:
        {
            "final_score": float (0-10),
            "property_score": float (0-10),
            "data_score": float (0-10),
            "property_details": list of (prop_name, score, weight, explanation),
            "data_details": list of strings,
        }
    """
    # Score properties
    property_score, property_details = score_properties(
        actual_chart, expected_props, weight_overrides
    )

    # Score data
    data_score, data_details = score_data(actual_chart, golden_chart)

    # Combined score
    final_score = (property_score * property_weight) + (data_score * data_weight)

    return {
        "final_score": final_score,
        "property_score": property_score,
        "data_score": data_score,
        "property_details": property_details,
        "data_details": data_details,
    }
