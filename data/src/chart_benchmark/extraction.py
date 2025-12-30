#!/usr/bin/env python3
"""Chart data extraction from Excel files using SpreadJS.

This module handles extracting chart properties and series data from Excel files
via the SpreadJS headless server. The extraction is done by executing JavaScript
code that traverses all charts in the workbook and returns a structured JSON
representation.

Usage:
    from chart_benchmark.extraction import extract_chart_data

    result = extract_chart_data(Path("output.xlsx"))
    # result = {"totalCharts": 1, "charts": [{...}]}
"""

import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from shortcut_sdk import WorkbookClientConfig

# Load .env from research-infra/data/
_script_dir = Path(__file__).resolve().parent
_env_file = _script_dir.parent.parent / ".env"
load_dotenv(_env_file)

# Headless SpreadJS server URL
HEADLESS_SERVER = os.getenv("HEADLESS_SERVER", "http://localhost:3000")

# =============================================================================
# CHART TYPE CONSTANTS
# =============================================================================

# Chart type families for categorization and partial credit matching
CHART_TYPE_FAMILIES = {
    "column": [12, 13, 14],
    "bar": [18, 19, 20],
    "line": [9, 24, 25, 26, 27, 28],
    "scatter": [1, 33, 34, 35, 36],
    "area": [8, 37, 38],
    "pie": [10],
    "doughnut": [3],
    "combo": [0],
    "bubble": [11],
    "radar": [2],
}

# Reverse mapping: chart type ID -> family name
CHART_TYPE_TO_FAMILY: dict[int, str] = {}
for family, types in CHART_TYPE_FAMILIES.items():
    for t in types:
        CHART_TYPE_TO_FAMILY[t] = family

# Human-readable chart type names
CHART_TYPE_NAMES = {
    0: "Combo",
    1: "XYScatter",
    2: "Radar",
    3: "Doughnut",
    8: "Area",
    9: "Line",
    10: "Pie",
    11: "Bubble",
    12: "ColumnClustered",
    13: "ColumnStacked",
    14: "ColumnStacked100",
    18: "BarClustered",
    19: "BarStacked",
    20: "BarStacked100",
    24: "LineStacked",
    25: "LineStacked100",
    26: "LineMarkers",
    27: "LineMarkersStacked",
    28: "LineMarkersStacked100",
    33: "XYScatterSmooth",
    34: "XYScatterSmoothNoMarkers",
    35: "XYScatterLines",
    36: "XYScatterLinesNoMarkers",
    37: "AreaStacked",
    38: "AreaStacked100",
}

# =============================================================================
# JAVASCRIPT EXTRACTION CODE
# =============================================================================

# This JavaScript code is executed in the headless SpreadJS environment to extract
# all chart data from a workbook. It returns a JSON structure with:
# - totalCharts: number of charts found
# - charts: array of chart objects with properties and series data
#
# NOTE: This code uses the WorkbookProxy wrapper (via proxy adapter).
# The 'workbook' variable provides sheet access via getSheet()/getActiveSheet().
# Each sheet has an 'originalSheet' property that gives access to raw SpreadJS.
GET_CHART_CODE = """
async function execute() {
    const sheetCount = workbook.getSheetCount();
    const allCharts = [];

    for (let i = 0; i < sheetCount; i++) {
        const sheetProxy = workbook.getSheet(i);
        const sheetName = sheetProxy.getName();
        // Access the underlying SpreadJS sheet for chart operations
        const sheet = sheetProxy.originalSheet;

        // Check if sheet has charts (raw SpreadJS API)
        if (!sheet.charts) continue;

        const chartInfos = sheet.charts.all();
        if (!chartInfos || chartInfos.length === 0) continue;

        // chartInfos from .all() returns chart objects where name is a getter function
        for (let c = 0; c < chartInfos.length; c++) {
            const chartInfo = chartInfos[c];
            // Get chart name - .name() is a getter method in SpreadJS, not a property
            let chartName = null;
            if (typeof chartInfo.name === 'function') {
                chartName = chartInfo.name();
            } else if (chartInfo.name) {
                chartName = chartInfo.name;
            } else if (chartInfo.shapeData && chartInfo.shapeData.name) {
                chartName = chartInfo.shapeData.name;
            } else {
                chartName = "Chart" + c;
            }
            const gcChart = sheet.charts.get(chartName);

            if (!gcChart) continue;

            const chartType = gcChart.chartType();
            const seriesCollection = gcChart.series();
            let seriesArray = [];
            if (seriesCollection) {
                try { seriesArray = seriesCollection.get() || []; } catch (e) {}
            }

            // Extract series data
            const seriesData = [];

            // Fallback: if series().get() returns empty, try to extract from dataRange
            let dataRangeValues = null;
            if (seriesArray.length === 0) {
                try {
                    const dr = gcChart.dataRange();
                    if (dr && typeof dr === 'string') {
                        dataRangeValues = extractDataFromRange(sheetProxy, dr);
                    }
                } catch (e) {}
            }

            for (let s = 0; s < seriesArray.length; s++) {
                const series = seriesArray[s];
                const seriesInfo = {
                    index: s,
                    name: null,
                    values: [],
                    xValues: [],
                    yValues: [],
                    chartType: series.chartType !== undefined ? series.chartType : null,
                    smooth: series.smooth !== undefined ? series.smooth : null,
                    trendline: series.trendline || series.trendlines || series.trendLines || null,
                    errorBars: series.errorBars || series.errorBarsX || series.errorBarsY || null,
                    axisGroup: series.axisGroup !== undefined ? series.axisGroup : null
                };

                // Get series name - SpreadJS stores it directly in series.name
                // It may be a quoted string like "\"Amount ($K)\"" or a cell reference like "'Sheet1'!$A$1"
                if (series.name) {
                    let nameVal = series.name;
                    // If it's a cell reference (contains !), resolve it
                    if (typeof nameVal === 'string' && nameVal.includes('!')) {
                        try {
                            seriesInfo.name = readSingleValue(sheetProxy, nameVal);
                        } catch (e) {
                            seriesInfo.name = nameVal;
                        }
                    } else if (typeof nameVal === 'string') {
                        // Remove surrounding quotes if present
                        seriesInfo.name = nameVal.replace(/^"|"$/g, '');
                    } else {
                        seriesInfo.name = nameVal;
                    }
                }

                // Read xValues - SpreadJS stores as range string in series.xValues
                if (series.xValues && typeof series.xValues === 'string') {
                    try {
                        seriesInfo.xValues = readRangeValues(sheetProxy, series.xValues);
                    } catch (e) {}
                }

                // Read yValues - SpreadJS stores as range string in series.yValues
                // For most chart types, yValues contains the actual data values
                if (series.yValues && typeof series.yValues === 'string') {
                    try {
                        seriesInfo.yValues = readRangeValues(sheetProxy, series.yValues);
                        // Also copy to values for convenience (yValues IS the data for column/bar/line charts)
                        seriesInfo.values = seriesInfo.yValues;
                    } catch (e) {}
                }

                // Fallback: try legacy val.numRef.f structure (some SpreadJS versions)
                if (seriesInfo.values.length === 0) {
                    if (series.val && series.val.numRef && series.val.numRef.f) {
                        try {
                            seriesInfo.values = readRangeValues(sheetProxy, series.val.numRef.f);
                        } catch (e) {}
                    } else if (series.values && typeof series.values === 'string') {
                        try {
                            seriesInfo.values = readRangeValues(sheetProxy, series.values);
                        } catch (e) {}
                    }
                }

                seriesData.push(seriesInfo);
            }

            // Fallback: use dataRange extraction if series().get() returned empty
            if (seriesData.length === 0 && dataRangeValues && dataRangeValues.series) {
                for (let s = 0; s < dataRangeValues.series.length; s++) {
                    const fallbackSeries = dataRangeValues.series[s];
                    seriesData.push({
                        index: s,
                        name: fallbackSeries.name,
                        values: fallbackSeries.values,
                        xValues: fallbackSeries.xValues,
                        yValues: [],
                        chartType: null,
                        smooth: null,
                        trendline: null,
                        errorBars: null,
                        axisGroup: null,
                        source: 'dataRange'
                    });
                }
            }

            // Get chart title
            let chartTitleText = null;
            try {
                const titleObj = gcChart.title();
                if (titleObj) {
                    if (typeof titleObj === 'string') {
                        chartTitleText = titleObj;
                    } else if (titleObj.text) {
                        chartTitleText = titleObj.text;
                    }
                }
            } catch (e) {}

            // Extract axis properties from chart axes
            let xAxisTitle = null, yAxisTitle = null;
            let xAxisMin = null, xAxisMax = null;
            let yAxisMin = null, yAxisMax = null;
            let yAxisScale = null, yAxisDisplayUnit = null, yAxisMajorUnit = null;
            let hasSecondaryAxis = false;
            let legendVisible = false, legendPosition = null;

            try {
                const axes = gcChart.axes();
                if (axes) {
                    // Primary category axis (X)
                    const catAxis = axes.get(0);
                    if (catAxis) {
                        const catTitle = catAxis.title;
                        if (catTitle && catTitle.text) xAxisTitle = catTitle.text;
                        if (catAxis.scaling) {
                            xAxisMin = catAxis.scaling.min;
                            xAxisMax = catAxis.scaling.max;
                        }
                    }

                    // Primary value axis (Y)
                    const valAxis = axes.get(1);
                    if (valAxis) {
                        const valTitle = valAxis.title;
                        if (valTitle && valTitle.text) yAxisTitle = valTitle.text;
                        if (valAxis.scaling) {
                            yAxisMin = valAxis.scaling.min;
                            yAxisMax = valAxis.scaling.max;
                            if (valAxis.scaling.logBase) yAxisScale = 'logarithmic';
                        }
                        if (valAxis.displayUnit) yAxisDisplayUnit = valAxis.displayUnit;
                        if (valAxis.majorUnit !== undefined) yAxisMajorUnit = valAxis.majorUnit;
                    }

                    // Check for secondary axes
                    const secValAxis = axes.get(3);
                    const secCatAxis = axes.get(2);
                    if (secValAxis || secCatAxis) {
                        hasSecondaryAxis = true;
                    }
                }
            } catch (e) {}

            // Check series for secondary axis
            for (const s of seriesData) {
                if (s.axisGroup === 1) { hasSecondaryAxis = true; break; }
            }

            // For combo charts (type 0), having different series chart types implies dual axis
            if (chartType === 0 && seriesData.length >= 2) {
                const seriesTypes = new Set(seriesData.map(s => s.chartType).filter(t => t !== null));
                if (seriesTypes.size > 1) {
                    hasSecondaryAxis = true;
                }
            }

            // Legend
            try {
                const legend = gcChart.legend();
                if (legend) {
                    legendVisible = legend.visible !== false;
                    legendPosition = legend.position || null;
                }
            } catch (e) {}

            // Build flat property map for easy scoring
            allCharts.push({
                chartName: chartName,
                sheetName: sheetName,
                chartType: chartType,
                chartTypeName: getChartTypeName(chartType),
                title: chartTitleText,
                seriesCount: seriesData.length,
                series: seriesData,
                secondaryAxis: hasSecondaryAxis,
                "xAxis.title": xAxisTitle,
                "xAxis.min": xAxisMin,
                "xAxis.max": xAxisMax,
                "yAxis.title": yAxisTitle,
                "yAxis.min": yAxisMin,
                "yAxis.max": yAxisMax,
                "yAxis.scale": yAxisScale,
                "yAxis.displayUnit": yAxisDisplayUnit,
                "yAxis.majorUnit": yAxisMajorUnit,
                "legend.visible": legendVisible,
                "legend.position": legendPosition
            });
        }
    }

    console.log(JSON.stringify({
        totalCharts: allCharts.length,
        charts: allCharts
    }));

    function getChartTypeName(type) {
        const names = {
            0: "Combo", 1: "XYScatter", 2: "Radar", 3: "Doughnut", 8: "Area",
            9: "Line", 10: "Pie", 11: "Bubble", 12: "ColumnClustered",
            13: "ColumnStacked", 14: "ColumnStacked100", 18: "BarClustered",
            19: "BarStacked", 20: "BarStacked100", 24: "LineStacked",
            25: "LineStacked100", 26: "LineMarkers", 27: "LineMarkersStacked",
            28: "LineMarkersStacked100", 33: "XYScatterSmooth",
            34: "XYScatterSmoothNoMarkers", 35: "XYScatterLines",
            36: "XYScatterLinesNoMarkers", 37: "AreaStacked", 38: "AreaStacked100"
        };
        return names[type] || ("Unknown(" + type + ")");
    }

    function readSingleValue(sheetProxy, ref) {
        if (!ref || typeof ref !== 'string') return ref;
        let targetSheet = sheetProxy.originalSheet;
        let cellRef = ref;

        if (ref.includes('!')) {
            const parts = ref.split('!');
            let refSheetName = parts[0].replace(/^'|'$/g, '');
            cellRef = parts[1];
            const sheetCount = workbook.getSheetCount();
            for (let i = 0; i < sheetCount; i++) {
                const s = workbook.getSheet(i);
                if (s.getName() === refSheetName) {
                    targetSheet = s.originalSheet;
                    break;
                }
            }
        }

        cellRef = cellRef.replace(/\\$/g, '');
        const parsed = parseCell(cellRef);
        return targetSheet.getValue(parsed.row, parsed.col);
    }

    function readRangeValues(sheetProxy, rangeRef) {
        const values = [];
        let targetSheet = sheetProxy.originalSheet;
        let rangeStr = rangeRef;

        if (rangeRef.includes('!')) {
            const parts = rangeRef.split('!');
            let refSheetName = parts[0].replace(/^'|'$/g, '');
            rangeStr = parts[1];
            const sheetCount = workbook.getSheetCount();
            for (let i = 0; i < sheetCount; i++) {
                const s = workbook.getSheet(i);
                if (s.getName() === refSheetName) {
                    targetSheet = s.originalSheet;
                    break;
                }
            }
        }

        rangeStr = rangeStr.replace(/\\$/g, '');
        const rangeParts = rangeStr.split(':');
        const startCell = parseCell(rangeParts[0]);
        const endCell = rangeParts.length > 1 ? parseCell(rangeParts[1]) : startCell;

        for (let row = startCell.row; row <= endCell.row; row++) {
            for (let col = startCell.col; col <= endCell.col; col++) {
                values.push(targetSheet.getValue(row, col));
            }
        }
        return values;
    }

    function parseCell(cellRef) {
        const match = cellRef.match(/^([A-Z]+)(\\d+)$/);
        if (!match) throw new Error("Invalid cell reference: " + cellRef);
        let col = 0;
        for (let i = 0; i < match[1].length; i++) {
            col = col * 26 + (match[1].charCodeAt(i) - 64);
        }
        return { row: parseInt(match[2], 10) - 1, col: col - 1 };
    }

    function extractDataFromRange(sheetProxy, rangeRef) {
        let targetSheet = sheetProxy.originalSheet;
        let rangeStr = rangeRef;

        if (rangeRef.includes('!')) {
            const parts = rangeRef.split('!');
            let refSheetName = parts[0].replace(/^'|'$/g, '');
            rangeStr = parts[1];
            const sheetCount = workbook.getSheetCount();
            for (let i = 0; i < sheetCount; i++) {
                const s = workbook.getSheet(i);
                if (s.getName() === refSheetName) {
                    targetSheet = s.originalSheet;
                    break;
                }
            }
        }

        rangeStr = rangeStr.replace(/\\$/g, '');
        const rangeParts = rangeStr.split(':');
        const startCell = parseCell(rangeParts[0]);
        const endCell = rangeParts.length > 1 ? parseCell(rangeParts[1]) : startCell;

        const numCols = endCell.col - startCell.col + 1;
        const numRows = endCell.row - startCell.row + 1;
        const series = [];

        const xValues = [];
        for (let row = startCell.row + 1; row <= endCell.row; row++) {
            xValues.push(targetSheet.getValue(row, startCell.col));
        }

        for (let col = startCell.col + 1; col <= endCell.col; col++) {
            const seriesName = targetSheet.getValue(startCell.row, col);
            const values = [];
            for (let row = startCell.row + 1; row <= endCell.row; row++) {
                values.push(targetSheet.getValue(row, col));
            }
            series.push({
                name: seriesName,
                values: values,
                xValues: xValues
            });
        }

        return { series, xValues, numRows: numRows - 1, numCols: numCols - 1 };
    }
}
"""


# =============================================================================
# EXTRACTION FUNCTION
# =============================================================================


def extract_chart_data(
    xlsx_path: Path,
    server_url: str | None = None,
    quiet: bool = False,
) -> dict:
    """Extract all chart data from an Excel file.

    Args:
        xlsx_path: Path to the Excel file to extract charts from
        server_url: Optional headless SpreadJS server URL (defaults to HEADLESS_SERVER)
        quiet: If True, suppress session ID logging

    Returns:
        Dictionary with structure:
        {
            "totalCharts": int,
            "charts": [
                {
                    "chartName": str,
                    "sheetName": str,
                    "chartType": int,
                    "chartTypeName": str,
                    "title": str | None,
                    "seriesCount": int,
                    "series": [...],
                    "secondaryAxis": bool,
                    "xAxis.title": str | None,
                    "xAxis.min": float | None,
                    "xAxis.max": float | None,
                    "yAxis.title": str | None,
                    "yAxis.min": float | None,
                    "yAxis.max": float | None,
                    "yAxis.scale": str | None,
                    "yAxis.displayUnit": str | None,
                    "yAxis.majorUnit": float | None,
                    "legend.visible": bool,
                    "legend.position": str | None,
                },
                ...
            ]
        }

        On error, returns: {"error": str, "totalCharts": 0, "charts": []}
    """
    config = WorkbookClientConfig(
        base_url=server_url or HEADLESS_SERVER,
        spreadsheet_type="headless-spreadjs",
    )

    with config.create_client() as client:
        if not quiet:
            print(f"  Session: {client.session_id}")
        client.upload_file(str(xlsx_path))
        time.sleep(0.5)  # Shorter wait for headless server

        output = client.execute(GET_CHART_CODE, timeout=60)
        if output:
            # Handle different response formats from proxy adapter
            result = output if isinstance(output, str) else str(output)
            result = result.strip()

            # The proxy adapter returns: "✅ Code executed successfully\nConsole logs: {json}"
            # We need to extract the JSON from the console logs
            if "Console logs:" in result:
                # Find the JSON after "Console logs:"
                console_start = result.find("Console logs:")
                if console_start != -1:
                    json_part = result[console_start + len("Console logs:") :].strip()
                    # The JSON might be followed by other output, find the JSON object
                    if json_part.startswith("{"):
                        # Find the end of the JSON object
                        brace_count = 0
                        end_idx = 0
                        for i, c in enumerate(json_part):
                            if c == "{":
                                brace_count += 1
                            elif c == "}":
                                brace_count -= 1
                                if brace_count == 0:
                                    end_idx = i + 1
                                    break
                        if end_idx > 0:
                            result = json_part[:end_idx]
            # Also handle direct JSON response
            elif result.startswith("{"):
                pass  # result is already JSON
            else:
                return {
                    "error": f"Unexpected output format: {result[:200]}",
                    "totalCharts": 0,
                    "charts": [],
                }

            return json.loads(result)

    return {"error": "No output", "totalCharts": 0, "charts": []}
