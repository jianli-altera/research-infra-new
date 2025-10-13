import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { useState } from 'react';
import type { BenchmarkRun } from './benchmark-types';

interface NetworkAnalysisData {
  totalResponses: number;
  non200Count: number;
  errorRate: number;
  stackedData: any[];
  uniqueStatusCodes: number[];
  taskErrorAnalysis: {
    taskId: string;
    success: boolean | null;
    totalErrors: number;
    errorsByStatus: Record<number, number>;
    totalTimeMs: number;
  }[];
}

interface NetworkAnalysisProps {
  networkAnalysis: NetworkAnalysisData;
  runData: BenchmarkRun;
}

export function NetworkAnalysis({ networkAnalysis, runData }: NetworkAnalysisProps) {
  const [selectedNetworkTask, setSelectedNetworkTask] = useState<string>('');

  return (
    <>
      {/* Simple Statistics Banner */}
      <Card>
        <CardContent className="py-4">
          <div className="flex justify-around text-center">
            <div>
              <div className="text-2xl font-bold">{networkAnalysis.totalResponses}</div>
              <div className="text-sm text-gray-500">Total Responses</div>
            </div>
            <div>
              <div className="text-2xl font-bold text-red-600">{networkAnalysis.non200Count}</div>
              <div className="text-sm text-gray-500">Non-200 Responses</div>
            </div>
            <div>
              <div className="text-2xl font-bold">{networkAnalysis.errorRate.toFixed(1)}%</div>
              <div className="text-sm text-gray-500">Error Rate</div>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Table Display */}
      <Card>
        <CardHeader>
          <CardTitle>
            Non-200 Responses by URL
            {networkAnalysis.stackedData.length > 0 &&
              (() => {
                const firstUrl = networkAnalysis.stackedData[0].fullUrl;
                try {
                  const url = new URL(firstUrl);
                  return (
                    <span className="text-sm font-normal text-gray-500 ml-2">({url.origin})</span>
                  );
                } catch {
                  return null;
                }
              })()}
          </CardTitle>
        </CardHeader>
        <CardContent>
          {networkAnalysis.stackedData.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b">
                    <th className="text-left py-2">Endpoint</th>
                    {networkAnalysis.uniqueStatusCodes.map((status) => (
                      <th key={status} className="text-center px-2 py-2">
                        {status}
                      </th>
                    ))}
                    <th className="text-right py-2">Total</th>
                  </tr>
                </thead>
                <tbody>
                  {networkAnalysis.stackedData.map((row, idx) => (
                    <tr key={idx} className="border-b hover:bg-gray-50">
                      <td className="py-2 pr-4 truncate max-w-xs" title={row.fullUrl}>
                        {row.url}
                      </td>
                      {networkAnalysis.uniqueStatusCodes.map((status) => (
                        <td key={status} className="text-center px-2 py-2">
                          {row[`status_${status}`] ? (
                            <span
                              className={`inline-block px-2 py-1 text-xs rounded ${
                                status >= 500
                                  ? 'bg-red-100 text-red-700'
                                  : 'bg-amber-100 text-amber-700'
                              }`}
                            >
                              {row[`status_${status}`]}
                            </span>
                          ) : (
                            '-'
                          )}
                        </td>
                      ))}
                      <td className="text-right py-2 font-semibold">{row.total}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-gray-500">No non-200 responses found</p>
          )}
        </CardContent>
      </Card>

      {/* Task Error Breakdown */}
      {networkAnalysis.taskErrorAnalysis.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Error Breakdown by Task</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {/* Left Panel - Task List */}
              <div className="border rounded-lg p-4">
                <h3 className="text-sm font-semibold mb-3">Tasks with Errors</h3>
                <div className="space-y-2 max-h-96 overflow-y-auto">
                  {networkAnalysis.taskErrorAnalysis.map((task) => (
                    <div
                      key={task.taskId}
                      onClick={() => setSelectedNetworkTask(task.taskId)}
                      className={`p-3 rounded cursor-pointer transition-colors ${
                        selectedNetworkTask === task.taskId
                          ? 'bg-blue-50 border border-blue-300'
                          : 'bg-gray-50 hover:bg-gray-100'
                      }`}
                    >
                      <div className="flex justify-between items-start mb-2">
                        <div className="flex-1">
                          <div className="text-sm font-medium truncate">
                            {task.taskId.length > 30
                              ? task.taskId.slice(0, 27) + '...'
                              : task.taskId}
                          </div>
                          <div className="flex items-center gap-2 mt-1">
                            <span
                              className={`text-xs px-1.5 py-0.5 rounded ${
                                task.success
                                  ? 'bg-green-100 text-green-700'
                                  : 'bg-red-100 text-red-700'
                              }`}
                            >
                              {task.success ? 'Success' : 'Failed'}
                            </span>
                            <span className="text-xs text-gray-500">
                              {(task.totalTimeMs / 1000 / 60).toFixed(1)} min
                            </span>
                          </div>
                        </div>
                        <div className="text-right">
                          <div className="text-lg font-bold text-red-600">{task.totalErrors}</div>
                          <div className="text-xs text-gray-500">errors</div>
                        </div>
                      </div>

                      {/* Mini bar chart of error distribution */}
                      <div className="flex gap-1 h-6">
                        {Object.entries(task.errorsByStatus)
                          .sort(([a], [b]) => Number(a) - Number(b))
                          .map(([status, count]) => {
                            const percentage = (count / task.totalErrors) * 100;
                            return (
                              <div
                                key={status}
                                className="relative"
                                style={{
                                  width: `${percentage}%`,
                                  backgroundColor: Number(status) >= 500 ? '#ef4444' : '#f59e0b',
                                  minWidth: '2px'
                                }}
                                title={`${status}: ${count}`}
                              >
                                <span className="absolute top-0 left-0 text-xs text-white px-1 whitespace-nowrap overflow-hidden">
                                  {Number(status)}
                                </span>
                              </div>
                            );
                          })}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Right Panel - Task Details */}
              <div className="border rounded-lg p-4">
                <h3 className="text-sm font-semibold mb-3">Error Details</h3>
                {selectedNetworkTask ? (
                  (() => {
                    const selectedTask = runData.tasks.find(
                      (t) => t.task_id === selectedNetworkTask
                    );
                    const taskAnalysis = networkAnalysis.taskErrorAnalysis.find(
                      (t) => t.taskId === selectedNetworkTask
                    );

                    if (!selectedTask || !taskAnalysis) return null;

                    // Group errors by URL and status
                    const errorDetails: Record<string, Record<number, number>> = {};
                    if (selectedTask.network_trace) {
                      selectedTask.network_trace
                        .filter((entry) => entry.type === 'response' && entry.status >= 400)
                        .forEach((response) => {
                          if (response.type === 'response') {
                            let url = response.url;
                            try {
                              const parsed = new URL(url);
                              url = parsed.pathname;
                            } catch {}

                            if (!errorDetails[url]) errorDetails[url] = {};
                            errorDetails[url][response.status] =
                              (errorDetails[url][response.status] || 0) + 1;
                          }
                        });
                    }

                    return (
                      <div className="space-y-3">
                        {/* Task Summary */}
                        <div className="bg-gray-50 p-3 rounded">
                          <div className="text-xs text-gray-600 mb-1">Task ID</div>
                          <div className="text-sm font-medium break-all">
                            {selectedTask.task_id}
                          </div>
                          <div className="grid grid-cols-2 gap-2 mt-2">
                            <div>
                              <span className="text-xs text-gray-600">Total Errors: </span>
                              <span className="text-sm font-semibold text-red-600">
                                {taskAnalysis.totalErrors}
                              </span>
                            </div>
                            <div>
                              <span className="text-xs text-gray-600">Duration: </span>
                              <span className="text-sm font-semibold">
                                {(taskAnalysis.totalTimeMs / 1000 / 60).toFixed(1)} min
                              </span>
                            </div>
                          </div>
                        </div>

                        {/* Error breakdown by status */}
                        <div>
                          <div className="text-xs font-semibold text-gray-700 mb-2">
                            By Status Code
                          </div>
                          <div className="space-y-1">
                            {Object.entries(taskAnalysis.errorsByStatus)
                              .sort(([, a], [, b]) => b - a)
                              .map(([status, count]) => (
                                <div key={status} className="flex items-center justify-between">
                                  <div className="flex items-center gap-2">
                                    <div
                                      className="w-3 h-3 rounded"
                                      style={{
                                        backgroundColor:
                                          Number(status) >= 500 ? '#ef4444' : '#f59e0b'
                                      }}
                                    />
                                    <span className="text-sm">Status {status}</span>
                                  </div>
                                  <span className="text-sm font-semibold">{count}</span>
                                </div>
                              ))}
                          </div>
                        </div>

                        {/* Error breakdown by URL */}
                        <div>
                          <div className="text-xs font-semibold text-gray-700 mb-2">
                            By Endpoint
                          </div>
                          <div className="space-y-1 max-h-48 overflow-y-auto">
                            {Object.entries(errorDetails)
                              .sort(([, a], [, b]) => {
                                const totalA = Object.values(a).reduce((sum, c) => sum + c, 0);
                                const totalB = Object.values(b).reduce((sum, c) => sum + c, 0);
                                return totalB - totalA;
                              })
                              .map(([url, statuses]) => {
                                const total = Object.values(statuses).reduce(
                                  (sum, c) => sum + c,
                                  0
                                );
                                return (
                                  <div key={url} className="text-xs p-2 bg-gray-50 rounded">
                                    <div className="font-medium truncate">{url}</div>
                                    <div className="flex gap-2 mt-1">
                                      {Object.entries(statuses).map(([status, count]) => (
                                        <span key={status} className="text-gray-600">
                                          {status}: {count}
                                        </span>
                                      ))}
                                      <span className="font-semibold ml-auto">Total: {total}</span>
                                    </div>
                                  </div>
                                );
                              })}
                          </div>
                        </div>
                      </div>
                    );
                  })()
                ) : (
                  <div className="text-center text-gray-500 py-8">
                    Select a task to view error details
                  </div>
                )}
              </div>
            </div>
          </CardContent>
        </Card>
      )}
    </>
  );
}
