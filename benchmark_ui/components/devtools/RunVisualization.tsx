"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { useEffect, useState } from "react";
import type { BenchmarkRun, NetworkTraceEntry } from "./benchmark-types";
import { MODAL_API_BASE_URL } from "./benchmark-types";
import { ConversationAnalysis } from "./ConversationAnalysis";
import { NetworkAnalysis } from "./NetworkAnalysis";
import { TimingAnalysis } from "./TimingAnalysis";

interface RunVisualizationProps {
  initialRuns: BenchmarkRun[];
}

export function RunVisualization({ initialRuns }: RunVisualizationProps) {
  const [selectedRunId, setSelectedRunId] = useState<string>("");
  const [runData, setRunData] = useState<BenchmarkRun | null>(null);
  const [loading, setLoading] = useState(false);
  const [activeTab, setActiveTab] = useState<
    "timing" | "conversation" | "network"
  >("timing");

  // Fetch run data when selected - always with conversation data
  useEffect(() => {
    if (selectedRunId) {
      fetchRunData(selectedRunId);
    }
  }, [selectedRunId]);

  const fetchRunData = async (runId: string) => {
    setLoading(true);
    try {
      // Always fetch with conversation data for visualization
      const response = await fetch(
        `${MODAL_API_BASE_URL}/runs/${runId}?include_metadata=true`,
      );
      if (response.ok) {
        const data = await response.json();
        setRunData(data);

        // Log if we got conversation data
        const hasConversations = data.tasks?.some(
          (t: any) => t.conversation_parts?.length > 0,
        );
        if (hasConversations) {
          console.log("Loaded conversation data for analysis:", data.tasks[0]);
        } else {
          console.log("No conversation data found");
        }
      }
    } catch (error) {
      console.error("Error fetching run data:", error);
    } finally {
      setLoading(false);
    }
  };

  // Preprocess tasks to group by original task ID
  const preprocessTasks = (tasks: BenchmarkRun["tasks"]) => {
    const grouped: Record<
      string,
      {
        originalTaskId: string;
        runs: typeof tasks;
        stats: {
          mean: number;
          stdDev: number;
          min: number;
          max: number;
          successRate: number;
          count: number;
        };
      }
    > = {};

    // Group tasks by original ID
    tasks.forEach((task) => {
      // Extract original task ID by removing _run_X suffix
      const match = task.task_id.match(/^(.+?)_run_\d+$/);
      const originalId = match ? match[1] : task.task_id;

      if (!grouped[originalId]) {
        grouped[originalId] = {
          originalTaskId: originalId,
          runs: [],
          stats: {
            mean: 0,
            stdDev: 0,
            min: 0,
            max: 0,
            successRate: 0,
            count: 0,
          },
        };
      }

      grouped[originalId].runs.push(task);
    });

    // Calculate statistics for each group
    Object.values(grouped).forEach((group) => {
      const times = group.runs.map((t) => t.total_time_ms / 1000 / 60); // Convert to minutes
      const successCount = group.runs.filter((t) => t.success === true).length;

      group.stats.count = group.runs.length;
      group.stats.mean = times.reduce((a, b) => a + b, 0) / times.length;
      group.stats.min = Math.min(...times);
      group.stats.max = Math.max(...times);
      group.stats.successRate = (successCount / group.runs.length) * 100;

      // Calculate standard deviation
      const variance =
        times.reduce((sum, time) => {
          const diff = time - group.stats.mean;
          return sum + diff * diff;
        }, 0) / times.length;
      group.stats.stdDev = Math.sqrt(variance);
    });

    return grouped;
  };

  const processedTasks = runData ? preprocessTasks(runData.tasks) : null;

  // Process network data for analysis
  const networkAnalysis = runData
    ? (() => {
        // Aggregate all network traces from all tasks
        const allResponses: NetworkTraceEntry[] = [];
        runData.tasks.forEach((task) => {
          if (task.network_trace) {
            const responses = task.network_trace.filter(
              (entry) => entry.type === "response",
            );
            allResponses.push(...responses);
          }
        });

        // Calculate statistics
        const totalResponses = allResponses.length;
        const non200Responses = allResponses.filter(
          (r) => r.type === "response" && r.status >= 400, // Only 4xx and 5xx errors
        );
        const errorRate =
          totalResponses > 0
            ? (non200Responses.length / totalResponses) * 100
            : 0;

        // Group non-200 responses by URL and status code
        const errorsByUrlAndStatus: Record<string, Record<number, number>> = {};
        non200Responses.forEach((response) => {
          if (response.type === "response") {
            const url = response.url;
            if (!errorsByUrlAndStatus[url]) {
              errorsByUrlAndStatus[url] = {};
            }
            if (!errorsByUrlAndStatus[url][response.status]) {
              errorsByUrlAndStatus[url][response.status] = 0;
            }
            errorsByUrlAndStatus[url][response.status]++;
          }
        });

        // Prepare data for stacked bar chart
        const stackedData = Object.entries(errorsByUrlAndStatus)
          .map(([url, statusCounts]) => {
            // Extract pathname from URL
            let pathname = url;
            try {
              const parsedUrl = new URL(url);
              pathname = parsedUrl.pathname;
            } catch {
              // If not a valid URL, use as is
            }

            // Build data object with status codes as keys
            const dataPoint: any = {
              url:
                pathname.length > 40 ? "..." + pathname.slice(-37) : pathname,
              fullUrl: url,
              total: Object.values(statusCounts).reduce(
                (sum, count) => sum + count,
                0,
              ),
            };

            // Add each status code as a property
            Object.entries(statusCounts).forEach(([status, count]) => {
              dataPoint[`status_${status}`] = count;
            });

            return dataPoint;
          })
          .sort((a, b) => b.total - a.total)
          .slice(0, 10);

        // Get unique status codes for the stack
        const uniqueStatusCodes = [
          ...new Set(
            non200Responses
              .filter((r) => r.type === "response")
              .map((r) => r.status),
          ),
        ].sort();

        // Add task-level error analysis
        const taskErrorAnalysis = runData.tasks
          .map((task) => {
            const taskErrors: Record<number, number> = {};
            let totalErrors = 0;

            if (task.network_trace) {
              task.network_trace
                .filter(
                  (entry) => entry.type === "response" && entry.status >= 400,
                )
                .forEach((response) => {
                  if (response.type === "response") {
                    taskErrors[response.status] =
                      (taskErrors[response.status] || 0) + 1;
                    totalErrors++;
                  }
                });
            }

            return {
              taskId: task.task_id,
              success: task.success,
              totalErrors,
              errorsByStatus: taskErrors,
              totalTimeMs: task.total_time_ms,
            };
          })
          .filter((t) => t.totalErrors > 0) // Only show tasks with errors
          .sort((a, b) => b.totalErrors - a.totalErrors);

        return {
          totalResponses,
          non200Count: non200Responses.length,
          errorRate,
          stackedData,
          uniqueStatusCodes,
          taskErrorAnalysis,
        };
      })()
    : null;

  // Calculate metrics
  const metrics = runData
    ? {
        successRate: (
          (runData.completed_tasks / runData.total_tasks) *
          100
        ).toFixed(1),
        avgTime:
          runData.tasks.length > 0
            ? (
                runData.tasks.reduce((sum, t) => sum + t.total_time_ms, 0) /
                runData.tasks.length /
                1000 /
                60
              ).toFixed(2)
            : "0",
        totalTime: (
          runData.tasks.reduce((sum, t) => sum + t.total_time_ms, 0) /
          1000 /
          60
        ).toFixed(2),
      }
    : null;

  return (
    <div className="space-y-6 p-6">
      {/* Run Selector */}
      <Card>
        <CardHeader>
          <CardTitle>Select Benchmark Run</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-2">
            <Label htmlFor="run-select">Benchmark Run</Label>
            <select
              id="run-select"
              value={selectedRunId}
              onChange={(e) => setSelectedRunId(e.target.value)}
              className="w-full rounded-md border border-gray-300 px-3 py-2 focus:ring-2 focus:ring-blue-500 focus:outline-none"
            >
              <option value="">Select a run...</option>
              {initialRuns.map((run) => (
                <option key={run.run_id} value={run.run_id}>
                  {run.run_id} ({run.total_tasks} tasks)
                </option>
              ))}
            </select>
          </div>
        </CardContent>
      </Card>

      {/* Metrics Display */}
      {loading ? (
        <div className="flex h-64 items-center justify-center">
          <div className="h-8 w-8 animate-spin rounded-full border-b-2 border-blue-600"></div>
        </div>
      ) : runData && metrics ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Total Tasks</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">{runData.total_tasks}</div>
              <p className="text-xs text-gray-500">in this run</p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Success Rate</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">{metrics.successRate}%</div>
              <p className="text-xs text-gray-500">
                {runData.completed_tasks} of {runData.total_tasks}
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Average Time</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">{metrics.avgTime} min</div>
              <p className="text-xs text-gray-500">per task</p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Total Runtime</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">{metrics.totalTime} min</div>
              <p className="text-xs text-gray-500">all tasks combined</p>
            </CardContent>
          </Card>
        </div>
      ) : selectedRunId ? (
        <div className="py-8 text-center text-gray-500">
          No data available for selected run
        </div>
      ) : (
        <div className="py-8 text-center text-gray-500">
          Select a run to view metrics
        </div>
      )}

      {/* Tab Navigation */}
      {runData && (
        <div className="flex space-x-1 rounded-lg bg-gray-100 p-1">
          <button
            onClick={() => setActiveTab("timing")}
            className={`flex-1 rounded-md px-4 py-2 text-sm font-medium transition-colors ${
              activeTab === "timing"
                ? "bg-white text-gray-900 shadow-sm"
                : "text-gray-600 hover:text-gray-900"
            }`}
          >
            Timing Analysis
          </button>
          <button
            onClick={() => setActiveTab("conversation")}
            className={`flex-1 rounded-md px-4 py-2 text-sm font-medium transition-colors ${
              activeTab === "conversation"
                ? "bg-white text-gray-900 shadow-sm"
                : "text-gray-600 hover:text-gray-900"
            }`}
          >
            Conversation Analysis
          </button>
          <button
            onClick={() => setActiveTab("network")}
            className={`flex-1 rounded-md px-4 py-2 text-sm font-medium transition-colors ${
              activeTab === "network"
                ? "bg-white text-gray-900 shadow-sm"
                : "text-gray-600 hover:text-gray-900"
            }`}
          >
            Network Analysis
          </button>
        </div>
      )}

      {/* Tab Content - Timing Analysis */}
      {activeTab === "timing" && runData && (
        <TimingAnalysis runData={runData} processedTasks={processedTasks} />
      )}

      {/* Tab Content - Conversation Preview */}
      {activeTab === "conversation" && runData && (
        <ConversationAnalysis runData={runData} />
      )}

      {/* Tab Content - Network Analysis */}
      {activeTab === "network" && networkAnalysis && runData && (
        <NetworkAnalysis networkAnalysis={networkAnalysis} runData={runData} />
      )}
    </div>
  );
}
