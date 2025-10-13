"use client";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import {
  ResizableHandle,
  ResizablePanel,
  ResizablePanelGroup,
} from "@/components/ui/resizable";
import { MODEL_NAMES } from "@/lib/constants/models";
import { devLog } from "@/lib/logger";
import {
  BarChart3,
  ChevronDown,
  Download,
  ExternalLink,
  Filter,
  TrendingUp,
} from "lucide-react";
import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ErrorBar,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { BenchmarkRun, TestCase } from "./benchmark-types";
import { MODAL_API_BASE_URL } from "./benchmark-types";

interface ScoreDataPoint {
  // TaskDefinition fields
  request_id: string;
  original_task_id: string;
  task_id: string;
  task_description: string;
  spreadsheet_template_file: string;
  reference_data_files: string[];
  model: string;
  tags: string[];
  trial_number: number;
  num_verification_runs: number;
  verifier_run_number: number;
  // ScoreDataPoint specific fields
  score: number;
  timestamp: string;
  execution_time_ms: number | null;
  pr_link?: string | null;
  target_url?: string | null;
  golden_reason?: string | null;
  golden_file?: string | null;
  golden_query?: string | null;
  metadata: {
    created_at?: string;
    [key: string]: any;
  };
}

interface VisualizationResponse {
  data_points: ScoreDataPoint[];
  available_tags: string[];
  available_tasks: string[];
  available_models: string[];
}

interface ChartDataPoint {
  timestamp: string;
  score?: number;
  errorBar?: number | [number, number]; // Error distances: single value for symmetric, [lower, upper] for asymmetric
  count?: number;
  task?: string;
  [key: string]: number | string | number[] | undefined; // Dynamic keys for different tasks
}

// Helper function to extract base task name (removes _run_N suffix)
function getBaseTaskName(taskId: string): string {
  return taskId.replace(/_run_\d+$/i, "");
}

// Helper function to get valid scores only (>= 0)
function getValidScores(scores: number[]): number[] {
  return scores.filter((s) => s >= 0);
}

// Filter Panel Component
function FilterPanel({
  selectedTask,
  setSelectedTask,
  selectedModel,
  setSelectedModel,
  selectedTags,
  setSelectedTags,
  dateRange: _dateRange,
  setDateRange,
  daysBack: _daysBack,
  setDaysBack,
  selectedRunId,
  setSelectedRunId,
  availableRunIds,
  availableTasks,
  availableTags,
  availableModels,
  loading,
}: {
  selectedTask: string;
  setSelectedTask: (task: string) => void;
  selectedModel: string;
  setSelectedModel: (model: string) => void;
  selectedTags: string[];
  setSelectedTags: (tags: string[]) => void;
  dateRange: { from: string; to: string };
  setDateRange: (range: { from: string; to: string }) => void;
  daysBack: number;
  setDaysBack: (days: number) => void;
  selectedRunId: string;
  setSelectedRunId: (runId: string) => void;
  availableRunIds: string[];
  availableTasks: string[];
  availableTags: string[];
  availableModels: string[];
  loading: boolean;
}) {
  return (
    <div className="flex h-full flex-col border-l bg-white">
      <div className="border-b bg-gray-50 p-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Filter className="h-4 w-4 text-gray-600" />
            <h3 className="font-medium text-gray-900">Filters</h3>
          </div>
          {loading && (
            <div className="flex items-center gap-1">
              <div className="h-3 w-3 animate-spin rounded-full border-b-2 border-blue-600"></div>
              <span className="text-xs text-gray-500">Loading...</span>
            </div>
          )}
        </div>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto bg-gray-50/50 p-4">
        {/* Run ID Filter */}
        <div className="space-y-2">
          <Label htmlFor="run-id-select">Run ID (Specific Run)</Label>
          <div className="space-y-2">
            <input
              type="text"
              id="run-id-input"
              value={selectedRunId}
              onChange={(e) => setSelectedRunId(e.target.value)}
              placeholder="Type or paste run ID (e.g., benchmark_20250815_203232_316b96bf)"
              className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
            />
            <div className="relative">
              <select
                id="run-id-select"
                value={selectedRunId}
                onChange={(e) => setSelectedRunId(e.target.value)}
                className="w-full appearance-none rounded-md border border-gray-300 bg-white px-3 py-2 pr-8 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
              >
                <option value="">Select from available runs...</option>
                {availableRunIds.map((runId) => (
                  <option key={runId} value={runId}>
                    {runId}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>

        {/* Task Filter - Hidden when run_id is selected */}
        <div
          className={`space-y-2 ${selectedRunId ? "pointer-events-none opacity-50" : ""}`}
        >
          <Label htmlFor="task-select">Task</Label>
          <select
            id="task-select"
            value={selectedTask}
            onChange={(e) => setSelectedTask(e.target.value)}
            className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
          >
            <option value="all">All Tasks</option>
            {availableTasks.map((task) => (
              <option key={task} value={task}>
                {task.replace(/_/g, " ")}
              </option>
            ))}
          </select>
        </div>

        {/* Model Filter - Hidden when run_id is selected */}
        <div
          className={`space-y-2 ${selectedRunId ? "pointer-events-none opacity-50" : ""}`}
        >
          <Label htmlFor="model-select">Model</Label>
          <select
            id="model-select"
            value={selectedModel}
            onChange={(e) => setSelectedModel(e.target.value)}
            className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
          >
            <option value="all">All Models</option>
            {availableModels.map((model) => (
              <option key={model} value={model}>
                {model}
              </option>
            ))}
          </select>
        </div>

        {/* Quick Date Range Presets - Hidden when run_id is selected */}
        <div
          className={`space-y-2 ${selectedRunId ? "pointer-events-none opacity-50" : ""}`}
        >
          <Label>Quick Presets</Label>
          <div className="grid grid-cols-2 gap-2">
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                setDaysBack(1);
                setDateRange({ from: "", to: "" });
              }}
              className="text-xs"
            >
              24h
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                setDaysBack(7);
                setDateRange({ from: "", to: "" });
              }}
              className="text-xs"
            >
              7 days
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                setDaysBack(30);
                setDateRange({ from: "", to: "" });
              }}
              className="text-xs"
            >
              30 days
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                setDaysBack(90);
                setDateRange({ from: "", to: "" });
              }}
              className="text-xs"
            >
              90 days
            </Button>
          </div>
        </div>

        {/* Tag Filter */}
        <div className="space-y-2">
          <Label>Tags</Label>
          <div className="flex flex-wrap gap-1">
            {availableTags.map((tag) => (
              <button
                key={tag}
                onClick={() => {
                  if (selectedTags.includes(tag)) {
                    setSelectedTags(selectedTags.filter((t) => t !== tag));
                  } else {
                    setSelectedTags([...selectedTags, tag]);
                  }
                }}
                className={`rounded-full px-2 py-1 text-xs font-medium transition-colors ${
                  selectedTags.includes(tag)
                    ? "bg-blue-600 text-white"
                    : "bg-gray-200 text-gray-700 hover:bg-gray-300"
                }`}
              >
                {tag}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

interface BenchmarkVisualizationProps {
  initialTests: TestCase[];
  initialRuns: BenchmarkRun[];
}

export function ScoreVisualization({
  initialTests,
  initialRuns,
}: BenchmarkVisualizationProps) {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<VisualizationResponse | null>(null);
  const [chartData, setChartData] = useState<ChartDataPoint[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string>("");
  const [availableRunIds, setAvailableRunIds] = useState<string[]>([]);
  const [allAvailableTasks, setAllAvailableTasks] = useState<string[]>([]);
  const [allAvailableTags, setAllAvailableTags] = useState<string[]>([]);
  const [showAverageInBarChart, setShowAverageInBarChart] = useState(true);
  const [xAxisUnit, setXAxisUnit] = useState<"date" | "datetime">("date");
  const [errorBarMethod, setErrorBarMethod] = useState<
    "std" | "sem" | "ci95" | "iqr" | "minmax" | "mad"
  >("std");
  const [showAverageScores, setShowAverageScores] = useState(false);

  // Collapsible state for detailed results
  const [expandedTasks, setExpandedTasks] = useState<Set<string>>(new Set());
  const [expandedRuns, setExpandedRuns] = useState<Set<string>>(new Set());

  // Toggle functions for collapsible sections
  const toggleTask = (taskId: string) => {
    setExpandedTasks((prev) => {
      const newSet = new Set(prev);
      if (newSet.has(taskId)) {
        newSet.delete(taskId);
      } else {
        newSet.add(taskId);
      }
      return newSet;
    });
  };

  const toggleRun = (runKey: string) => {
    setExpandedRuns((prev) => {
      const newSet = new Set(prev);
      if (newSet.has(runKey)) {
        newSet.delete(runKey);
      } else {
        newSet.add(runKey);
      }
      return newSet;
    });
  };

  // Filter states
  const [selectedTask, setSelectedTask] = useState<string>("all");
  const [selectedTags, setSelectedTags] = useState<string[]>([]);
  const [selectedModel, setSelectedModel] = useState<string>("all");
  const [dateRange, setDateRange] = useState<{ from: string; to: string }>({
    from: "",
    to: "",
  });
  const [daysBack, setDaysBack] = useState(7);

  // Use initial props data instead of fetching again
  useEffect(() => {
    if (initialTests.length > 0) {
      // Extract unique task IDs
      const taskIds = [
        ...new Set(initialTests.map((test) => test.task_id)),
      ].sort();
      setAllAvailableTasks(taskIds);

      // Extract all unique tags
      const allTags = new Set<string>();
      initialTests.forEach((test) => {
        if (test.tags && Array.isArray(test.tags)) {
          test.tags.forEach((tag: string) => allTags.add(tag));
        }
      });
      setAllAvailableTags([...allTags].sort());
    }
  }, [initialTests]);

  useEffect(() => {
    if (initialRuns.length > 0) {
      // Extract unique run IDs
      const runIds = initialRuns.map((run) => run.run_id).filter(Boolean);
      setAvailableRunIds(runIds);
    }
  }, [initialRuns]);

  // Fetch data from the API
  const fetchData = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();

      if (selectedRunId) {
        params.append("run_id", selectedRunId);
        // When run_id is selected, only tags filter should apply
      } else {
        if (selectedTask !== "all") {
          params.append("task_id", selectedTask);
        }

        if (selectedModel !== "all") {
          params.append("model", selectedModel);
        }

        if (dateRange.from) {
          params.append("date_from", dateRange.from);
        }

        if (dateRange.to) {
          params.append("date_to", dateRange.to);
        }

        params.append("days_back", daysBack.toString());
      }

      // Tags can be applied regardless of run_id selection
      selectedTags.forEach((tag) => {
        params.append("tags", tag);
      });

      devLog(
        `🔵 Fetching visualization data with params: ${params.toString()}`,
      );
      const response = await fetch(
        `${MODAL_API_BASE_URL}/visualization/scores?${params.toString()}`,
      );

      if (!response.ok) {
        throw new Error("Failed to fetch visualization data");
      }

      const result: VisualizationResponse = await response.json();

      // Process data points to use base task names for both task_id and original_task_id
      const processedDataPoints = result.data_points.map((point) => ({
        ...point,
        task_id: getBaseTaskName(point.task_id),
        original_task_id: getBaseTaskName(point.original_task_id),
      }));

      const processedResult = {
        ...result,
        data_points: processedDataPoints,
        // Extract unique base task names for available_tasks
        available_tasks: [
          ...new Set(processedDataPoints.map((p) => p.original_task_id)),
        ].sort(),
      };

      setData(processedResult);

      devLog("🔵 Successful Response:", processedResult);
    } catch (error) {
      devLog("Error fetching visualization data:", error);
    } finally {
      setLoading(false);
    }
  };

  // Helper function to format timestamp based on selected unit
  const formatTimestamp = (timestamp: string, unit: typeof xAxisUnit) => {
    const date = new Date(timestamp);

    switch (unit) {
      case "datetime":
        return date.toLocaleString("en-US", {
          month: "short",
          day: "numeric",
          hour: "2-digit",
          minute: "2-digit",
        });
      case "date":
      default:
        return date.toLocaleDateString("en-US", {
          month: "short",
          day: "numeric",
          year:
            date.getFullYear() !== new Date().getFullYear()
              ? "numeric"
              : undefined,
        });
    }
  };

  // Process data points into chart format for line chart
  const processChartData = (dataPoints: ScoreDataPoint[]) => {
    // Sort data points by timestamp first
    const sortedPoints = [...dataPoints].sort(
      (a, b) =>
        new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime(),
    );

    // Check if all tasks are selected
    const isAllTasksSelected = selectedTask === "all";

    // Check if specific tags are selected - if so, show only a single aggregated line
    const hasSelectedTags = selectedTags.length > 0;

    // Check if we should show average scores (only when no filters selected)
    const shouldShowAverage =
      showAverageScores &&
      !hasSelectedTags &&
      !selectedRunId &&
      isAllTasksSelected;

    if (shouldShowAverage) {
      // Show single average line for all scores
      if (xAxisUnit === "date") {
        // Group by date and average all scores
        const groupedData: {
          [date: string]: { scores: number[]; originalTimestamp: string };
        } = {};

        sortedPoints.forEach((point) => {
          const dateKey = new Date(point.timestamp).toDateString();

          if (!groupedData[dateKey]) {
            groupedData[dateKey] = {
              scores: [],
              originalTimestamp: point.timestamp,
            };
          }

          // Only include valid scores
          if (point.score >= 0) {
            groupedData[dateKey].scores.push(point.score);
          }
        });

        // Calculate averages and format for chart with single "average" line
        const chartPoints: ChartDataPoint[] = Object.entries(groupedData)
          .map(([_, data]) => {
            const validScores = getValidScores(data.scores);
            const avgScore =
              validScores.length > 0
                ? validScores.reduce((a, b) => a + b, 0) / validScores.length
                : null;

            return {
              timestamp: formatTimestamp(data.originalTimestamp, xAxisUnit),
              _originalTimestamp: data.originalTimestamp,
              average:
                avgScore !== null ? Number(avgScore.toFixed(2)) : (null as any),
            };
          })
          .sort(
            (a, b) =>
              new Date(a._originalTimestamp as string).getTime() -
              new Date(b._originalTimestamp as string).getTime(),
          );

        setChartData(chartPoints);
      } else {
        // Show individual timestamps for datetime
        const allTimestamps = [
          ...new Set(sortedPoints.map((p) => p.timestamp)),
        ].sort();

        // Create a map of timestamp -> scores array for averaging
        const dataMap: { [timestamp: string]: number[] } = {};

        sortedPoints.forEach((point) => {
          if (!dataMap[point.timestamp]) {
            dataMap[point.timestamp] = [];
          }
          // Only include valid scores
          if (point.score >= 0) {
            dataMap[point.timestamp].push(point.score);
          }
        });

        // Create chart points with single aggregated average score
        const chartPoints: ChartDataPoint[] = allTimestamps.map((timestamp) => {
          const scores = dataMap[timestamp] || [];
          const validScores = getValidScores(scores);
          const avgScore =
            validScores.length > 0
              ? validScores.reduce((a, b) => a + b, 0) / validScores.length
              : null;

          return {
            timestamp: formatTimestamp(timestamp, xAxisUnit),
            _originalTimestamp: timestamp,
            average:
              avgScore !== null ? Number(avgScore.toFixed(2)) : (null as any),
          };
        });

        setChartData(chartPoints);
      }
    } else if (hasSelectedTags) {
      // Show single aggregated line for selected tags
      if (xAxisUnit === "date") {
        // Group by date and average all scores for selected tags
        const groupedData: {
          [date: string]: { scores: number[]; originalTimestamp: string };
        } = {};

        sortedPoints.forEach((point) => {
          const dateKey = new Date(point.timestamp).toDateString();

          if (!groupedData[dateKey]) {
            groupedData[dateKey] = {
              scores: [],
              originalTimestamp: point.timestamp,
            };
          }

          // Only include valid scores
          if (point.score >= 0) {
            groupedData[dateKey].scores.push(point.score);
          }
        });

        // Calculate averages and format for chart with single "score" line
        const chartPoints: ChartDataPoint[] = Object.entries(groupedData)
          .map(([_, data]) => {
            const validScores = getValidScores(data.scores);
            const avgScore =
              validScores.length > 0
                ? validScores.reduce((a, b) => a + b, 0) / validScores.length
                : null;

            return {
              timestamp: formatTimestamp(data.originalTimestamp, xAxisUnit),
              _originalTimestamp: data.originalTimestamp,
              score:
                avgScore !== null ? Number(avgScore.toFixed(2)) : (null as any),
            };
          })
          .sort(
            (a, b) =>
              new Date(a._originalTimestamp as string).getTime() -
              new Date(b._originalTimestamp as string).getTime(),
          );

        setChartData(chartPoints);
      } else {
        // Show individual timestamps for datetime
        const allTimestamps = [
          ...new Set(sortedPoints.map((p) => p.timestamp)),
        ].sort();

        // Create a map of timestamp -> scores array for averaging
        const dataMap: { [timestamp: string]: number[] } = {};

        sortedPoints.forEach((point) => {
          if (!dataMap[point.timestamp]) {
            dataMap[point.timestamp] = [];
          }
          // Only include valid scores
          if (point.score >= 0) {
            dataMap[point.timestamp].push(point.score);
          }
        });

        // Create chart points with single aggregated score
        const chartPoints: ChartDataPoint[] = allTimestamps.map((timestamp) => {
          const scores = dataMap[timestamp] || [];
          const validScores = getValidScores(scores);
          const avgScore =
            validScores.length > 0
              ? validScores.reduce((a, b) => a + b, 0) / validScores.length
              : null;

          return {
            timestamp: formatTimestamp(timestamp, xAxisUnit),
            _originalTimestamp: timestamp,
            score:
              avgScore !== null ? Number(avgScore.toFixed(2)) : (null as any),
          };
        });

        setChartData(chartPoints);
      }
    } else if (isAllTasksSelected) {
      // Original behavior - group by tags when all tasks are selected and no specific tags filtered
      if (xAxisUnit === "date") {
        // Group by date and average scores by tag
        const groupedData: {
          [date: string]: {
            tags: { [tag: string]: number[] };
            originalTimestamp: string;
          };
        } = {};

        sortedPoints.forEach((point) => {
          const dateKey = new Date(point.timestamp).toDateString();

          if (!groupedData[dateKey]) {
            groupedData[dateKey] = {
              tags: {},
              originalTimestamp: point.timestamp,
            };
          }

          // Add score to each tag this point belongs to (only if score >= 0)
          if (point.score >= 0) {
            point.tags.forEach((tag) => {
              if (!groupedData[dateKey].tags[tag]) {
                groupedData[dateKey].tags[tag] = [];
              }
              groupedData[dateKey].tags[tag].push(point.score);
            });
          }
        });

        // Calculate averages and format for chart
        const chartPoints: ChartDataPoint[] = Object.entries(groupedData)
          .map(([_, data]) => {
            const point: ChartDataPoint = {
              timestamp: formatTimestamp(data.originalTimestamp, xAxisUnit),
              _originalTimestamp: data.originalTimestamp,
            };

            Object.entries(data.tags).forEach(([tag, scores]) => {
              const validScores = getValidScores(scores);
              if (validScores.length > 0) {
                const avgScore =
                  validScores.reduce((a, b) => a + b, 0) / validScores.length;
                point[tag] = Number(avgScore.toFixed(2));
              } else {
                point[tag] = null as any;
              }
            });

            return point;
          })
          .sort(
            (a, b) =>
              new Date(a._originalTimestamp as string).getTime() -
              new Date(b._originalTimestamp as string).getTime(),
          );

        setChartData(chartPoints);
      } else {
        // Show individual timestamps for datetime
        const allTimestamps = [
          ...new Set(sortedPoints.map((p) => p.timestamp)),
        ].sort();

        // Create a map of timestamp -> tag -> scores array
        const dataMap: { [timestamp: string]: { [tag: string]: number[] } } =
          {};

        sortedPoints.forEach((point) => {
          if (!dataMap[point.timestamp]) {
            dataMap[point.timestamp] = {};
          }

          // Add score to each tag this point belongs to (only if score >= 0)
          if (point.score >= 0) {
            point.tags.forEach((tag) => {
              if (!dataMap[point.timestamp][tag]) {
                dataMap[point.timestamp][tag] = [];
              }
              dataMap[point.timestamp][tag].push(point.score);
            });
          }
        });

        // Get all unique tags
        const allTags = [...new Set(sortedPoints.flatMap((p) => p.tags))];

        // Create chart points with averaged scores per tag
        const chartPoints: ChartDataPoint[] = allTimestamps.map((timestamp) => {
          const point: ChartDataPoint = {
            timestamp: formatTimestamp(timestamp, xAxisUnit),
            _originalTimestamp: timestamp,
          };

          // Add averaged scores for each tag
          allTags.forEach((tag) => {
            if (dataMap[timestamp] && dataMap[timestamp][tag]) {
              const scores = dataMap[timestamp][tag];
              const validScores = getValidScores(scores);
              if (validScores.length > 0) {
                const avgScore =
                  validScores.reduce((a, b) => a + b, 0) / validScores.length;
                point[tag] = Number(avgScore.toFixed(2));
              } else {
                point[tag] = null as any;
              }
            } else {
              point[tag] = null as any;
            }
          });

          return point;
        });

        setChartData(chartPoints);
      }
    } else {
      // Original behavior - group by tasks
      if (xAxisUnit === "date") {
        // Group by date and average scores
        const groupedData: {
          [date: string]: {
            tasks: { [task: string]: number[] };
            originalTimestamp: string;
          };
        } = {};

        sortedPoints.forEach((point) => {
          const dateKey = new Date(point.timestamp).toDateString();

          if (!groupedData[dateKey]) {
            groupedData[dateKey] = {
              tasks: {},
              originalTimestamp: point.timestamp,
            };
          }

          // Only add valid scores (>= 0)
          if (point.score >= 0) {
            if (!groupedData[dateKey].tasks[point.task_id]) {
              groupedData[dateKey].tasks[point.task_id] = [];
            }
            groupedData[dateKey].tasks[point.task_id].push(point.score);
          }
        });

        // Calculate averages and format for chart
        const chartPoints: ChartDataPoint[] = Object.entries(groupedData)
          .map(([_, data]) => {
            const point: ChartDataPoint = {
              timestamp: formatTimestamp(data.originalTimestamp, xAxisUnit),
              _originalTimestamp: data.originalTimestamp,
            };

            Object.entries(data.tasks).forEach(([taskId, scores]) => {
              const validScores = getValidScores(scores);
              if (validScores.length > 0) {
                const avgScore =
                  validScores.reduce((a, b) => a + b, 0) / validScores.length;
                point[taskId] = Number(avgScore.toFixed(2));
              } else {
                point[taskId] = null as any;
              }
            });

            return point;
          })
          .sort(
            (a, b) =>
              new Date(a._originalTimestamp as string).getTime() -
              new Date(b._originalTimestamp as string).getTime(),
          );

        setChartData(chartPoints);
      } else {
        // Show individual timestamps for datetime
        // Get all unique timestamps to ensure continuous lines
        const allTimestamps = [
          ...new Set(sortedPoints.map((p) => p.timestamp)),
        ].sort();

        // Create a map of timestamp -> task -> scores array for averaging
        const dataMap: { [timestamp: string]: { [task: string]: number[] } } =
          {};

        sortedPoints.forEach((point) => {
          // Only include valid scores (>= 0)
          if (point.score >= 0) {
            if (!dataMap[point.timestamp]) {
              dataMap[point.timestamp] = {};
            }
            // Collect scores for averaging if multiple exist
            if (!dataMap[point.timestamp][point.task_id]) {
              dataMap[point.timestamp][point.task_id] = [];
            }
            dataMap[point.timestamp][point.task_id].push(point.score);
          }
        });

        // Get all unique tasks
        const allTasks = [...new Set(sortedPoints.map((p) => p.task_id))];

        // Create chart points with null values for missing data to maintain line continuity
        const chartPoints: ChartDataPoint[] = allTimestamps.map((timestamp) => {
          const point: ChartDataPoint = {
            timestamp: formatTimestamp(timestamp, xAxisUnit),
            _originalTimestamp: timestamp,
          };

          // Add scores for each task, using null for missing values
          allTasks.forEach((taskId) => {
            if (dataMap[timestamp] && dataMap[timestamp][taskId]) {
              const scores = dataMap[timestamp][taskId];
              const validScores = getValidScores(scores);
              if (validScores.length > 0) {
                const avgScore =
                  validScores.reduce((a, b) => a + b, 0) / validScores.length;
                point[taskId] = Number(avgScore.toFixed(2));
              } else {
                point[taskId] = null as any;
              }
            } else {
              // Use null to break the line, or previous value to continue it
              // Using null will create gaps in the line where there's no data
              point[taskId] = null as any;
            }
          });

          return point;
        });

        setChartData(chartPoints);
      }
    }
  };

  // Helper function to calculate standard deviation
  const calculateStandardDeviation = (values: number[]): number => {
    if (values.length === 0) return 0;
    const mean = values.reduce((sum, val) => sum + val, 0) / values.length;
    const squaredDiffs = values.map((val) => Math.pow(val - mean, 2));
    const avgSquaredDiff =
      squaredDiffs.reduce((sum, val) => sum + val, 0) / values.length;
    return Math.sqrt(avgSquaredDiff);
  };

  // Helper function to calculate median
  const calculateMedian = (values: number[]): number => {
    if (values.length === 0) return 0;
    const sorted = [...values].sort((a, b) => a - b);
    const mid = Math.floor(sorted.length / 2);
    return sorted.length % 2
      ? sorted[mid]
      : (sorted[mid - 1] + sorted[mid]) / 2;
  };

  // Helper function to calculate percentile
  const calculatePercentile = (
    values: number[],
    percentile: number,
  ): number => {
    if (values.length === 0) return 0;
    const sorted = [...values].sort((a, b) => a - b);
    const index = (percentile / 100) * (sorted.length - 1);
    const lower = Math.floor(index);
    const upper = Math.ceil(index);
    const weight = index % 1;
    return sorted[lower] * (1 - weight) + sorted[upper] * weight;
  };

  // Calculate error bars based on selected method - returns error distances, not absolute values
  const calculateErrorBars = (
    values: number[],
    mean: number,
    method: typeof errorBarMethod,
  ): number | [number, number] => {
    if (values.length <= 1) {
      return 0; // No error for single value
    }

    switch (method) {
      case "std": {
        // Standard Deviation - symmetric error
        const stdDev = calculateStandardDeviation(values);
        return stdDev;
      }

      case "sem": {
        // Standard Error of the Mean - symmetric error
        const stdDev = calculateStandardDeviation(values);
        const sem = stdDev / Math.sqrt(values.length);
        return sem;
      }

      case "ci95": {
        // 95% Confidence Interval using t-distribution - symmetric error
        const stdDev = calculateStandardDeviation(values);
        const sem = stdDev / Math.sqrt(values.length);
        // t-values for 95% CI (approximation for small samples) - indexed by degrees of freedom
        const tValues: { [key: number]: number } = {
          1: 12.706,
          2: 4.303,
          3: 3.182,
          4: 2.776,
          5: 2.571,
          6: 2.447,
          7: 2.365,
          8: 2.306,
          9: 2.262,
        };
        const df = values.length - 1;
        const tValue = df <= 9 ? tValues[df] || 2.0 : 1.96;
        const margin = tValue * sem;
        return margin;
      }

      case "iqr": {
        // Interquartile Range - asymmetric error (distances from mean to q1/q3)
        const q1 = calculatePercentile(values, 25);
        const q3 = calculatePercentile(values, 75);
        const lowerDistance = Math.abs(mean - q1);
        const upperDistance = Math.abs(q3 - mean);
        return [lowerDistance, upperDistance];
      }

      case "minmax": {
        // Min-Max Range - asymmetric error (distances from mean to min/max)
        const min = Math.min(...values);
        const max = Math.max(...values);
        const lowerDistance = Math.abs(mean - min);
        const upperDistance = Math.abs(max - mean);
        return [lowerDistance, upperDistance];
      }

      case "mad": {
        // Median Absolute Deviation - symmetric error
        const median = calculateMedian(values);
        const deviations = values.map((v) => Math.abs(v - median));
        const mad = calculateMedian(deviations);
        // Scale factor for normal distribution approximation
        const scaledMAD = mad * 1.4826;
        return scaledMAD;
      }

      default:
        // Fallback to standard deviation
        const stdDev = calculateStandardDeviation(values);
        return stdDev;
    }
  };

  // Export simple CSV with just timestamp and average score
  const exportSimpleCSV = () => {
    if (!data || data.data_points.length === 0 || chartData.length === 0)
      return;

    // Build CSV content with 2 columns: timestamp and average score
    const headers = ["Timestamp", "Average Score"];
    const rows: string[][] = [];

    chartData.forEach((point) => {
      // For single tag filtering, use the 'score' field
      if (selectedTags.length > 0) {
        if (point.score !== null && point.score !== undefined) {
          rows.push([point.timestamp, point.score.toString()]);
        }
      } else {
        // For multiple tags/tasks, find the first non-null score value
        const scoreKey = Object.keys(point).find(
          (key) =>
            key !== "timestamp" &&
            key !== "_originalTimestamp" &&
            key !== "count" &&
            key !== "task" &&
            point[key] !== null &&
            point[key] !== undefined,
        );

        if (
          scoreKey &&
          point[scoreKey] !== null &&
          point[scoreKey] !== undefined
        ) {
          rows.push([point.timestamp, (point[scoreKey] as number).toString()]);
        }
      }
    });

    // Convert to CSV string
    const csvContent = [
      headers.join(","),
      ...rows.map((row) => row.map((cell) => `"${cell}"`).join(",")),
    ].join("\n");

    // Create blob and trigger download
    const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
    const link = document.createElement("a");
    const url = URL.createObjectURL(blob);

    // Generate filename with context and timestamp
    const timestamp = new Date()
      .toISOString()
      .replace(/[:.]/g, "-")
      .slice(0, -5);
    const tagContext =
      selectedTags.length > 0 ? `_${selectedTags.join("-")}` : "";
    const taskContext = selectedTask !== "all" ? `_${selectedTask}` : "";
    const filename = `scores${tagContext}${taskContext}_${timestamp}.csv`;

    link.setAttribute("href", url);
    link.setAttribute("download", filename);
    link.style.visibility = "hidden";
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);

    // Clean up the URL
    URL.revokeObjectURL(url);
  };

  // Export data to CSV for the selected run
  const exportToCSV = () => {
    if (!selectedRunId || !data || data.data_points.length === 0) return;

    // Group data points by task and trial
    const taskData: {
      [taskId: string]: {
        avgScore: number;
        trialScores: { [trialNum: number]: number };
      };
    } = {};

    // Find the maximum trial number across all tasks
    let maxTrialNum = 0;

    // Process data points
    data.data_points.forEach((point) => {
      const taskId = point.original_task_id || point.task_id;
      const trialNum = point.trial_number || 0;

      if (trialNum > maxTrialNum) {
        maxTrialNum = trialNum;
      }

      if (!taskData[taskId]) {
        taskData[taskId] = {
          avgScore: 0,
          trialScores: {},
        };
      }

      // Group scores by trial for averaging
      if (!taskData[taskId].trialScores[trialNum]) {
        taskData[taskId].trialScores[trialNum] = 0;
      }
    });

    // Calculate averages for each task and trial
    Object.keys(taskData).forEach((taskId) => {
      const taskPoints = data.data_points.filter(
        (p) => (p.original_task_id || p.task_id) === taskId,
      );

      // Calculate overall average for the task
      const validScores = getValidScores(taskPoints.map((p) => p.score));
      taskData[taskId].avgScore =
        validScores.length > 0
          ? validScores.reduce((sum, s) => sum + s, 0) / validScores.length
          : 0;

      // Calculate average for each trial
      for (let trialNum = 0; trialNum <= maxTrialNum; trialNum++) {
        const trialPoints = taskPoints.filter(
          (p) => (p.trial_number || 0) === trialNum,
        );
        const trialScores = getValidScores(trialPoints.map((p) => p.score));

        taskData[taskId].trialScores[trialNum] =
          trialScores.length > 0
            ? trialScores.reduce((sum, s) => sum + s, 0) / trialScores.length
            : NaN; // Use NaN for missing data, will be shown as empty in CSV
      }
    });

    // Build CSV content
    const headers = ["Task Name", "Avg Score"];
    for (let i = 0; i <= maxTrialNum; i++) {
      headers.push(`Avg Trial ${i + 1} Score`);
    }

    const rows: string[][] = [];
    Object.entries(taskData)
      .sort(([a], [b]) => a.localeCompare(b)) // Sort tasks alphabetically
      .forEach(([taskId, data]) => {
        const row = [taskId, data.avgScore.toFixed(2)];

        for (let i = 0; i <= maxTrialNum; i++) {
          const score = data.trialScores[i];
          row.push(isNaN(score) ? "" : score.toFixed(2));
        }

        rows.push(row);
      });

    // Convert to CSV string
    const csvContent = [
      headers.join(","),
      ...rows.map((row) => row.map((cell) => `"${cell}"`).join(",")),
    ].join("\n");

    // Create blob and trigger download
    const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
    const link = document.createElement("a");
    const url = URL.createObjectURL(blob);

    // Generate filename with run ID and timestamp
    const timestamp = new Date()
      .toISOString()
      .replace(/[:.]/g, "-")
      .slice(0, -5);
    const filename = `benchmark_results_${selectedRunId}_${timestamp}.csv`;

    link.setAttribute("href", url);
    link.setAttribute("download", filename);
    link.style.visibility = "hidden";
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);

    // Clean up the URL
    URL.revokeObjectURL(url);
  };

  // Process data points into bar chart format for specific run_id
  const processBarChartData = (dataPoints: ScoreDataPoint[]) => {
    // Group by original_benchmark (task)
    const benchmarkGroups: { [benchmark: string]: ScoreDataPoint[] } = {};

    dataPoints.forEach((point) => {
      const benchmark = point.original_task_id || "Unknown";
      if (!benchmarkGroups[benchmark]) {
        benchmarkGroups[benchmark] = [];
      }
      benchmarkGroups[benchmark].push(point);
    });

    // Format for bar chart
    const chartPoints: ChartDataPoint[] = [];

    if (showAverageInBarChart) {
      // Show average scores per task with error bars for multiple verifications
      Object.entries(benchmarkGroups).forEach(([benchmark, points]) => {
        // Get all valid scores directly (not grouped by run_id)
        const allValidScores = points
          .filter((point) => point.score >= 0)
          .map((point) => point.score);

        if (allValidScores.length === 0) {
          // Skip tasks with no valid scores
          return;
        }

        // Calculate overall average
        const avgScore =
          allValidScores.reduce((sum, s) => sum + s, 0) / allValidScores.length;

        // Calculate error bars using selected method from all valid scores
        const errorBars =
          allValidScores.length > 1
            ? calculateErrorBars(allValidScores, avgScore, errorBarMethod)
            : 0;

        chartPoints.push({
          timestamp: benchmark,
          score: Number(avgScore.toFixed(2)),
          errorBar: allValidScores.length > 1 ? errorBars : undefined,
          count: points.length,
        });
      });
    } else {
      // Show all individual runs with error bars for multiple verifications
      Object.entries(benchmarkGroups).forEach(([benchmark, points]) => {
        // Group by trial_number to show error bars across verifications
        const trialGroups: { [key: string]: ScoreDataPoint[] } = {};

        points.forEach((point) => {
          const trialNum = point.trial_number || 0;
          const key = `${benchmark}_trial_${trialNum}`;
          if (!trialGroups[key]) {
            trialGroups[key] = [];
          }
          trialGroups[key].push(point);
        });

        // For each trial, calculate average and error bars across verifications
        Object.entries(trialGroups).forEach(([, trialPoints]) => {
          const scores = trialPoints.map((p) => p.score);
          const validScores = getValidScores(scores);

          // Skip if no valid scores
          if (validScores.length === 0) return;

          const avgScore =
            validScores.reduce((sum, s) => sum + s, 0) / validScores.length;
          const trialNum = trialPoints[0].trial_number || 0;

          // Calculate error bars using selected method
          const errorBars =
            validScores.length > 1
              ? calculateErrorBars(validScores, avgScore, errorBarMethod)
              : 0;

          chartPoints.push({
            timestamp: `${benchmark} (Trial ${trialNum})`,
            score: Number(avgScore.toFixed(2)),
            errorBar: validScores.length > 1 ? errorBars : undefined,
            task: trialPoints[0].task_id,
          });
        });
      });
    }

    setChartData(chartPoints);
  };

  // Auto-fetch when filters change (including initial load)
  useEffect(() => {
    fetchData();
  }, [
    selectedTask,
    selectedModel,
    selectedTags,
    selectedRunId,
    dateRange,
    daysBack,
  ]);

  // Process data when it changes or when view mode changes
  useEffect(() => {
    if (!data) return;

    if (selectedRunId) {
      processBarChartData(data.data_points);
    } else {
      processChartData(data.data_points);
    }
  }, [
    data,
    selectedRunId,
    showAverageInBarChart,
    errorBarMethod,
    xAxisUnit,
    selectedTask,
    showAverageScores,
  ]);

  // Get unique task IDs from chart data for dynamic line rendering
  const getTaskIds = (): string[] => {
    if (chartData.length === 0) return [];
    const allKeys = new Set<string>();
    chartData.forEach((point) => {
      Object.keys(point).forEach((key) => {
        if (
          key !== "timestamp" &&
          key !== "_originalTimestamp" &&
          key !== "count" &&
          key !== "task"
        ) {
          allKeys.add(key);
        }
      });
    });
    return Array.from(allKeys);
  };

  // Color palette for different tasks
  const getTaskColor = (index: number): string => {
    const colors = [
      "#3B82F6", // blue
      "#10B981", // green
      "#F59E0B", // amber
      "#EF4444", // red
      "#8B5CF6", // violet
      "#EC4899", // pink
      "#14B8A6", // teal
      "#F97316", // orange
      "#6366F1", // indigo
      "#84CC16", // lime
    ];
    return colors[index % colors.length];
  };

  // Custom tooltip component
  const CustomTooltip = ({ active, payload, label }: any) => {
    if (active && payload && payload.length) {
      return (
        <div className="rounded-lg border border-gray-200 bg-white p-3 shadow-lg">
          <p className="mb-2 text-sm font-semibold">{label}</p>
          {payload.map((entry: any, index: number) => (
            <div key={index} className="flex items-center gap-2 text-xs">
              <div
                className="h-3 w-3 rounded-full"
                style={{ backgroundColor: entry.color }}
              />
              <span className="font-medium">{entry.name}:</span>
              <span>{entry.value.toFixed(2)}</span>
            </div>
          ))}
        </div>
      );
    }
    return null;
  };

  if (loading && !data) {
    return (
      <div className="flex h-96 items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-b-2 border-blue-600"></div>
      </div>
    );
  }

  return (
    <ResizablePanelGroup direction="horizontal" className="h-full w-full">
      <ResizablePanel defaultSize={75} minSize={50}>
        <div className="h-full overflow-y-auto bg-gray-50">
          <div className="space-y-6 p-6">
            {/* Chart Card */}
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle className="flex items-center gap-2">
                    {selectedRunId ? (
                      <>
                        <BarChart3 className="h-5 w-5" />
                        Benchmark Scores for Run: {selectedRunId}
                      </>
                    ) : (
                      <>
                        <TrendingUp className="h-5 w-5" />
                        Score Trends Over Time
                      </>
                    )}
                  </CardTitle>
                  <div className="flex items-center gap-4">
                    {!selectedRunId && (
                      <>
                        <div className="flex items-center gap-2">
                          <Label htmlFor="x-axis-unit" className="text-sm">
                            X-Axis:
                          </Label>
                          <select
                            id="x-axis-unit"
                            value={xAxisUnit}
                            onChange={(e) =>
                              setXAxisUnit(e.target.value as typeof xAxisUnit)
                            }
                            className="rounded border border-gray-300 px-2 py-1 text-sm"
                          >
                            <option value="date">Date</option>
                            <option value="datetime">Date & Time</option>
                          </select>
                        </div>
                        {chartData.length > 0 && (
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={exportSimpleCSV}
                            className="flex items-center gap-2"
                          >
                            <Download className="h-4 w-4" />
                            Export CSV
                          </Button>
                        )}
                      </>
                    )}
                    {selectedRunId && (
                      <>
                        <div className="flex items-center gap-2">
                          <Label htmlFor="chart-mode" className="text-sm">
                            View:
                          </Label>
                          <select
                            id="chart-mode"
                            value={showAverageInBarChart ? "average" : "all"}
                            onChange={(e) =>
                              setShowAverageInBarChart(
                                e.target.value === "average",
                              )
                            }
                            className="rounded border border-gray-300 px-2 py-1 text-sm"
                          >
                            <option value="average">Average</option>
                            <option value="all">All Runs</option>
                          </select>
                        </div>
                        <div className="flex items-center gap-2">
                          <Label htmlFor="error-bar-method" className="text-sm">
                            Error Bars:
                          </Label>
                          <select
                            id="error-bar-method"
                            value={errorBarMethod}
                            onChange={(e) =>
                              setErrorBarMethod(
                                e.target.value as typeof errorBarMethod,
                              )
                            }
                            className="rounded border border-gray-300 px-2 py-1 text-sm"
                            title="Method for calculating error bars"
                          >
                            <option
                              value="std"
                              title="Standard Deviation - Shows data spread"
                            >
                              Std Dev
                            </option>
                            <option
                              value="sem"
                              title="Standard Error - Shows precision of mean"
                            >
                              Std Error
                            </option>
                            <option
                              value="ci95"
                              title="95% Confidence Interval - Statistical confidence"
                            >
                              95% CI
                            </option>
                            <option
                              value="iqr"
                              title="Interquartile Range - Robust to outliers"
                            >
                              IQR
                            </option>
                            <option
                              value="minmax"
                              title="Min-Max Range - Full data spread"
                            >
                              Min-Max
                            </option>
                            <option
                              value="mad"
                              title="Median Absolute Deviation - Robust measure"
                            >
                              MAD
                            </option>
                          </select>
                        </div>
                      </>
                    )}
                  </div>
                </div>
              </CardHeader>
              <CardContent className="relative">
                {/* Loading overlay */}
                {loading && (
                  <div className="absolute inset-0 z-10 flex items-center justify-center rounded-lg bg-white/80">
                    <div className="flex items-center gap-2">
                      <div className="h-6 w-6 animate-spin rounded-full border-b-2 border-blue-600"></div>
                      <span className="text-sm text-gray-600">Loading...</span>
                    </div>
                  </div>
                )}
                {chartData.length > 0 ? (
                  <ResponsiveContainer width="100%" height={400}>
                    {selectedRunId ? (
                      <BarChart data={chartData}>
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis
                          dataKey="timestamp"
                          angle={-45}
                          textAnchor="end"
                          height={120}
                          interval={0}
                        />
                        <YAxis
                          domain={[0, 10]}
                          ticks={[0, 2, 4, 6, 8, 10]}
                          label={{
                            value: "Score",
                            angle: -90,
                            position: "insideLeft",
                          }}
                        />
                        <Tooltip />
                        <Bar dataKey="score" fill="#3B82F6">
                          <ErrorBar
                            dataKey="errorBar"
                            width={4}
                            stroke="#1e40af"
                            strokeWidth={1.5}
                            key="error-bars"
                          />
                        </Bar>
                      </BarChart>
                    ) : (
                      <LineChart data={chartData}>
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis
                          dataKey="timestamp"
                          angle={-45}
                          textAnchor="end"
                          height={80}
                        />
                        <YAxis
                          domain={[0, 10]}
                          ticks={[0, 2, 4, 6, 8, 10]}
                          label={{
                            value: "Score",
                            angle: -90,
                            position: "insideLeft",
                          }}
                        />
                        <Tooltip content={<CustomTooltip />} />
                        <Legend />
                        {(() => {
                          const taskIds = getTaskIds();

                          // When showing average scores, show single "average" line
                          if (
                            showAverageScores &&
                            taskIds.includes("average")
                          ) {
                            return (
                              <Line
                                key="average"
                                type="monotone"
                                dataKey="average"
                                name="Average Score"
                                stroke={getTaskColor(0)}
                                strokeWidth={2}
                                dot={{ r: 3 }}
                                activeDot={{ r: 5 }}
                                connectNulls={true}
                              />
                            );
                          }

                          // When tags are selected, show single "score" line with selected tag label
                          if (
                            selectedTags.length > 0 &&
                            taskIds.includes("score")
                          ) {
                            const tagLabel = selectedTags.join(", ");
                            return (
                              <Line
                                key="score"
                                type="monotone"
                                dataKey="score"
                                name={tagLabel}
                                stroke={getTaskColor(0)}
                                strokeWidth={2}
                                dot={{ r: 3 }}
                                activeDot={{ r: 5 }}
                                connectNulls={true}
                              />
                            );
                          }

                          // Otherwise, show all task lines (original behavior)
                          return taskIds
                            .filter(
                              (taskId) =>
                                taskId !== "score" && taskId !== "average",
                            ) // Filter out 'score' and 'average' if they exist
                            .map((taskId, index) => (
                              <Line
                                key={taskId}
                                type="monotone"
                                dataKey={taskId}
                                name={taskId.replace(/_/g, " ")}
                                stroke={getTaskColor(index)}
                                strokeWidth={2}
                                dot={{ r: 3 }}
                                activeDot={{ r: 5 }}
                                connectNulls={true}
                              />
                            ));
                        })()}
                      </LineChart>
                    )}
                  </ResponsiveContainer>
                ) : (
                  <div className="flex h-96 items-center justify-center text-gray-500">
                    No data available for the selected filters
                  </div>
                )}

                {/* Toggle for average scores when no filters are selected */}
                {!selectedRunId &&
                  selectedTags.length === 0 &&
                  selectedTask === "all" &&
                  chartData.length > 0 && (
                    <div className="mt-4 flex items-center gap-2">
                      <input
                        type="checkbox"
                        id="average-toggle"
                        checked={showAverageScores}
                        onChange={(e) => setShowAverageScores(e.target.checked)}
                        className="h-4 w-4 rounded border-gray-300 text-blue-600 focus:ring-blue-500"
                      />
                      <Label
                        htmlFor="average-toggle"
                        className="cursor-pointer text-sm select-none"
                      >
                        Show average of all scores
                      </Label>
                    </div>
                  )}
              </CardContent>
            </Card>

            {/* Summary Statistics and Detailed Results side by side */}
            {data && data.data_points.length > 0 && (
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                {/* Summary Statistics */}
                <Card className="relative">
                  {/* Loading overlay for summary card */}
                  {loading && (
                    <div className="absolute inset-0 z-10 flex items-center justify-center rounded-lg bg-white/80">
                      <div className="flex items-center gap-2">
                        <div className="h-6 w-6 animate-spin rounded-full border-b-2 border-blue-600"></div>
                        <span className="text-sm text-gray-600">
                          Updating...
                        </span>
                      </div>
                    </div>
                  )}
                  <CardHeader>
                    <CardTitle>Summary Statistics</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
                      <div className="text-center">
                        <p className="text-sm text-gray-600">
                          Total Data Points
                        </p>
                        <p className="text-2xl font-bold">
                          {data.data_points.length}
                        </p>
                      </div>
                      <div className="text-center">
                        <p className="text-sm text-gray-600">Average Score</p>
                        <p className="text-2xl font-bold">
                          {(() => {
                            const validScores = getValidScores(
                              data.data_points.map((p) => p.score),
                            );
                            return validScores.length > 0
                              ? (
                                  validScores.reduce((sum, s) => sum + s, 0) /
                                  validScores.length
                                ).toFixed(2)
                              : "N/A";
                          })()}
                        </p>
                      </div>
                      <div className="text-center">
                        <p className="text-sm text-gray-600">Score Range</p>
                        <p className="text-2xl font-bold">
                          {Math.min(
                            ...data.data_points.map((p) => p.score),
                          ).toFixed(1)}{" "}
                          -{" "}
                          {Math.max(
                            ...data.data_points.map((p) => p.score),
                          ).toFixed(1)}
                        </p>
                      </div>
                      <div className="text-center">
                        <p className="text-sm text-gray-600">
                          Avg Execution Time
                        </p>
                        <p className="text-2xl font-bold">
                          {(() => {
                            const validTimes = data.data_points
                              .filter((p) => p.execution_time_ms !== null)
                              .map((p) => p.execution_time_ms as number);
                            if (validTimes.length === 0) return "N/A";
                            const avgMs =
                              validTimes.reduce((sum, t) => sum + t, 0) /
                              validTimes.length;
                            return `${(avgMs / 1000).toFixed(1)}s`;
                          })()}
                        </p>
                      </div>
                    </div>

                    {/* Task-specific statistics */}
                    <div className="mt-6">
                      <h4 className="mb-3 text-sm font-semibold">
                        Performance by Task
                      </h4>
                      <div className="space-y-2">
                        {(() => {
                          const taskStats = new Map<
                            string,
                            { scores: number[]; count: number }
                          >();
                          data.data_points.forEach((p) => {
                            // Only include valid scores (>= 0)
                            if (p.score >= 0) {
                              if (!taskStats.has(p.task_id)) {
                                taskStats.set(p.task_id, {
                                  scores: [],
                                  count: 0,
                                });
                              }
                              const stat = taskStats.get(p.task_id)!;
                              stat.scores.push(p.score);
                              stat.count++;
                            }
                          });

                          return Array.from(taskStats.entries())
                            .filter(([_, stats]) => stats.scores.length > 0) // Only show tasks with valid scores
                            .sort((a, b) => {
                              const validScoresA = getValidScores(a[1].scores);
                              const validScoresB = getValidScores(b[1].scores);
                              const avgA =
                                validScoresA.length > 0
                                  ? validScoresA.reduce(
                                      (sum, s) => sum + s,
                                      0,
                                    ) / validScoresA.length
                                  : 0;
                              const avgB =
                                validScoresB.length > 0
                                  ? validScoresB.reduce(
                                      (sum, s) => sum + s,
                                      0,
                                    ) / validScoresB.length
                                  : 0;
                              return avgB - avgA;
                            })
                            .slice(0, 5)
                            .map(([taskId, stats]) => {
                              const validScores = getValidScores(stats.scores);
                              const avgScore =
                                validScores.length > 0
                                  ? validScores.reduce((sum, s) => sum + s, 0) /
                                    validScores.length
                                  : 0;
                              const minScore =
                                validScores.length > 0
                                  ? Math.min(...validScores)
                                  : 0;
                              const maxScore =
                                validScores.length > 0
                                  ? Math.max(...validScores)
                                  : 0;
                              return (
                                <div
                                  key={taskId}
                                  className="flex items-center justify-between rounded bg-gray-50 p-2"
                                >
                                  <span className="max-w-[200px] truncate text-sm font-medium">
                                    {taskId.replace(/_/g, " ")}
                                  </span>
                                  <div className="flex gap-4 text-xs">
                                    <span>Avg: {avgScore.toFixed(2)}</span>
                                    <span className="text-gray-500">
                                      ({minScore.toFixed(1)} -{" "}
                                      {maxScore.toFixed(1)})
                                    </span>
                                    <span className="text-gray-500">
                                      n={stats.count}
                                    </span>
                                  </div>
                                </div>
                              );
                            });
                        })()}
                      </div>
                    </div>

                    {/* Model comparison */}
                    {data.available_models.length > 1 && (
                      <div className="mt-6">
                        <h4 className="mb-3 text-sm font-semibold">
                          Performance by Model
                        </h4>
                        <div className="space-y-2">
                          {(() => {
                            const modelStats = new Map<
                              string,
                              { scores: number[]; count: number }
                            >();
                            data.data_points.forEach((p) => {
                              // Only include valid scores (>= 0)
                              if (p.score >= 0) {
                                if (!modelStats.has(p.model)) {
                                  modelStats.set(p.model, {
                                    scores: [],
                                    count: 0,
                                  });
                                }
                                const stat = modelStats.get(p.model)!;
                                stat.scores.push(p.score);
                                stat.count++;
                              }
                            });

                            return Array.from(modelStats.entries())
                              .filter(([_, stats]) => stats.scores.length > 0) // Only show models with valid scores
                              .sort((a, b) => {
                                const validScoresA = getValidScores(
                                  a[1].scores,
                                );
                                const validScoresB = getValidScores(
                                  b[1].scores,
                                );
                                const avgA =
                                  validScoresA.length > 0
                                    ? validScoresA.reduce(
                                        (sum, s) => sum + s,
                                        0,
                                      ) / validScoresA.length
                                    : 0;
                                const avgB =
                                  validScoresB.length > 0
                                    ? validScoresB.reduce(
                                        (sum, s) => sum + s,
                                        0,
                                      ) / validScoresB.length
                                    : 0;
                                return avgB - avgA;
                              })
                              .map(([model, stats]) => {
                                const validScores = getValidScores(
                                  stats.scores,
                                );
                                const avgScore =
                                  validScores.length > 0
                                    ? validScores.reduce(
                                        (sum, s) => sum + s,
                                        0,
                                      ) / validScores.length
                                    : 0;
                                return (
                                  <div
                                    key={model}
                                    className="flex items-center justify-between rounded bg-gray-50 p-2"
                                  >
                                    <span className="text-sm font-medium">
                                      {model}
                                    </span>
                                    <div className="flex gap-4 text-xs">
                                      <span>Avg: {avgScore.toFixed(2)}</span>
                                      <span className="text-gray-500">
                                        n={stats.count}
                                      </span>
                                    </div>
                                  </div>
                                );
                              });
                          })()}
                        </div>
                      </div>
                    )}
                  </CardContent>
                </Card>

                {/* Detailed Results - now side by side */}
                <Card className="relative">
                  {/* Loading overlay for details table */}
                  {loading && (
                    <div className="absolute inset-0 z-10 flex items-center justify-center rounded-lg bg-white/80">
                      <div className="flex items-center gap-2">
                        <div className="h-6 w-6 animate-spin rounded-full border-b-2 border-blue-600"></div>
                        <span className="text-sm text-gray-600">
                          Updating...
                        </span>
                      </div>
                    </div>
                  )}
                  <CardHeader>
                    <div className="flex items-center justify-between">
                      <CardTitle>Detailed Results</CardTitle>
                      {selectedRunId && data && data.data_points.length > 0 && (
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={exportToCSV}
                          className="flex items-center gap-2"
                        >
                          <Download className="h-4 w-4" />
                          Export CSV
                        </Button>
                      )}
                    </div>
                  </CardHeader>
                  <CardContent>
                    <div className="max-h-[600px] space-y-2 overflow-y-auto">
                      {(() => {
                        // Group data points by task, then by run (trial), then verifications
                        const groupedData: {
                          [taskId: string]: {
                            [runKey: string]: ScoreDataPoint[];
                          };
                        } = {};

                        data.data_points.forEach((point) => {
                          const taskId =
                            point.original_task_id || point.task_id;
                          const runKey = `${point.request_id}_trial_${point.trial_number || 0}`;

                          if (!groupedData[taskId]) {
                            groupedData[taskId] = {};
                          }
                          if (!groupedData[taskId][runKey]) {
                            groupedData[taskId][runKey] = [];
                          }
                          groupedData[taskId][runKey].push(point);
                        });

                        // Sort tasks alphabetically
                        const sortedTasks = Object.keys(groupedData).sort();

                        return sortedTasks.map((taskId) => {
                          const runs = groupedData[taskId];
                          const allPointsForTask = Object.values(runs).flat();
                          const validScores = getValidScores(
                            allPointsForTask.map((p) => p.score),
                          );
                          const avgScore =
                            validScores.length > 0
                              ? validScores.reduce((sum, s) => sum + s, 0) /
                                validScores.length
                              : 0;
                          const isTaskExpanded = expandedTasks.has(taskId);

                          return (
                            <div
                              key={taskId}
                              className="overflow-hidden rounded-lg border"
                            >
                              {/* Task Header */}
                              <div
                                className="cursor-pointer bg-gray-50 p-3 hover:bg-gray-100"
                                onClick={() => toggleTask(taskId)}
                              >
                                <div className="flex items-center justify-between">
                                  <div className="flex items-center space-x-4">
                                    <ChevronDown
                                      className={`h-4 w-4 transition-transform ${isTaskExpanded ? "" : "-rotate-90"}`}
                                    />
                                    <span className="font-mono text-sm font-medium">
                                      {taskId}
                                    </span>
                                    <span
                                      className={`rounded px-2 py-1 text-xs font-medium ${
                                        avgScore >= 8
                                          ? "bg-green-100 text-green-800"
                                          : avgScore >= 5
                                            ? "bg-yellow-100 text-yellow-800"
                                            : "bg-red-100 text-red-800"
                                      }`}
                                    >
                                      Avg: {avgScore.toFixed(1)}
                                    </span>
                                    <span className="text-xs text-gray-600">
                                      {Object.keys(runs).length} run
                                      {Object.keys(runs).length > 1
                                        ? "s"
                                        : ""}, {allPointsForTask.length} total
                                    </span>
                                  </div>
                                </div>
                              </div>

                              {/* Task Content - Runs */}
                              {isTaskExpanded && (
                                <div className="border-t bg-white">
                                  {Object.entries(runs).map(
                                    ([runKey, verifications]) => {
                                      const isRunExpanded =
                                        expandedRuns.has(runKey);
                                      const validRunScores = getValidScores(
                                        verifications.map((v) => v.score),
                                      );
                                      const runAvgScore =
                                        validRunScores.length > 0
                                          ? validRunScores.reduce(
                                              (sum, s) => sum + s,
                                              0,
                                            ) / validRunScores.length
                                          : 0;
                                      const trialNum =
                                        verifications[0].trial_number || 0;
                                      const hasMultipleVerifications =
                                        verifications.length > 1;

                                      return (
                                        <div
                                          key={runKey}
                                          className="border-b last:border-b-0"
                                        >
                                          {/* Run Header */}
                                          <div
                                            className={`p-3 ${hasMultipleVerifications ? "cursor-pointer hover:bg-gray-50" : ""}`}
                                            onClick={() =>
                                              hasMultipleVerifications &&
                                              toggleRun(runKey)
                                            }
                                          >
                                            <div className="flex items-center justify-between">
                                              <div className="flex items-center space-x-4">
                                                {hasMultipleVerifications && (
                                                  <ChevronDown
                                                    className={`h-4 w-4 transition-transform ${isRunExpanded ? "" : "-rotate-90"}`}
                                                  />
                                                )}
                                                <span className="text-sm">
                                                  Trial {trialNum}
                                                </span>
                                                <span
                                                  className={`rounded px-2 py-1 text-xs font-medium ${
                                                    runAvgScore >= 8
                                                      ? "bg-green-100 text-green-800"
                                                      : runAvgScore >= 5
                                                        ? "bg-yellow-100 text-yellow-800"
                                                        : "bg-red-100 text-red-800"
                                                  }`}
                                                >
                                                  {hasMultipleVerifications
                                                    ? `Avg: ${runAvgScore.toFixed(1)}`
                                                    : `Score: ${runAvgScore.toFixed(1)}`}
                                                </span>
                                                {hasMultipleVerifications && (
                                                  <span className="text-xs text-purple-600">
                                                    {verifications.length}{" "}
                                                    verifications
                                                  </span>
                                                )}
                                                <span className="text-xs text-gray-500">
                                                  {new Date(
                                                    verifications[0].timestamp,
                                                  ).toLocaleString()}
                                                </span>
                                              </div>

                                              <div className="flex gap-2">
                                                {verifications[0].pr_link && (
                                                  <Button
                                                    variant="outline"
                                                    size="sm"
                                                    asChild
                                                  >
                                                    <a
                                                      href={
                                                        verifications[0].pr_link
                                                      }
                                                      target="_blank"
                                                      rel="noopener noreferrer"
                                                    >
                                                      <ExternalLink className="mr-1 h-3 w-3" />
                                                      PR
                                                    </a>
                                                  </Button>
                                                )}
                                                {verifications[0]
                                                  .target_url && (
                                                  <Button
                                                    variant="outline"
                                                    size="sm"
                                                    asChild
                                                  >
                                                    <a
                                                      href={
                                                        verifications[0]
                                                          .target_url
                                                      }
                                                      target="_blank"
                                                      rel="noopener noreferrer"
                                                    >
                                                      <ExternalLink className="mr-1 h-3 w-3" />
                                                      URL
                                                    </a>
                                                  </Button>
                                                )}
                                              </div>
                                            </div>

                                            {/* Show single verification details inline if not expandable */}
                                            {!hasMultipleVerifications && (
                                              <div className="mt-2 flex items-center gap-4 text-xs text-gray-600">
                                                <span>
                                                  Model:{" "}
                                                  {verifications[0].model}
                                                </span>
                                                {verifications[0]
                                                  .execution_time_ms && (
                                                  <span>
                                                    {(
                                                      verifications[0]
                                                        .execution_time_ms /
                                                      1000
                                                    ).toFixed(1)}
                                                    s
                                                  </span>
                                                )}
                                                {verifications[0]
                                                  .golden_reason && (
                                                  <span
                                                    className="max-w-[300px] truncate"
                                                    title={
                                                      verifications[0]
                                                        .golden_reason
                                                    }
                                                  >
                                                    {
                                                      verifications[0]
                                                        .golden_reason
                                                    }
                                                  </span>
                                                )}
                                              </div>
                                            )}
                                          </div>

                                          {/* Verification Details */}
                                          {hasMultipleVerifications &&
                                            isRunExpanded && (
                                              <div className="space-y-2 bg-gray-50 px-6 py-2">
                                                {verifications
                                                  .sort(
                                                    (a, b) =>
                                                      (a.verifier_run_number ||
                                                        0) -
                                                      (b.verifier_run_number ||
                                                        0),
                                                  )
                                                  .map((verification, idx) => (
                                                    <div
                                                      key={idx}
                                                      className="flex items-center justify-between rounded border bg-white p-2"
                                                    >
                                                      <div className="flex items-center space-x-4">
                                                        <span className="text-xs text-gray-600">
                                                          Verification{" "}
                                                          {(verification.verifier_run_number ||
                                                            0) + 1}
                                                        </span>
                                                        <span
                                                          className={`rounded px-2 py-0.5 text-xs ${
                                                            verification.score >=
                                                            8
                                                              ? "bg-green-100 text-green-800"
                                                              : verification.score >=
                                                                  5
                                                                ? "bg-yellow-100 text-yellow-800"
                                                                : "bg-red-100 text-red-800"
                                                          }`}
                                                        >
                                                          {verification.score.toFixed(
                                                            1,
                                                          )}
                                                        </span>
                                                        {verification.execution_time_ms && (
                                                          <span className="text-xs text-gray-500">
                                                            {(
                                                              verification.execution_time_ms /
                                                              1000
                                                            ).toFixed(1)}
                                                            s
                                                          </span>
                                                        )}
                                                        {verification.golden_reason && (
                                                          <span
                                                            className="max-w-[200px] truncate text-xs text-gray-600"
                                                            title={
                                                              verification.golden_reason
                                                            }
                                                          >
                                                            {
                                                              verification.golden_reason
                                                            }
                                                          </span>
                                                        )}
                                                      </div>
                                                    </div>
                                                  ))}
                                              </div>
                                            )}
                                        </div>
                                      );
                                    },
                                  )}
                                </div>
                              )}
                            </div>
                          );
                        });
                      })()}
                    </div>
                  </CardContent>
                </Card>
              </div>
            )}
          </div>
        </div>
      </ResizablePanel>

      <ResizableHandle className="bg-gray-200" />

      <ResizablePanel defaultSize={25} minSize={15} maxSize={40}>
        <FilterPanel
          selectedTask={selectedTask}
          setSelectedTask={setSelectedTask}
          selectedModel={selectedModel}
          setSelectedModel={setSelectedModel}
          selectedTags={selectedTags}
          setSelectedTags={setSelectedTags}
          dateRange={dateRange}
          setDateRange={setDateRange}
          daysBack={daysBack}
          setDaysBack={setDaysBack}
          selectedRunId={selectedRunId}
          setSelectedRunId={setSelectedRunId}
          availableRunIds={availableRunIds}
          availableTasks={allAvailableTasks}
          availableTags={allAvailableTags}
          availableModels={Object.values(MODEL_NAMES)}
          loading={loading}
        />
      </ResizablePanel>
    </ResizablePanelGroup>
  );
}
