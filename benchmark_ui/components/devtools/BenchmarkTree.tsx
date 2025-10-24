'use client';

/**
 * Benchmark Tree Component
 * Tree view showing: Benchmark Run → Tasks → Executions
 */

import { Button } from '@/components/ui/button';
import { ChevronDown, ChevronRight, Loader2 } from 'lucide-react';
import { useEffect, useState } from 'react';

interface BenchmarkRun {
  benchmark_run_id: string;
  status: string;
  created_at?: string;
  completion_percentage?: number;
  execution_summary: { [key: string]: number };
}

interface BenchmarkRunDetail {
  benchmark_run_id: string;
  status: string;
  task_runs: { [key: string]: any };
  status_by_execution_id?: { [key: string]: string };
}

interface BenchmarkTreeProps {
  apiUrl: string;
  selectedBenchmarkRunId: string | null;
  selectedTaskId: string | null;
  selectedExecutionId: string | null;
  onSelectBenchmarkRun: (runId: string) => void;
  onSelectTask: (runId: string, taskId: string) => void;
  onSelectExecution: (runId: string, taskId: string, executionId: string) => void;
}

export function BenchmarkTree({
  apiUrl,
  selectedBenchmarkRunId,
  selectedTaskId,
  selectedExecutionId,
  onSelectBenchmarkRun,
  onSelectTask,
  onSelectExecution
}: BenchmarkTreeProps) {
  const [runs, setRuns] = useState<BenchmarkRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [expandedRuns, setExpandedRuns] = useState<Set<string>>(new Set());
  const [expandedTasks, setExpandedTasks] = useState<Set<string>>(new Set());
  const [runDetails, setRunDetails] = useState<Map<string, BenchmarkRunDetail>>(new Map());

  // Fetch benchmark runs list
  useEffect(() => {
    const fetchRuns = async () => {
      try {
        setLoading(true);
        const response = await fetch(`${apiUrl}/v1/benchmark-runs?page=1&page_size=20`);
        const data = await response.json();
        setRuns(data.runs || []);
      } catch (error) {
        console.error('Failed to fetch benchmark runs:', error);
      } finally {
        setLoading(false);
      }
    };

    fetchRuns();
  }, [apiUrl]);

  // Fetch run details when expanded
  const fetchRunDetails = async (runId: string) => {
    if (runDetails.has(runId)) return;

    try {
      const response = await fetch(`${apiUrl}/v1/benchmark-runs/${runId}`);
      const data = await response.json();
      setRunDetails((prev) => new Map(prev).set(runId, data));
    } catch (error) {
      console.error(`Failed to fetch details for run ${runId}:`, error);
    }
  };

  const toggleRun = (runId: string) => {
    const newExpanded = new Set(expandedRuns);
    if (newExpanded.has(runId)) {
      newExpanded.delete(runId);
    } else {
      newExpanded.add(runId);
      fetchRunDetails(runId);
    }
    setExpandedRuns(newExpanded);
  };

  const toggleTask = (taskKey: string) => {
    const newExpanded = new Set(expandedTasks);
    if (newExpanded.has(taskKey)) {
      newExpanded.delete(taskKey);
    } else {
      newExpanded.add(taskKey);
    }
    setExpandedTasks(newExpanded);
  };

  const getStatusColor = (status: string) => {
    switch (status?.toLowerCase()) {
      case 'completed':
      case 'success':
        return 'text-green-600';
      case 'running':
      case 'in_progress':
        return 'text-blue-600';
      case 'failed':
      case 'error':
        return 'text-red-600';
      default:
        return 'text-gray-600';
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center p-8">
        <Loader2 className="h-6 w-6 animate-spin text-gray-400" />
      </div>
    );
  }

  return (
    <div className="space-y-1">
      {runs.length === 0 ? (
        <p className="text-sm text-gray-500">No benchmark runs found</p>
      ) : (
        runs.map((run) => {
          const isExpanded = expandedRuns.has(run.benchmark_run_id);
          const details = runDetails.get(run.benchmark_run_id);
          const isSelected = selectedBenchmarkRunId === run.benchmark_run_id && !selectedTaskId;

          return (
            <div key={run.benchmark_run_id} className="space-y-1">
              {/* Benchmark Run */}
              <div
                className={`flex cursor-pointer items-center gap-1 rounded px-2 py-1.5 hover:bg-gray-100 ${
                  isSelected ? 'border border-blue-200 bg-blue-50' : ''
                }`}
              >
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-4 w-4 p-0"
                  onClick={() => toggleRun(run.benchmark_run_id)}
                >
                  {isExpanded ? (
                    <ChevronDown className="h-3 w-3" />
                  ) : (
                    <ChevronRight className="h-3 w-3" />
                  )}
                </Button>
                <div
                  className="flex-1 text-sm"
                  onClick={() => onSelectBenchmarkRun(run.benchmark_run_id)}
                >
                  <div className="truncate font-medium">{run.benchmark_run_id}</div>
                  <div className={`text-xs ${getStatusColor(run.status)}`}>
                    {run.status}
                    {run.completion_percentage !== undefined &&
                      ` • ${Math.round(run.completion_percentage)}%`}
                  </div>
                </div>
              </div>

              {/* Tasks (when expanded) */}
              {isExpanded && details && (
                <div className="ml-4 space-y-1">
                  {Object.entries(details.task_runs).map(([taskId, taskData]: [string, any]) => {
                    const taskKey = `${run.benchmark_run_id}-${taskId}`;
                    const isTaskExpanded = expandedTasks.has(taskKey);
                    const isTaskSelected =
                      selectedBenchmarkRunId === run.benchmark_run_id &&
                      selectedTaskId === taskId &&
                      !selectedExecutionId;

                    // Get executions for this task
                    const executions = taskData.executions || [];

                    return (
                      <div key={taskKey} className="space-y-1">
                        {/* Task */}
                        <div
                          className={`flex cursor-pointer items-center gap-1 rounded px-2 py-1 hover:bg-gray-100 ${
                            isTaskSelected ? 'border border-blue-200 bg-blue-50' : ''
                          }`}
                        >
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-4 w-4 p-0"
                            onClick={() => toggleTask(taskKey)}
                          >
                            {isTaskExpanded ? (
                              <ChevronDown className="h-3 w-3" />
                            ) : (
                              <ChevronRight className="h-3 w-3" />
                            )}
                          </Button>
                          <div
                            className="flex-1 text-xs"
                            onClick={() => onSelectTask(run.benchmark_run_id, taskId)}
                          >
                            <div className="truncate font-medium">{taskId}</div>
                            <div className={`text-xs ${getStatusColor(taskData.status)}`}>
                              {executions.length} execution{executions.length !== 1 ? 's' : ''}
                            </div>
                          </div>
                        </div>

                        {/* Executions (when task is expanded) */}
                        {isTaskExpanded && executions.length > 0 && (
                          <div className="ml-4 space-y-0.5">
                            {executions.map((execution: any) => {
                              const executionId = execution.execution_id || execution.id;
                              const isExecutionSelected =
                                selectedBenchmarkRunId === run.benchmark_run_id &&
                                selectedTaskId === taskId &&
                                selectedExecutionId === executionId;

                              return (
                                <div
                                  key={executionId}
                                  className={`flex cursor-pointer items-center gap-2 rounded px-2 py-1 hover:bg-gray-100 ${
                                    isExecutionSelected ? 'border border-blue-200 bg-blue-50' : ''
                                  }`}
                                  onClick={() =>
                                    onSelectExecution(run.benchmark_run_id, taskId, executionId)
                                  }
                                >
                                  <div className="flex-1 text-xs">
                                    <div className="truncate">
                                      {execution.trial_number !== undefined
                                        ? `Trial ${execution.trial_number}`
                                        : executionId}
                                    </div>
                                    <div
                                      className={`text-xs ${getStatusColor(
                                        details.status_by_execution_id?.[executionId] ||
                                          execution.status ||
                                          'unknown'
                                      )}`}
                                    >
                                      {details.status_by_execution_id?.[executionId] ||
                                        execution.status ||
                                        'unknown'}
                                    </div>
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })
      )}
    </div>
  );
}
