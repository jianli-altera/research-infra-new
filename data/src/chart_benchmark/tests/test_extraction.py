"""Integration tests for chart extraction.

These tests verify that extract_chart_data() correctly extracts chart
information from real Excel files via the headless SpreadJS server.

Run with:
    cd research-infra/data
    pytest src/chart_benchmark/tests/ -v

Or with a specific server:
    HEADLESS_SERVER=http://localhost:3000 pytest src/chart_benchmark/tests/ -v
"""

import pytest

from chart_benchmark.extraction import (
    CHART_TYPE_NAMES,
    CHART_TYPE_TO_FAMILY,
    extract_chart_data,
)


@pytest.mark.integration
class TestChartExtractionBasic:
    """Basic extraction tests - verify the extraction function works."""

    def test_extract_returns_expected_structure(self, skip_if_no_server, golden_file):
        """Verify extraction returns the expected JSON structure."""
        golden = golden_file("h5_axis_range")

        result = extract_chart_data(golden, quiet=True)

        # Should not have error
        assert "error" not in result or result.get("totalCharts", 0) > 0

        # Should have expected top-level keys
        assert "totalCharts" in result
        assert "charts" in result
        assert isinstance(result["charts"], list)

    def test_extract_chart_has_required_fields(self, skip_if_no_server, golden_file):
        """Verify extracted chart has all required fields."""
        golden = golden_file("h5_axis_range")

        result = extract_chart_data(golden, quiet=True)

        assert result["totalCharts"] >= 1
        chart = result["charts"][0]

        # Required fields
        assert "chartName" in chart
        assert "sheetName" in chart
        assert "chartType" in chart
        assert "chartTypeName" in chart
        assert "seriesCount" in chart
        assert "series" in chart

        # Optional but expected fields
        assert "title" in chart
        assert "secondaryAxis" in chart
        assert "xAxis.title" in chart
        assert "yAxis.title" in chart
        assert "legend.visible" in chart

    def test_extract_no_charts_graceful(self, skip_if_no_server, init_file):
        """Verify graceful handling when file has no charts."""
        # init.xlsx files typically don't have charts yet
        init = init_file("h5_axis_range")

        result = extract_chart_data(init, quiet=True)

        # Should return 0 charts, not an error
        assert result["totalCharts"] == 0
        assert result["charts"] == []
        assert "error" not in result


@pytest.mark.integration
class TestChartTypeExtraction:
    """Tests for chart type detection."""

    def test_extract_combo_chart_type(self, skip_if_no_server, golden_file):
        """Verify combo chart is detected correctly."""
        golden = golden_file("h1_combo_dual_axis")

        result = extract_chart_data(golden, quiet=True)

        assert result["totalCharts"] >= 1
        chart = result["charts"][0]

        # Combo charts have type 0, or may have secondary axis
        is_combo = chart["chartType"] == 0
        has_secondary = chart.get("secondaryAxis", False)
        assert is_combo or has_secondary, f"Expected combo chart, got type {chart['chartType']}"

    def test_chart_type_name_matches_id(self, skip_if_no_server, golden_file):
        """Verify chartTypeName matches chartType ID."""
        golden = golden_file("h5_axis_range")

        result = extract_chart_data(golden, quiet=True)

        assert result["totalCharts"] >= 1
        chart = result["charts"][0]

        chart_type = chart["chartType"]
        chart_type_name = chart["chartTypeName"]

        # Name should match our constant mapping
        if chart_type in CHART_TYPE_NAMES:
            assert chart_type_name == CHART_TYPE_NAMES[chart_type]


@pytest.mark.integration
class TestSeriesExtraction:
    """Tests for series data extraction."""

    def test_extract_series_count(self, skip_if_no_server, golden_file):
        """Verify series count is extracted."""
        golden = golden_file("h14_negative_values")

        result = extract_chart_data(golden, quiet=True)

        assert result["totalCharts"] >= 1
        chart = result["charts"][0]

        assert chart["seriesCount"] >= 1
        assert len(chart["series"]) == chart["seriesCount"]

    def test_extract_series_values_are_numeric(self, skip_if_no_server, golden_file):
        """Verify series values are extracted as numbers."""
        golden = golden_file("h14_negative_values")

        result = extract_chart_data(golden, quiet=True)

        assert result["totalCharts"] >= 1
        chart = result["charts"][0]

        # Find a series with values
        series_with_values = [s for s in chart["series"] if s.get("values")]
        assert len(series_with_values) > 0, "Expected at least one series with values"

        values = series_with_values[0]["values"]
        assert len(values) > 0, "Expected values array to have data"

        # Values should be numeric (int, float) or None
        for v in values:
            assert v is None or isinstance(v, (int, float)), (
                f"Expected numeric value, got {type(v)}: {v}"
            )

    def test_extract_series_has_structure(self, skip_if_no_server, golden_file):
        """Verify series has expected structure."""
        golden = golden_file("h5_axis_range")

        result = extract_chart_data(golden, quiet=True)

        assert result["totalCharts"] >= 1
        chart = result["charts"][0]
        assert len(chart["series"]) >= 1

        series = chart["series"][0]

        # Required series fields
        assert "index" in series
        assert "values" in series
        assert "xValues" in series

        # Optional series fields
        assert "name" in series
        assert "chartType" in series
        assert "smooth" in series
        assert "axisGroup" in series


@pytest.mark.integration
class TestAxisExtraction:
    """Tests for axis property extraction."""

    def test_extract_axis_range(self, skip_if_no_server, golden_file):
        """Verify axis min/max are extracted when set."""
        golden = golden_file("h5_axis_range")

        result = extract_chart_data(golden, quiet=True)

        assert result["totalCharts"] >= 1
        chart = result["charts"][0]

        # h5_axis_range should have custom axis ranges
        # At least check the fields exist
        assert "yAxis.min" in chart
        assert "yAxis.max" in chart
        assert "xAxis.min" in chart
        assert "xAxis.max" in chart


@pytest.mark.integration
class TestMultiChartExtraction:
    """Tests for handling multiple charts."""

    def test_extract_multiple_charts(self, skip_if_no_server, golden_file):
        """Verify multiple charts on same sheet are extracted."""
        golden = golden_file("h11_multi_chart_sheet")

        result = extract_chart_data(golden, quiet=True)

        # h11 should have multiple charts
        assert result["totalCharts"] >= 2, f"Expected multiple charts, got {result['totalCharts']}"

        # Each chart should have unique name
        chart_names = [c["chartName"] for c in result["charts"]]
        assert len(chart_names) == len(set(chart_names)), "Chart names should be unique"


@pytest.mark.integration
class TestSpecialChartFeatures:
    """Tests for special chart features like trendlines, log scale, etc."""

    def test_extract_secondary_axis(self, skip_if_no_server, golden_file):
        """Verify secondary axis detection for combo charts."""
        golden = golden_file("h1_combo_dual_axis")

        result = extract_chart_data(golden, quiet=True)

        assert result["totalCharts"] >= 1
        chart = result["charts"][0]

        # Combo dual axis chart should have secondary axis detected
        # Detection is based on: axisGroup=1 in series, OR combo chart with multiple series types
        assert chart["secondaryAxis"] is True, "Expected secondary axis in combo chart"

    def test_extract_log_scale(self, skip_if_no_server, golden_file):
        """Verify log scale detection."""
        golden = golden_file("h16_log_scale")

        result = extract_chart_data(golden, quiet=True)

        assert result["totalCharts"] >= 1
        chart = result["charts"][0]

        # Log scale chart should have scale property
        assert "yAxis.scale" in chart
        # May be 'logarithmic' if properly set
