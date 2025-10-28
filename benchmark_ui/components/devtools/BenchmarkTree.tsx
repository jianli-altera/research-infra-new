'use client';

/**
 * Benchmark Tree Component
 * Tree view showing: Benchmark Run → Tasks → Executions
 */

import { Button } from '@/components/ui/button';
import { ChevronDown, ChevronRight, Loader2 } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';

interface BenchmarkRun {
  benchmark_run_id: string;
  status: string;
  created_at?: string;
  created_by?: string;
  total_executions: number;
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
  onScroll?: (event: React.UIEvent<HTMLDivElement>) => void;
  refreshTrigger?: number;
  loadingRunId?: string | null;
  createdByFilter?: string;
  agentServerUrlFilter?: string;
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
  refreshTrigger,
  loadingRunId,
  createdByFilter,
  agentServerUrlFilter
}: BenchmarkTreeProps) {
  const [runs, setRuns] = useState<BenchmarkRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [expandedRuns, setExpandedRuns] = useState<Set<string>>(new Set());
  const [expandedTasks, setExpandedTasks] = useState<Set<string>>(new Set());
  const [runDetails, setRunDetails] = useState<Map<string, BenchmarkRunDetail>>(new Map());

  // Pagination state
  const [currentPage, setCurrentPage] = useState(1);
  const [hasMore, setHasMore] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);

  // Ref to prevent concurrent loads (synchronous guard since state updates are async)
  const loadingRef = useRef(false);

  // Fetch benchmark runs list (refetch when filter changes)
  useEffect(() => {
    const fetchRuns = async () => {
      try {
        setLoading(true);
        // Reset loading ref to prevent stale state
        loadingRef.current = false;
        setLoadingMore(false);
        // Build URL with optional created_by and agent_server_url filters
        const params = new URLSearchParams({ page: '1', page_size: '20' });
        if (createdByFilter) {
          params.append('created_by', createdByFilter);
        }
        if (agentServerUrlFilter) {
          params.append('agent_server_url', agentServerUrlFilter);
        }
        const response = await fetch(`${apiUrl}/v1/benchmark-runs?${params}`);
        const data = await response.json();
        console.log('Initial fetch response:', data);
        console.log('has_more:', data.has_more, 'total runs:', data.runs?.length);
        setRuns(data.runs || []);
        // API returns has_more, not has_next
        const shouldHaveMore =
          data.has_more !== undefined ? data.has_more : data.runs?.length === 20;
        setHasMore(shouldHaveMore);
        setCurrentPage(1);
        console.log('Setting hasMore to:', shouldHaveMore);
      } catch (error) {
        console.error('Failed to fetch benchmark runs:', error);
      } finally {
        setLoading(false);
      }
    };

    fetchRuns();
  }, [apiUrl, createdByFilter, agentServerUrlFilter]);

  // Load more runs when scrolling
  const loadMoreRuns = async () => {
    // Check both ref and state for comprehensive guard
    // Ref provides synchronous guard, state provides UI feedback
    if (loadingRef.current || loadingMore || !hasMore) return;

    loadingRef.current = true;
    setLoadingMore(true);

    try {
      const nextPage = currentPage + 1;
      // Build URL with optional created_by and agent_server_url filters
      const params = new URLSearchParams({ page: String(nextPage), page_size: '20' });
      if (createdByFilter) {
        params.append('created_by', createdByFilter);
      }
      if (agentServerUrlFilter) {
        params.append('agent_server_url', agentServerUrlFilter);
      }
      const response = await fetch(`${apiUrl}/v1/benchmark-runs?${params}`);
      const data = await response.json();
      console.log(`Page ${nextPage} fetch response:`, data);

      if (data.runs && data.runs.length > 0) {
        setRuns((prev) => {
          // Deduplicate runs by benchmark_run_id
          const existingIds = new Set(prev.map((r) => r.benchmark_run_id));
          const newRuns = data.runs.filter(
            (r: BenchmarkRun) => !existingIds.has(r.benchmark_run_id)
          );
          return [...prev, ...newRuns];
        });
        setCurrentPage(nextPage);
        // API returns has_more, not has_next
        setHasMore(data.has_more || false);
        console.log(`Loaded page ${nextPage}, has_more: ${data.has_more}`);
      } else {
        setHasMore(false);
      }
    } catch (error) {
      console.error('Failed to fetch more runs:', error);
    } finally {
      loadingRef.current = false;
      setLoadingMore(false);
    }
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

    console.log('Scroll event:', {
      scrollHeight,
      scrollTop,
      clientHeight,
      distanceFromBottom,
      isNearBottom,
      loadingMore,
      hasMore
    });

    if (isNearBottom && !loadingMore && hasMore) {
      console.log('Triggering loadMoreRuns');
      loadMoreRuns();
    }
  };

  // Fetch run details when expanded
  const fetchRunDetails = async (runId: string, forceRefresh = false) => {
    if (!forceRefresh && runDetails.has(runId)) return;

    try {
      const response = await fetch(`${apiUrl}/v1/benchmark-runs/${runId}`);
      const data = await response.json();
      setRunDetails((prev) => new Map(prev).set(runId, data));
    } catch (error) {
      console.error(`Failed to fetch details for run ${runId}:`, error);
    }
  };

  // Refresh details for the selected run when detail pane fetches data
  useEffect(() => {
    if (selectedBenchmarkRunId && refreshTrigger && refreshTrigger > 0) {
      fetchRunDetails(selectedBenchmarkRunId, true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshTrigger]);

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
            {runs.map((run) => {
              const isExpanded = expandedRuns.has(run.benchmark_run_id);
              const details = runDetails.get(run.benchmark_run_id);
              const isSelected = selectedBenchmarkRunId === run.benchmark_run_id && !selectedTaskId;
              const isLoadingDetails = loadingRunId === run.benchmark_run_id;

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
                        toggleRun(run.benchmark_run_id);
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
                        toggleRun(run.benchmark_run_id);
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
                    <div className="flex-1 text-sm">
                      <div className="truncate font-medium">{run.benchmark_run_id}</div>
                      <div className="text-xs text-gray-600">
                        {run.created_by && <span>{run.created_by}</span>}
                        {run.created_at && (
                          <span>
                            {run.created_by && ' • '}
                            {new Date(run.created_at).toLocaleString()}
                          </span>
                        )}
                        {run.total_executions > 0 &&
                          (() => {
                            const completed = run.execution_summary.completed || 0;
                            const agent_running = run.execution_summary.agent_running || 0;
                            const verifying = run.execution_summary.verifying || 0;
                            const analysing = run.execution_summary.analysing || 0;
                            const agent_failed = run.execution_summary.agent_failed || 0;
                            const verification_failed =
                              run.execution_summary.verification_failed || 0;
                            let cancelled = run.execution_summary.cancelled || 0;

                            // Calculate unaccounted executions for cancelled runs
                            if (cancelled === 0 && run.status.toLowerCase() === 'cancelled') {
                              const accountedExecutions = Object.values(
                                run.execution_summary
                              ).reduce((sum: number, count: number) => sum + (count || 0), 0);
                              const unaccountedExecutions =
                                run.total_executions - accountedExecutions;
                              if (unaccountedExecutions > 0) {
                                cancelled = unaccountedExecutions;
                              }
                            }

                            const in_progress = agent_running + verifying + analysing;
                            const failed = agent_failed + verification_failed;

                            return (
                              <span>
                                {' • '}
                                <span>{run.total_executions}</span>
                                {completed > 0 && (
                                  <>
                                    {' • '}
                                    <span className="text-green-600">{completed} ✓</span>
                                  </>
                                )}
                                {in_progress > 0 && (
                                  <>
                                    {' • '}
                                    <span className="text-blue-600">{in_progress} ↻</span>
                                  </>
                                )}
                                {failed > 0 && (
                                  <>
                                    {' • '}
                                    <span className="text-red-600">{failed} ✗</span>
                                  </>
                                )}
                                {cancelled > 0 && (
                                  <>
                                    {' • '}
                                    <span className="text-gray-500">{cancelled} –</span>
                                  </>
                                )}
                              </span>
                            );
                          })()}
                      </div>
                    </div>
                  </div>

                  {/* Tasks (when expanded) */}
                  {isExpanded && details && (
                    <div className="ml-4 space-y-1">
                      {Object.entries(details.task_runs).map(
                        ([taskId, taskData]: [string, any]) => {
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
                                    {executions.length} execution
                                    {executions.length !== 1 ? 's' : ''}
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
                                          isExecutionSelected
                                            ? 'border border-blue-200 bg-blue-50'
                                            : ''
                                        }`}
                                        onClick={() =>
                                          onSelectExecution(
                                            run.benchmark_run_id,
                                            taskId,
                                            executionId
                                          )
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
                        }
                      )}
                    </div>
                  )}
                </div>
              );
            })}

            {/* Loading indicator when fetching more runs */}
            {loadingMore && (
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
