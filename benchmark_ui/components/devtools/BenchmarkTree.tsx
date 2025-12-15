'use client';

/**
 * Benchmark Tree Component
 * Tree view showing: Benchmark Run → Tasks → Executions
 */

import { Button } from '@/components/ui/button';
import { useBenchmarkRun, useBenchmarkRuns, useBenchmarkTaskDetail } from '@/hooks/useBenchmarkApi';
import { sortTasksByStatusThenAlphabetically } from '@/lib/taskSorting';
import { ChevronDown, ChevronRight, Loader2 } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import ExecutionSummary from './ExecutionSummary';
import { ProgrammaticScoreBadge } from './ProgrammaticScoreBadge';

interface ScoreStats {
  avg: number;
  min: number;
  max: number;
  count: number;
}

interface BenchmarkRun {
  benchmark_run_id: string;
  status: string;
  created_at?: string;
  created_by?: string;
  total_executions: number;
  execution_summary: { [key: string]: number };
  avg_programmatic_score?: number | null;
  score_stats_by_type?: { [key: string]: ScoreStats } | null;
}

interface TaskScoreDetail {
  task_id: string;
  avg_programmatic_score?: number | null;
  score_stats_by_type?: { [key: string]: ScoreStats } | null;
}

interface BenchmarkRunDetail {
  benchmark_run_id: string;
  status: string;
  task_runs: { [key: string]: any };
  status_by_execution_id?: { [key: string]: string };
  task_score_details?: { [key: string]: TaskScoreDetail } | null;
}

interface BenchmarkTreeProps {
  apiUrl: string;
  selectedBenchmarkRunId: string | null;
  selectedTaskId: string | null;
  selectedExecutionId: string | null;
  onSelectBenchmarkRun: (runId: string) => void;
  onSelectTask: (runId: string, taskId: string) => void;
  onSelectExecution: (runId: string, taskId: string, executionId: string) => void;
  onScroll?: (event: React.UIEvent<HTMLDivElement>) => void;
  createdByFilter?: string;
  agentServerUrlFilter?: string;
  onRunsLoaded?: (runIds: string[]) => void;
}

export function BenchmarkTree({
  apiUrl,
  selectedBenchmarkRunId,
  selectedTaskId,
  selectedExecutionId,
  onSelectBenchmarkRun,
  onSelectTask,
  onSelectExecution,
  onScroll,
  createdByFilter,
  agentServerUrlFilter,
  onRunsLoaded
}: BenchmarkTreeProps) {
  const [expandedRuns, setExpandedRuns] = useState<Set<string>>(new Set());
  const [expandedTasks, setExpandedTasks] = useState<Set<string>>(new Set());

  // Pagination state
  const [currentPage, setCurrentPage] = useState(1);

  // Ref to prevent concurrent loads (synchronous guard since state updates are async)
  const loadingRef = useRef(false);

  // Reset page when filters change
  useEffect(() => {
    setCurrentPage(1);
  }, [createdByFilter, agentServerUrlFilter]);

  // SWR hook replaces all the manual fetching for the runs list
  const { runs, hasMore, isLoading } = useBenchmarkRuns({
    apiUrl,
    page: currentPage,
    pageSize: 20,
    createdBy: createdByFilter,
    agentServerUrl: agentServerUrlFilter
  });

  // Reset loading ref when SWR finishes loading (synchronized with actual fetch completion)
  useEffect(() => {
    if (!isLoading) {
      loadingRef.current = false;
    }
  }, [isLoading]);

  // Notify parent of loaded run IDs (including when empty after filter changes)
  useEffect(() => {
    if (onRunsLoaded) {
      onRunsLoaded(runs.map((run) => run.benchmark_run_id));
    }
  }, [runs, onRunsLoaded]);

  // Auto-expand runs and tasks based on selected items (for URL restoration and navigation)
  useEffect(() => {
    // If a task or execution is selected, ensure the run is expanded
    if (selectedBenchmarkRunId && (selectedTaskId || selectedExecutionId)) {
      setExpandedRuns((prev) => {
        if (!prev.has(selectedBenchmarkRunId)) {
          const next = new Set(prev);
          next.add(selectedBenchmarkRunId);
          return next;
        }
        return prev;
      });
    }

    // If an execution is selected, ensure the task is expanded
    if (selectedBenchmarkRunId && selectedTaskId && selectedExecutionId) {
      const taskKey = `${selectedBenchmarkRunId}-${selectedTaskId}`;
      setExpandedTasks((prev) => {
        if (!prev.has(taskKey)) {
          const next = new Set(prev);
          next.add(taskKey);
          return next;
        }
        return prev;
      });
    }
  }, [selectedBenchmarkRunId, selectedTaskId, selectedExecutionId]);

  // Load more runs when scrolling
  const loadMoreRuns = () => {
    // Check both ref and state for comprehensive guard
    if (loadingRef.current || isLoading || !hasMore) return;

    loadingRef.current = true;
    setCurrentPage((prev) => prev + 1);
  };

  // Handle scroll event to load more runs
  const handleScroll = (event: React.UIEvent<HTMLDivElement>) => {
    if (onScroll) {
      onScroll(event);
    }

    const target = event.currentTarget;
    const scrollThreshold = 200; // Load more when within 200px of bottom
    const scrollHeight = target.scrollHeight;
    const scrollTop = target.scrollTop;
    const clientHeight = target.clientHeight;
    const distanceFromBottom = scrollHeight - scrollTop - clientHeight;
    const isNearBottom = distanceFromBottom < scrollThreshold;

    if (isNearBottom && !isLoading && hasMore) {
      loadMoreRuns();
    }
  };

  const toggleRun = (runId: string) => {
    const newExpanded = new Set(expandedRuns);
    if (newExpanded.has(runId)) {
      newExpanded.delete(runId);
    } else {
      newExpanded.add(runId);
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

  // Show loading spinner on initial load
  if (isLoading && runs.length === 0) {
    return (
      <div className="flex h-full items-center justify-center border-r bg-white p-8">
        <Loader2 className="h-6 w-6 animate-spin text-gray-400" />
      </div>
    );
  }

  return (
    <div className="h-full overflow-y-auto border-r bg-white p-2" onScroll={handleScroll}>
      <div className="space-y-1">
        {runs.length === 0 ? (
          <p className="text-sm text-gray-500">
            {createdByFilter && agentServerUrlFilter
              ? `No runs found for creator "${createdByFilter}" and agent server URL "${agentServerUrlFilter}"`
              : createdByFilter
                ? `No runs found for creator "${createdByFilter}"`
                : agentServerUrlFilter
                  ? `No runs found for agent server URL "${agentServerUrlFilter}"`
                  : 'No benchmark runs found'}
          </p>
        ) : (
          <>
            {runs.map((run) => (
              <BenchmarkRunItem
                key={run.benchmark_run_id}
                run={run}
                apiUrl={apiUrl}
                isExpanded={expandedRuns.has(run.benchmark_run_id)}
                isSelected={selectedBenchmarkRunId === run.benchmark_run_id && !selectedTaskId}
                selectedTaskId={selectedTaskId}
                selectedExecutionId={selectedExecutionId}
                selectedBenchmarkRunId={selectedBenchmarkRunId}
                expandedTasks={expandedTasks}
                onToggle={() => toggleRun(run.benchmark_run_id)}
                onToggleTask={toggleTask}
                onSelectBenchmarkRun={onSelectBenchmarkRun}
                onSelectTask={onSelectTask}
                onSelectExecution={onSelectExecution}
              />
            ))}

            {/* Loading indicator when fetching more runs */}
            {isLoading && currentPage > 1 && (
              <div className="flex items-center justify-center py-4">
                <Loader2 className="h-4 w-4 animate-spin text-gray-400" />
                <span className="ml-2 text-sm text-gray-500">Loading more runs...</span>
              </div>
            )}

            {/* End of list indicator */}
            {!hasMore && runs.length > 0 && (
              <div className="py-4 text-center text-sm text-gray-400">No more runs to load</div>
            )}
          </>
        )}
      </div>
    </div>
  );
}

// Separate component for each run to avoid conditional hooks
function BenchmarkRunItem({
  run,
  apiUrl,
  isExpanded,
  isSelected,
  selectedTaskId,
  selectedExecutionId,
  selectedBenchmarkRunId,
  expandedTasks,
  onToggle,
  onToggleTask,
  onSelectBenchmarkRun,
  onSelectTask,
  onSelectExecution
}: {
  run: BenchmarkRun;
  apiUrl: string;
  isExpanded: boolean;
  isSelected: boolean;
  selectedTaskId: string | null;
  selectedExecutionId: string | null;
  selectedBenchmarkRunId: string | null;
  expandedTasks: Set<string>;
  onToggle: () => void;
  onToggleTask: (taskKey: string) => void;
  onSelectBenchmarkRun: (runId: string) => void;
  onSelectTask: (runId: string, taskId: string) => void;
  onSelectExecution: (runId: string, taskId: string, executionId: string) => void;
}) {
  // Only fetch details when expanded (conditional SWR is safe when key is null)
  const { run: details, isLoading: isLoadingDetails } = useBenchmarkRun(
    apiUrl,
    isExpanded ? run.benchmark_run_id : null
  );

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

  // Memoize sorted tasks to avoid re-sorting on every render
  const sortedTasks = useMemo(
    () =>
      details
        ? sortTasksByStatusThenAlphabetically(Object.entries(details.task_runs) as [string, any][])
        : [],
    [details?.task_runs]
  );

  return (
    <div key={run.benchmark_run_id} className="space-y-1">
      {/* Benchmark Run */}
      <div
        className={`flex cursor-pointer items-center gap-1 rounded px-2 py-1.5 hover:bg-gray-100 ${
          isSelected ? 'border border-blue-200 bg-blue-50' : ''
        }`}
        onClick={() => {
          // Expand the run if not already expanded
          if (!isExpanded) {
            onToggle();
          }
          // Select the benchmark run
          onSelectBenchmarkRun(run.benchmark_run_id);
        }}
      >
        <Button
          variant="ghost"
          size="sm"
          className="h-4 w-4 p-0"
          onClick={(e) => {
            e.stopPropagation();
            onToggle();
          }}
        >
          {isLoadingDetails ? (
            <Loader2 className="h-3 w-3 animate-spin text-gray-400" />
          ) : isExpanded ? (
            <ChevronDown className="h-3 w-3" />
          ) : (
            <ChevronRight className="h-3 w-3" />
          )}
        </Button>
        <div className="flex flex-1 items-start justify-between gap-2 overflow-hidden">
          <div className="min-w-0 flex-1 text-sm">
            <div className="truncate font-medium">{run.benchmark_run_id}</div>
            <div className="text-xs text-gray-600">
              {run.created_by && <span>{run.created_by}</span>}
              {run.created_at && (
                <span>
                  {run.created_by && ' • '}
                  {new Date(run.created_at).toLocaleString()}
                </span>
              )}
              {run.total_executions > 0 && (
                <>
                  {' • '}
                  <ExecutionSummary
                    data={{
                      total_executions: run.total_executions,
                      execution_summary: run.execution_summary,
                      status: run.status
                    }}
                    mode="compact"
                  />
                </>
              )}
            </div>
          </div>
          {run.avg_programmatic_score !== null && run.avg_programmatic_score !== undefined && (
            <div className="flex-shrink-0">
              <ProgrammaticScoreBadge
                avgScore={run.avg_programmatic_score}
                scoreStatsByType={run.score_stats_by_type}
                size="sm"
              />
            </div>
          )}
        </div>
      </div>

      {/* Tasks (when expanded) */}
      {isExpanded && details && (
        <div className="ml-4 space-y-1">
          {sortedTasks.map(([taskId, taskData]: [string, any]) => {
            const taskKey = `${run.benchmark_run_id}-${taskId}`;
            const isTaskExpanded = expandedTasks.has(taskKey);

            return (
              <TaskItem
                key={taskKey}
                run={run}
                taskId={taskId}
                taskData={taskData}
                taskKey={taskKey}
                isTaskExpanded={isTaskExpanded}
                selectedBenchmarkRunId={selectedBenchmarkRunId}
                selectedTaskId={selectedTaskId}
                selectedExecutionId={selectedExecutionId}
                apiUrl={apiUrl}
                details={details}
                onToggleTask={onToggleTask}
                onSelectTask={onSelectTask}
                onSelectExecution={onSelectExecution}
              />
            );
          })}
        </div>
      )}
    </div>
  );
}

// Separate component for task items to enable conditional data fetching
function TaskItem({
  run,
  taskId,
  taskData,
  taskKey,
  isTaskExpanded,
  selectedBenchmarkRunId,
  selectedTaskId,
  selectedExecutionId,
  apiUrl,
  details,
  onToggleTask,
  onSelectTask,
  onSelectExecution
}: {
  run: BenchmarkRun;
  taskId: string;
  taskData: any;
  taskKey: string;
  isTaskExpanded: boolean;
  selectedBenchmarkRunId: string | null;
  selectedTaskId: string | null;
  selectedExecutionId: string | null;
  apiUrl: string;
  details: any;
  onToggleTask: (taskKey: string) => void;
  onSelectTask: (runId: string, taskId: string) => void;
  onSelectExecution: (runId: string, taskId: string, executionId: string) => void;
}) {
  // Fetch task details (with executions) when task is expanded
  const { taskDetail } = useBenchmarkTaskDetail(
    apiUrl,
    isTaskExpanded ? run.benchmark_run_id : null,
    isTaskExpanded ? taskId : null
  );

  const isTaskSelected =
    selectedBenchmarkRunId === run.benchmark_run_id &&
    selectedTaskId === taskId &&
    !selectedExecutionId;

  // Get executions from task detail (when expanded) or empty array
  const executions = taskDetail?.executions || [];

  const getStatusColor = (status: string) => {
    switch (status?.toLowerCase()) {
      case 'completed':
      case 'success':
        return 'text-green-600';
      case 'interrupted':
        return 'text-orange-500';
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
          onClick={(e) => {
            e.stopPropagation();
            onToggleTask(taskKey);
          }}
        >
          {isTaskExpanded ? (
            <ChevronDown className="h-3 w-3" />
          ) : (
            <ChevronRight className="h-3 w-3" />
          )}
        </Button>
        <div
          className="flex flex-1 items-start justify-between gap-2 overflow-hidden"
          onClick={() => {
            onSelectTask(run.benchmark_run_id, taskId);
            // Auto-expand task to show executions when clicked
            if (!isTaskExpanded) {
              onToggleTask(taskKey);
            }
          }}
        >
          <div className="min-w-0 flex-1 text-xs">
            <div className="truncate font-medium">{taskId}</div>
            {taskData.total_executions > 0 && (
              <div className="text-gray-600">
                <ExecutionSummary
                  data={{
                    total_executions: taskData.total_executions || 0,
                    execution_summary: taskData.execution_summary || {},
                    status: taskData.status
                  }}
                  mode="compact"
                />
              </div>
            )}
          </div>
          {details.task_score_details?.[taskId] && (
            <div className="flex-shrink-0">
              <ProgrammaticScoreBadge
                avgScore={details.task_score_details[taskId].avg_programmatic_score}
                scoreStatsByType={details.task_score_details[taskId].score_stats_by_type}
                size="sm"
              />
            </div>
          )}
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

            const score = execution.avg_verification_score;
            const isInterrupted = execution.status === 'interrupted';

            return (
              <div
                key={executionId}
                className={`flex cursor-pointer items-center gap-2 rounded px-2 py-1 hover:bg-gray-100 ${
                  isExecutionSelected
                    ? 'border border-blue-200 bg-blue-50'
                    : isInterrupted
                      ? 'bg-orange-50'
                      : ''
                }`}
                onClick={() => onSelectExecution(run.benchmark_run_id, taskId, executionId)}
              >
                <div className="flex-1 text-xs">
                  <div className="truncate">
                    {execution.metadata?.trial_number !== undefined
                      ? `Trial ${execution.metadata.trial_number}`
                      : executionId}
                    {isInterrupted && (
                      <span className="ml-1 text-orange-500" title="Execution was interrupted">
                        ⚠
                      </span>
                    )}
                  </div>
                  <div className={`text-xs ${getStatusColor(execution.status || 'unknown')}`}>
                    {execution.status || 'unknown'}
                  </div>
                </div>
                {score !== undefined && score !== null && (
                  <div className="flex-shrink-0 rounded bg-green-100 px-1.5 py-0.5">
                    <span className="text-xs font-semibold text-green-800">
                      {typeof score === 'number' ? score.toFixed(2) : score}
                    </span>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
