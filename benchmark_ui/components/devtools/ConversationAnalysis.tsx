import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import type { ModelMessage } from "ai";
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { BenchmarkRun } from "./benchmark-types";
// Add these imports
import { TOOL_NAMES } from "@/lib/agent-tools/tool-name-constants";
import { ChevronDown, ChevronUp } from "lucide-react";

interface ConversationAnalysisProps {
  runData: BenchmarkRun;
}

export function ConversationAnalysis({ runData }: ConversationAnalysisProps) {
  const [selectedTaskId, setSelectedTaskId] = useState<string>("");
  // Add new state for error details expansion
  const [showErrorDetails, setShowErrorDetails] = useState(false);

  // Process conversation data for tool usage analysis
  const toolUsageAnalysis = runData.tasks
    .filter(
      (task) => task.conversation_parts && task.conversation_parts.length > 0,
    )
    .map((task) => {
      const messageTypes: Record<string, number> = {
        user: 0,
        system: 0,
        assistant: 0,
      };
      const toolCalls: Record<string, number> = {};

      (task.conversation_parts as ModelMessage[]).forEach((msg) => {
        // Count message roles
        messageTypes[msg.role] = (messageTypes[msg.role] || 0) + 1;

        // Count tool calls within messages
        if (Array.isArray(msg.content)) {
          msg.content.forEach((item: any) => {
            if (item.type === "tool-call") {
              const toolName = item.toolName || "unknown";
              toolCalls[toolName] = (toolCalls[toolName] || 0) + 1;
            }
          });
        }
      });

      const totalToolCalls = Object.values(toolCalls).reduce(
        (sum, count) => sum + count,
        0,
      );

      return {
        taskId: task.task_id,
        success: task.success,
        totalMessages: task.conversation_parts?.length || 0,
        totalToolCalls,
        messageTypes,
        toolCalls,
        executionTime: task.total_time_ms / 1000 / 60, // in minutes
      };
    })
    .sort((a, b) => b.totalMessages - a.totalMessages);

  // Prepare data for stacked bar chart - combine message types and tools
  const chartData = toolUsageAnalysis.map((task) => ({
    taskId:
      task.taskId.length > 20 ? task.taskId.slice(0, 17) + "..." : task.taskId,
    fullTaskId: task.taskId,
    success: task.success,
    ...task.messageTypes,
    ...task.toolCalls,
    total: task.totalMessages,
  }));

  // Get all unique fields for the chart (message types + tool names)
  const messageTypeKeys = ["user", "system", "assistant"];
  const toolKeys = [
    ...new Set(toolUsageAnalysis.flatMap((t) => Object.keys(t.toolCalls))),
  ].sort();
  const allKeys = [...messageTypeKeys, ...toolKeys];

  // Define colors with unique colors for each tool
  const colors: Record<string, string> = {
    // Message types
    user: "#3b82f6", // blue
    system: "#6b7280", // gray
    assistant: "#10b981", // emerald
    // Tools - each with unique color
    executeCode: "#8b5cf6", // violet
    filePerception: "#f59e0b", // amber
    todoList: "#06b6d4", // cyan
    VerificationAnalysis: "#ec4899", // pink (note capital V)
    styleAnalysis: "#84cc16", // lime
    edgarSearch: "#f43f5e", // rose
    pdfSearch: "#14b8a6", // teal
    askQuestion: "#f97316", // orange
    webSearch: "#a855f7", // purple
    webCrawl: "#0ea5e9", // sky
    finishTask: "#eab308", // yellow
    unknown: "#94a3b8", // slate
  };

  // Add error extraction logic
  interface ToolErrorDetail {
    taskId: string;
    messageIndex: number;
    errorMessage: string;
    toolCallId: string;
  }

  interface ToolErrorStats {
    total: number;
    errors: number;
    errorList: ToolErrorDetail[];
  }

  const extractToolErrors = (): Record<string, ToolErrorStats> => {
    const toolStats: Record<string, ToolErrorStats> = {};

    runData.tasks.forEach((task) => {
      if (!task.conversation_parts || task.conversation_parts.length === 0)
        return;

      const messages = task.conversation_parts as ModelMessage[];
      const toolCallMap = new Map<
        string,
        { toolName: string; messageIndex: number }
      >();

      messages.forEach((msg, msgIdx) => {
        if (msg.content && Array.isArray(msg.content)) {
          msg.content.forEach((item: any) => {
            // Track tool calls
            if (item.type === "tool-call") {
              toolCallMap.set(item.toolCallId, {
                toolName: item.toolName,
                messageIndex: msgIdx,
              });

              // Initialize or increment total count
              if (!toolStats[item.toolName]) {
                toolStats[item.toolName] = {
                  total: 0,
                  errors: 0,
                  errorList: [],
                };
              }
              toolStats[item.toolName].total++;
            }

            // Check for errors in results
            if (item.type === "tool-result" && item.toolCallId) {
              const toolCall = toolCallMap.get(item.toolCallId);
              if (toolCall) {
                const outputStr =
                  typeof item.output === "string"
                    ? item.output
                    : item.output?.value
                      ? String(item.output.value)
                      : JSON.stringify(item.output);

                // Simple error detection - check for "error" case insensitive
                if (outputStr.toLowerCase().includes("error executing code")) {
                  toolStats[toolCall.toolName].errors++;
                  toolStats[toolCall.toolName].errorList.push({
                    taskId: task.task_id,
                    messageIndex: msgIdx,
                    errorMessage: outputStr.slice(0, 300), // truncate long errors
                    toolCallId: item.toolCallId,
                  });
                }
              }
            }
          });
        }
      });
    });

    return toolStats;
  };

  const toolErrorStats = extractToolErrors();

  // Calculate overall error stats
  const totalToolCalls = Object.values(toolErrorStats).reduce(
    (sum, stats) => sum + stats.total,
    0,
  );
  const totalErrors = Object.values(toolErrorStats).reduce(
    (sum, stats) => sum + stats.errors,
    0,
  );
  const overallErrorRate =
    totalToolCalls > 0
      ? ((totalErrors / totalToolCalls) * 100).toFixed(1)
      : "0";

  // Function to jump to a specific task and message
  const jumpToMessage = (taskId: string, messageIndex: number) => {
    setSelectedTaskId(taskId);
    // Scroll to message after state updates
    setTimeout(() => {
      const messageElement = document.querySelector(
        `[data-message-index="${messageIndex}"]`,
      );
      if (messageElement) {
        messageElement.scrollIntoView({ behavior: "smooth", block: "center" });
        // Add a highlight effect
        messageElement.classList.add("bg-yellow-100");
        setTimeout(
          () => messageElement.classList.remove("bg-yellow-100"),
          2000,
        );
      }
    }, 100);
  };

  return (
    <>
      {/* Tool Usage Overview - NEW SECTION */}
      <Card>
        <CardHeader>
          <CardTitle>Agent Activity by Task</CardTitle>
          <p className="mt-1 text-sm text-gray-500">
            Tool usage patterns across benchmark tasks
          </p>
        </CardHeader>
        <CardContent>
          {toolUsageAnalysis.length > 0 && (
            <>
              {/* Stacked Bar Chart */}
              <div className="w-full" style={{ height: "400px" }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={chartData}
                    margin={{ top: 20, right: 30, left: 40, bottom: 100 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis
                      dataKey="taskId"
                      angle={-45}
                      textAnchor="end"
                      interval={0}
                      tick={({ x, y, payload, index }) => {
                        const item = chartData[index];
                        return (
                          <text
                            x={x}
                            y={y}
                            dy={16}
                            textAnchor="end"
                            fontSize={10}
                            fill={item?.success ? "#10b981" : "#ef4444"}
                            fontWeight="bold"
                            transform={`rotate(-45, ${x}, ${y})`}
                          >
                            {payload.value}
                          </text>
                        );
                      }}
                    />
                    <YAxis
                      label={{
                        value: "Message Count",
                        angle: -90,
                        position: "insideLeft",
                      }}
                    />
                    <Tooltip
                      content={({ active, payload }) => {
                        if (active && payload && payload.length > 0) {
                          const data = payload[0].payload;
                          return (
                            <div className="rounded border border-gray-300 bg-white p-3 shadow">
                              <p className="mb-2 text-xs font-semibold">
                                {data.fullTaskId}
                              </p>
                              <p
                                className={`mb-1 text-xs font-bold ${data.success ? "text-green-600" : "text-red-600"}`}
                              >
                                {data.success ? "SUCCESS" : "FAILED"}
                              </p>
                              {payload.map(
                                (entry: any) =>
                                  entry.dataKey !== "total" &&
                                  entry.value > 0 && (
                                    <p
                                      key={entry.dataKey}
                                      className="text-xs"
                                      style={{ color: entry.fill }}
                                    >
                                      {entry.dataKey}: {entry.value}
                                    </p>
                                  ),
                              )}
                              <p className="mt-1 border-t pt-1 text-xs font-semibold">
                                Total: {data.total}
                              </p>
                            </div>
                          );
                        }
                        return null;
                      }}
                    />
                    {/* Remove the background bar - just keep the regular stacked bars */}
                    {allKeys.map((key) => (
                      <Bar
                        key={key}
                        dataKey={key}
                        stackId="a"
                        fill={colors[key] || colors.unknown}
                      />
                    ))}
                  </BarChart>
                </ResponsiveContainer>
              </div>

              {/* Legend */}
              <div className="mt-4 flex flex-wrap justify-center gap-3">
                <div className="text-xs font-semibold">Messages:</div>
                {messageTypeKeys.map((key) => (
                  <div key={key} className="flex items-center gap-1">
                    <div
                      className="h-3 w-3 rounded"
                      style={{ backgroundColor: colors[key] }}
                    />
                    <span className="text-xs">{key}</span>
                  </div>
                ))}
                <div className="ml-2 text-xs font-semibold">Tools:</div>
                {toolKeys.map((tool) => (
                  <div key={tool} className="flex items-center gap-1">
                    <div
                      className="h-3 w-3 rounded"
                      style={{
                        backgroundColor: colors[tool] || colors.unknown,
                      }}
                    />
                    <span className="text-xs">{tool}</span>
                  </div>
                ))}
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {/* Tool Execution Errors - NEW SECTION */}
      {totalErrors > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Tool Execution Errors</CardTitle>
            <p className="mt-1 text-sm text-gray-500">
              Total Errors: {totalErrors} / {totalToolCalls} tool calls (
              {overallErrorRate}%)
            </p>
          </CardHeader>
          <CardContent>
            {/* Error Statistics Table */}
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-gray-200">
                <thead className="bg-gray-50">
                  <tr>
                    <th className="px-6 py-3 text-left text-xs font-medium tracking-wider text-gray-500 uppercase">
                      Tool
                    </th>
                    <th className="px-6 py-3 text-left text-xs font-medium tracking-wider text-gray-500 uppercase">
                      Errors
                    </th>
                    <th className="px-6 py-3 text-left text-xs font-medium tracking-wider text-gray-500 uppercase">
                      Total Calls
                    </th>
                    <th className="px-6 py-3 text-left text-xs font-medium tracking-wider text-gray-500 uppercase">
                      Error Rate
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-200 bg-white">
                  {Object.entries(toolErrorStats)
                    .filter(([_, stats]) => stats.errors > 0)
                    .sort((a, b) => b[1].errors - a[1].errors)
                    .map(([toolName, stats]) => (
                      <tr key={toolName}>
                        <td className="px-6 py-4 text-sm font-medium whitespace-nowrap text-gray-900">
                          {toolName}
                        </td>
                        <td className="px-6 py-4 text-sm font-semibold whitespace-nowrap text-red-600">
                          {stats.errors}
                        </td>
                        <td className="px-6 py-4 text-sm whitespace-nowrap text-gray-500">
                          {stats.total}
                        </td>
                        <td className="px-6 py-4 text-sm whitespace-nowrap text-gray-900">
                          {((stats.errors / stats.total) * 100).toFixed(1)}%
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>

            {/* Expandable Error Details */}
            <div className="mt-4">
              <button
                onClick={() => setShowErrorDetails(!showErrorDetails)}
                className="flex items-center gap-2 text-sm font-medium text-blue-600 transition-colors hover:text-blue-800"
              >
                {showErrorDetails ? (
                  <>
                    <ChevronUp className="h-4 w-4" />
                    Hide Error Details
                  </>
                ) : (
                  <>
                    <ChevronDown className="h-4 w-4" />
                    Show Error Details
                  </>
                )}
              </button>

              {showErrorDetails && (
                <div className="mt-4 max-h-96 space-y-3 overflow-y-auto rounded-lg border bg-gray-50 p-4">
                  {Object.entries(toolErrorStats)
                    .filter(([_, stats]) => stats.errors > 0)
                    .map(([toolName, stats]) => (
                      <div key={toolName}>
                        <h4 className="mb-2 text-sm font-semibold text-gray-700">
                          {toolName} errors:
                        </h4>
                        <div className="space-y-2">
                          {stats.errorList.map((error, idx) => (
                            <div
                              key={`${error.toolCallId}-${idx}`}
                              className="ml-4 border-b border-gray-200 pb-2 last:border-0"
                            >
                              <div className="flex items-start justify-between">
                                <div className="flex-1">
                                  <span className="text-xs text-gray-500">
                                    Task: {error.taskId}
                                  </span>
                                  <button
                                    onClick={() =>
                                      jumpToMessage(
                                        error.taskId,
                                        error.messageIndex,
                                      )
                                    }
                                    className="ml-2 text-xs text-blue-600 hover:text-blue-800 hover:underline"
                                  >
                                    [Jump to message {error.messageIndex + 1} →]
                                  </button>
                                </div>
                              </div>
                              <div className="mt-1 overflow-x-auto rounded bg-red-50 p-2 font-mono text-xs text-red-600">
                                {error.errorMessage}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}
                </div>
              )}
            </div>
          </CardContent>
        </Card>
      )}

      {/* EXISTING Conversation Preview */}
      <Card>
        <CardHeader>
          <CardTitle>Conversation Flow</CardTitle>
          <p className="mt-1 text-sm text-gray-500">
            View conversation messages for individual tasks
          </p>
        </CardHeader>
        <CardContent>
          {runData.tasks.some(
            (t) => t.conversation_parts && t.conversation_parts.length > 0,
          ) ? (
            <>
              {/* Task Selector */}
              <div className="mb-4">
                <Label htmlFor="task-select">Select Task</Label>
                <select
                  id="task-select"
                  value={selectedTaskId}
                  onChange={(e) => setSelectedTaskId(e.target.value)}
                  className="w-full rounded-md border border-gray-300 px-3 py-2 focus:ring-2 focus:ring-blue-500 focus:outline-none"
                >
                  <option value="">
                    Choose a task to view conversation...
                  </option>
                  {runData.tasks
                    .filter(
                      (task) =>
                        task.conversation_parts &&
                        task.conversation_parts.length > 0,
                    )
                    .map((task) => (
                      <option key={task.task_id} value={task.task_id}>
                        {task.task_id} ({task.success ? "Success" : "Failed"}) -{" "}
                        {task.conversation_parts?.length || 0} messages
                        {task.share_link ? " - 🔗" : ""}
                      </option>
                    ))}
                </select>
              </div>

              {/* Selected Task Conversation */}
              {selectedTaskId &&
                (() => {
                  const task = runData.tasks.find(
                    (t) => t.task_id === selectedTaskId,
                  );
                  if (!task || !task.conversation_parts) return null;

                  return (
                    <div className="space-y-4">
                      <div className="mb-2 flex items-center justify-between">
                        <h4 className="text-sm font-semibold text-gray-700">
                          Task: {task.task_id}
                        </h4>
                        <div className="flex items-center gap-2">
                          {task.modal_url && (
                            <a
                              href={task.modal_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="rounded bg-purple-100 px-3 py-1 text-xs text-purple-700 transition-colors hover:bg-purple-200"
                            >
                              📋 Modal Logs
                            </a>
                          )}
                          {task.share_link && (
                            <a
                              href={task.share_link}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="rounded bg-blue-100 px-3 py-1 text-xs text-blue-700 transition-colors hover:bg-blue-200"
                            >
                              🔗 View Share Link
                            </a>
                          )}
                          <span
                            className={`rounded px-2 py-1 text-xs ${
                              task.success
                                ? "bg-green-100 text-green-700"
                                : "bg-red-100 text-red-700"
                            }`}
                          >
                            {task.success ? "Success" : "Failed"}
                          </span>
                        </div>
                      </div>

                      <div className="max-h-[500px] space-y-2 overflow-y-auto">
                        {(task.conversation_parts as ModelMessage[]).map(
                          (msg, msgIdx) => (
                            <div
                              key={msgIdx}
                              data-message-index={msgIdx} // Add this attribute for jump-to functionality
                              className={`rounded-lg p-3 text-sm ${
                                msg.role === "user"
                                  ? "border-l-4 border-blue-400 bg-blue-50"
                                  : msg.role === "assistant"
                                    ? "border-l-4 border-green-400 bg-green-50"
                                    : msg.role === "system"
                                      ? "border-l-4 border-gray-400 bg-gray-50"
                                      : "border-l-4 border-yellow-400 bg-yellow-50"
                              }`}
                            >
                              <div className="mb-2 flex items-start justify-between">
                                <div className="font-semibold text-gray-700">
                                  {msg.role.toUpperCase()}
                                </div>
                                <div className="text-xs text-gray-500">
                                  Message {msgIdx + 1} of{" "}
                                  {task.conversation_parts?.length || 0}
                                </div>
                              </div>
                              <div className="space-y-2">
                                {(() => {
                                  // Handle string content
                                  if (typeof msg.content === "string") {
                                    return (
                                      <div className="break-words whitespace-pre-wrap text-gray-800">
                                        {msg.content}
                                      </div>
                                    );
                                  }

                                  // Handle array content (assistant messages often have multiple parts)
                                  if (Array.isArray(msg.content)) {
                                    return msg.content.map(
                                      (item: any, itemIdx: number) => (
                                        <div
                                          key={itemIdx}
                                          className="ml-2 border-l-2 border-gray-200 pl-3"
                                        >
                                          {/* Content type label */}
                                          <div className="mb-1 text-xs font-medium text-gray-500">
                                            {item.type
                                              ? `[${item.type}]`
                                              : "[unknown]"}
                                          </div>

                                          {/* Content based on type */}
                                          <div className="break-words whitespace-pre-wrap text-gray-800">
                                            {item.type === "text" ? (
                                              item.text || ""
                                            ) : item.type === "tool-call" ? (
                                              <div className="space-y-1">
                                                <div className="text-xs text-gray-600">
                                                  Tool: {item.toolName}
                                                </div>
                                                <div className="text-xs">
                                                  ID: {item.toolCallId}
                                                </div>
                                                <div className="overflow-x-auto rounded bg-gray-100 p-2 font-mono text-xs">
                                                  {(() => {
                                                    // Special handling for executeCode tool with functionToExecute
                                                    if (
                                                      item.toolName ===
                                                        TOOL_NAMES.RUN_CODE &&
                                                      item.input
                                                        ?.functionToExecute
                                                    ) {
                                                      return (
                                                        <div className="whitespace-pre-wrap">
                                                          {
                                                            item.input
                                                              .functionToExecute
                                                          }
                                                        </div>
                                                      );
                                                    }

                                                    // For other tools, show the full input JSON
                                                    return (
                                                      <div className="whitespace-pre-wrap">
                                                        {JSON.stringify(
                                                          item.input,
                                                          null,
                                                          2,
                                                        )}
                                                      </div>
                                                    );
                                                  })()}
                                                </div>
                                              </div>
                                            ) : item.type === "tool-result" ? (
                                              <div className="space-y-1">
                                                <div className="text-xs text-gray-600">
                                                  Result for: {item.toolCallId}
                                                </div>
                                                <div className="overflow-x-auto rounded bg-gray-100 p-2 text-xs">
                                                  {(() => {
                                                    // Handle tool result with value property
                                                    if (
                                                      item.output &&
                                                      typeof item.output ===
                                                        "object" &&
                                                      "value" in item.output
                                                    ) {
                                                      // If output.value is a string, display it with formatting preserved
                                                      if (
                                                        typeof item.output
                                                          .value === "string"
                                                      ) {
                                                        return (
                                                          <div className="font-mono whitespace-pre-wrap">
                                                            {item.output.value}
                                                          </div>
                                                        );
                                                      }
                                                      // If output.value is something else, stringify it
                                                      return (
                                                        <div className="whitespace-pre-wrap">
                                                          {JSON.stringify(
                                                            item.output.value,
                                                            null,
                                                            2,
                                                          )}
                                                        </div>
                                                      );
                                                    }

                                                    // Handle other object outputs
                                                    if (
                                                      typeof item.output ===
                                                      "object"
                                                    ) {
                                                      return (
                                                        <div className="whitespace-pre-wrap">
                                                          {JSON.stringify(
                                                            item.output,
                                                            null,
                                                            2,
                                                          )}
                                                        </div>
                                                      );
                                                    }

                                                    // Handle string outputs
                                                    return (
                                                      <div className="whitespace-pre-wrap">
                                                        {String(
                                                          item.output || "",
                                                        )}
                                                      </div>
                                                    );
                                                  })()}
                                                </div>
                                              </div>
                                            ) : (
                                              // Fallback for unknown types
                                              <div className="text-xs">
                                                {JSON.stringify(item, null, 2)}
                                              </div>
                                            )}
                                          </div>
                                        </div>
                                      ),
                                    );
                                  }

                                  // Fallback for other types
                                  return (
                                    <div className="break-words whitespace-pre-wrap text-gray-800">
                                      {JSON.stringify(msg.content, null, 2)}
                                    </div>
                                  );
                                })()}
                              </div>
                            </div>
                          ),
                        )}
                      </div>
                    </div>
                  );
                })()}

              {!selectedTaskId && (
                <div className="py-8 text-center text-gray-500">
                  Select a task above to view its conversation
                </div>
              )}
            </>
          ) : (
            <div className="py-8 text-center text-gray-500">
              No conversation data available. This run may have been cached
              without conversation details.
            </div>
          )}
        </CardContent>
      </Card>
    </>
  );
}
