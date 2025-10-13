import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ErrorBar,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { BenchmarkRun } from "./benchmark-types";

interface TimingAnalysisProps {
  runData: BenchmarkRun;
  processedTasks: Record<
    string,
    {
      originalTaskId: string;
      runs: BenchmarkRun["tasks"];
      stats: {
        mean: number;
        stdDev: number;
        min: number;
        max: number;
        successRate: number;
        count: number;
      };
    }
  > | null;
}

export function TimingAnalysis({
  runData,
  processedTasks,
}: TimingAnalysisProps) {
  const [selectedTaskForVercel, setSelectedTaskForVercel] =
    useState<string>("");

  // Get tasks that have vercel_loop_timings
  const tasksWithVercelTimings = runData.tasks.filter(
    (task) => task.vercel_loop_timings && task.vercel_loop_timings.length > 0,
  );

  // Process VercelLoop data for the selected task
  const vercelData = selectedTaskForVercel
    ? runData.tasks.find((t) => t.task_id === selectedTaskForVercel)
        ?.vercel_loop_timings
    : null;

  // Prepare chart data for VercelLoop visualization
  const vercelChartData =
    vercelData?.map((timing, index) => ({
      step: timing.step || `Event ${index}`,
      elapsed: timing.elapsed,
      delta: timing.delta,
      message: timing.message,
      isStep: timing.step !== undefined,
    })) || [];

  // Calculate summary stats for VercelLoop
  const vercelStats = vercelData
    ? {
        totalTime: vercelData[vercelData.length - 1]?.elapsed || 0,
        stepCount: vercelData.filter((d) => d.step !== undefined).length,
        avgStepTime:
          vercelData
            .filter((d) => d.step !== undefined)
            .reduce((sum, d) => sum + d.delta, 0) /
            vercelData.filter((d) => d.step !== undefined).length || 0,
        longestStep: vercelData.reduce(
          (max, d) => (d.delta > max.delta ? d : max),
          vercelData[0],
        ),
      }
    : null;

  return (
    <>
      {/* Task Execution Times Chart */}
      {processedTasks && Object.keys(processedTasks).length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Task Execution Times</CardTitle>
            <p className="mt-1 text-sm text-gray-500">
              {Object.values(processedTasks).some((g) => g.stats.count > 1)
                ? "Showing average times across multiple runs with standard deviation"
                : "Showing individual task times"}
            </p>
          </CardHeader>
          <CardContent>
            {(() => {
              // Prepare data for recharts with statistics
              const chartData = Object.values(processedTasks).map((group) => ({
                task_id:
                  group.originalTaskId.length > 15
                    ? group.originalTaskId.substring(0, 15) + "..."
                    : group.originalTaskId,
                mean: parseFloat(group.stats.mean.toFixed(2)),
                stdDev: parseFloat(group.stats.stdDev.toFixed(2)),
                errorBar: [
                  parseFloat(
                    Math.max(0, group.stats.mean - group.stats.stdDev).toFixed(
                      2,
                    ),
                  ),
                  parseFloat(
                    (group.stats.mean + group.stats.stdDev).toFixed(2),
                  ),
                ],
                min: parseFloat(group.stats.min.toFixed(2)),
                max: parseFloat(group.stats.max.toFixed(2)),
                runs: group.stats.count,
                successRate: group.stats.successRate,
                fullTaskId: group.originalTaskId,
              }));

              // Define colors based on success rate
              const getBarColor = (successRate: number) => {
                if (successRate >= 80) return "#10b981"; // green-500
                if (successRate >= 50) return "#f59e0b"; // amber-500
                return "#ef4444"; // red-500
              };

              return (
                <>
                  <div className="w-full" style={{ height: "400px" }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={chartData}
                        margin={{ top: 20, right: 30, left: 20, bottom: 50 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis
                          dataKey="task_id"
                          angle={-45}
                          textAnchor="end"
                          height={100}
                          interval={0}
                          tick={{ fontSize: 10 }}
                        />
                        <YAxis
                          label={{
                            value: "Time (minutes)",
                            angle: -90,
                            position: "insideLeft",
                          }}
                        />
                        <Tooltip
                          content={({ active, payload }) => {
                            if (active && payload && payload[0]) {
                              const data = payload[0].payload;
                              return (
                                <div className="rounded border border-gray-300 bg-white p-3 shadow">
                                  <p className="text-xs font-semibold">
                                    {data.fullTaskId}
                                  </p>
                                  <p className="text-xs">
                                    Mean: {data.mean} min
                                  </p>
                                  <p className="text-xs">
                                    Std Dev: ±{data.stdDev} min
                                  </p>
                                  <p className="text-xs">
                                    Min: {data.min} min | Max: {data.max} min
                                  </p>
                                  <p className="text-xs">Runs: {data.runs}</p>
                                  <p className="text-xs">
                                    Success Rate: {data.successRate.toFixed(0)}%
                                  </p>
                                </div>
                              );
                            }
                            return null;
                          }}
                        />
                        <Bar dataKey="mean">
                          {chartData.map((entry, index) => (
                            <Cell
                              key={`cell-${index}`}
                              fill={getBarColor(entry.successRate)}
                            />
                          ))}
                          <ErrorBar
                            dataKey="stdDev"
                            width={4}
                            stroke="#374151"
                          />
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>

                  {/* Legend */}
                  <div className="mt-0 space-y-2 text-xs">
                    <div className="flex justify-center gap-4">
                      <div className="flex items-center gap-1">
                        <div className="h-3 w-3 rounded bg-green-500"></div>
                        <span>≥80% Success Rate</span>
                      </div>
                      <div className="flex items-center gap-1">
                        <div className="h-3 w-3 rounded bg-amber-500"></div>
                        <span>50-79% Success Rate</span>
                      </div>
                      <div className="flex items-center gap-1">
                        <div className="h-3 w-3 rounded bg-red-500"></div>
                        <span>&lt;50% Success Rate</span>
                      </div>
                    </div>
                    <div className="text-center text-gray-500">
                      Error bars show ± 1 standard deviation
                    </div>
                  </div>
                </>
              );
            })()}
          </CardContent>
        </Card>
      )}

      {/* VercelLoop Step Analysis - New Section */}
      {tasksWithVercelTimings.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>AI Agent Step-by-Step Execution</CardTitle>
            <p className="mt-1 text-sm text-gray-500">
              Detailed timing breakdown of AI agent iterations (VercelLoop)
            </p>
          </CardHeader>
          <CardContent className="space-y-4">
            {/* Task Selector */}
            <div className="space-y-2">
              <Label htmlFor="vercel-task-select">Select Task</Label>
              <select
                id="vercel-task-select"
                value={selectedTaskForVercel}
                onChange={(e) => setSelectedTaskForVercel(e.target.value)}
                className="w-full rounded-md border border-gray-300 px-3 py-2"
              >
                <option value="">Select a task to view step timings...</option>
                {tasksWithVercelTimings.map((task) => (
                  <option key={task.task_id} value={task.task_id}>
                    {task.task_id} ({task.vercel_loop_timings?.length} events)
                  </option>
                ))}
              </select>
            </div>

            {/* Summary Stats */}
            {vercelStats && (
              <div className="grid grid-cols-2 gap-4 rounded-lg bg-gray-50 p-4 md:grid-cols-4">
                <div>
                  <div className="text-sm text-gray-500">Total Time</div>
                  <div className="text-xl font-semibold">
                    {vercelStats.totalTime.toFixed(2)}s
                  </div>
                </div>
                <div>
                  <div className="text-sm text-gray-500">Steps</div>
                  <div className="text-xl font-semibold">
                    {vercelStats.stepCount}
                  </div>
                </div>
                <div>
                  <div className="text-sm text-gray-500">Avg Step Time</div>
                  <div className="text-xl font-semibold">
                    {vercelStats.avgStepTime.toFixed(2)}s
                  </div>
                </div>
                <div>
                  <div className="text-sm text-gray-500">Longest Step</div>
                  <div className="text-xl font-semibold">
                    {vercelStats.longestStep.step || "Init"} (
                    {vercelStats.longestStep.delta.toFixed(2)}s)
                  </div>
                </div>
              </div>
            )}

            {/* Execution Timeline - KEEP AND ENHANCE THIS */}
            {vercelChartData.length > 0 && (
              <div>
                <h4 className="mb-2 text-sm font-medium">Execution Timeline</h4>
                <ResponsiveContainer width="100%" height={300}>
                  <LineChart data={vercelChartData}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis
                      dataKey="step"
                      angle={-45}
                      textAnchor="end"
                      height={60}
                    />
                    <YAxis
                      label={{
                        value: "Elapsed Time (s)",
                        angle: -90,
                        position: "insideLeft",
                      }}
                    />
                    <Tooltip
                      content={({ active, payload }) => {
                        if (active && payload && payload.length) {
                          const data = payload[0].payload;
                          return (
                            <div className="rounded border bg-white p-3 shadow-lg">
                              <p className="font-semibold">
                                {data.isStep ? `Step ${data.step}` : data.step}
                              </p>
                              <p className="text-sm">
                                Elapsed: {data.elapsed.toFixed(2)}s
                              </p>
                              <p className="text-sm text-purple-600">
                                Duration: +{data.delta.toFixed(2)}s
                              </p>
                              <p className="mt-1 text-xs text-gray-500">
                                {data.message}
                              </p>
                            </div>
                          );
                        }
                        return null;
                      }}
                    />
                    <Line
                      type="monotone"
                      dataKey="elapsed"
                      stroke="#06b6d4"
                      strokeWidth={2}
                      dot={{ fill: "#06b6d4", r: 4 }}
                      name="Elapsed Time"
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Run Details */}
      <Card>
        <CardHeader>
          <CardTitle>Run Details</CardTitle>
        </CardHeader>
        <CardContent>
          <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-sm font-medium text-gray-500">Run ID</dt>
              <dd className="text-sm text-gray-900">{runData.run_id}</dd>
            </div>
            <div>
              <dt className="text-sm font-medium text-gray-500">Target URL</dt>
              <dd className="text-sm text-gray-900">
                {runData.target_url || "N/A"}
              </dd>
            </div>
            <div>
              <dt className="text-sm font-medium text-gray-500">
                Failed Tasks
              </dt>
              <dd className="text-sm text-gray-900">{runData.failed_tasks}</dd>
            </div>
            <div>
              <dt className="text-sm font-medium text-gray-500">
                Running Tasks
              </dt>
              <dd className="text-sm text-gray-900">{runData.running_tasks}</dd>
            </div>
            {runData.pr_link && (
              <div className="sm:col-span-2">
                <dt className="text-sm font-medium text-gray-500">PR Link</dt>
                <dd className="text-sm text-blue-600">
                  <a
                    href={runData.pr_link}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    {runData.pr_link}
                  </a>
                </dd>
              </div>
            )}
          </dl>
        </CardContent>
      </Card>
    </>
  );
}
