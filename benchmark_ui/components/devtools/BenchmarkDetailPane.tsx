'use client';

/**
 * Benchmark Detail Pane Component
 * Shows details for selected benchmark run, task, or execution
 * Uses v1 API endpoints exclusively
 */

import { Button } from '@/components/ui/button';
import { FastTooltip } from '@/components/ui/FastTooltip';
import {
  deleteBenchmarkRun,
  useBenchmarkRun,
  useBenchmarkTaskDetail,
  useBenchmarkTaskInfo
} from '@/hooks/useBenchmarkApi';
import { getAuthenticatedUrl } from '@/lib/api-client';
import {
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  FileSpreadsheet,
  Folder,
  Link,
  Loader2,
  XCircle
} from 'lucide-react';
import { useRouter, useSearchParams } from 'next/navigation';
import { useCallback, useMemo, useState } from 'react';
import { toast } from 'sonner';
import { mutate } from 'swr';
import { MODAL_API_BASE_URL } from './benchmark-types';
import ExecutionSummary from './ExecutionSummary';
import { ProgrammaticScoreBadge } from './ProgrammaticScoreBadge';

interface ScoreStats {
  avg: number;
  min: number;
  max: number;
  count: number;
}

interface TaskScoreDetail {
  task_id: string;
  avg_programmatic_score?: number | null;
  score_stats_by_type?: { [key: string]: ScoreStats } | null;
}

interface BenchmarkRunDetail {
  benchmark_run_id: string;
  status: string;
  created_at?: string;
  updated_at?: string;
  agent_commit_id?: string;
  agent_server_url?: string;
  api_url?: string;
  description?: string;
  created_by?: string;
  task_runs: { [key: string]: any };
  metadata: { [key: string]: any };
  status_by_execution_id?: { [key: string]: string };
  execution_summary: { [key: string]: number };
  total_executions: number;
  avg_programmatic_score?: number | null;
  score_stats_by_type?: { [key: string]: ScoreStats } | null;
  task_score_details?: { [key: string]: TaskScoreDetail } | null;
}

interface BenchmarkDetailPaneProps {
  apiUrl: string;
  benchmarkRunId: string | null;
  taskId: string | null;
  executionId: string | null;
  isRunInLoadedList?: boolean;
}

export function BenchmarkDetailPane({
  apiUrl,
  benchmarkRunId,
  taskId,
  executionId,
  isRunInLoadedList = true
}: BenchmarkDetailPaneProps) {
  const [isTaskMetadataExpanded, setIsTaskMetadataExpanded] = useState(false);
  const [isRunMetadataExpanded, setIsRunMetadataExpanded] = useState(false);
  const [taskSortBy, setTaskSortBy] = useState<'taskId' | 'score' | 'status'>('taskId');
  const [taskSortOrder, setTaskSortOrder] = useState<'asc' | 'desc'>('asc');
  const [isCancelling, setIsCancelling] = useState(false);

  const router = useRouter();
  const searchParams = useSearchParams();

  // SWR hook - automatically cached and shared with BenchmarkTree
  const { run: runDetail, isLoading: loading } = useBenchmarkRun(apiUrl, benchmarkRunId);

  // Fetch task detail when a task is selected
  // Must be called at top level (Rules of Hooks) - will only fetch when both IDs are present
  const { taskDetail } = useBenchmarkTaskDetail(apiUrl, benchmarkRunId, taskId);

  // Fetch task info from /v1/tasks/{task_id} when a task is selected
  const { taskInfo, isLoading: taskInfoLoading } = useBenchmarkTaskInfo(apiUrl, taskId);

  // Memoize sorted tasks to avoid re-sorting on every render
  // This MUST be before any conditional returns to follow Rules of Hooks
  const sortedTasks = useMemo(() => {
    if (!runDetail?.task_runs) return [];

    const tasks = Object.entries(runDetail.task_runs) as [string, any][];

    return tasks.sort((a, b) => {
      const [taskIdA, taskDataA] = a;
      const [taskIdB, taskDataB] = b;

      let comparison = 0;

      if (taskSortBy === 'score') {
        const scoreA = runDetail.task_score_details?.[taskIdA]?.avg_programmatic_score ?? -1;
        const scoreB = runDetail.task_score_details?.[taskIdB]?.avg_programmatic_score ?? -1;
        comparison = scoreB - scoreA; // Default desc for scores (high to low)
      } else if (taskSortBy === 'status') {
        const statusA = taskDataA?.status || 'unknown';
        const statusB = taskDataB?.status || 'unknown';
        comparison = statusA.localeCompare(statusB);
      } else {
        comparison = taskIdA.localeCompare(taskIdB);
      }

      return taskSortOrder === 'asc' ? comparison : -comparison;
    });
  }, [runDetail?.task_runs, runDetail?.task_score_details, taskSortBy, taskSortOrder]);

  const handleSort = (column: 'taskId' | 'score' | 'status') => {
    if (taskSortBy === column) {
      setTaskSortOrder(taskSortOrder === 'asc' ? 'desc' : 'asc');
    } else {
      setTaskSortBy(column);
      setTaskSortOrder(column === 'score' ? 'desc' : 'asc'); // Default desc for scores
    }
  };

  // Handle cancelling a benchmark run
  const handleCancelRun = useCallback(async () => {
    if (!benchmarkRunId || isCancelling) return;

    setIsCancelling(true);
    try {
      await deleteBenchmarkRun(apiUrl, benchmarkRunId);

      // Invalidate the SWR cache to refresh the data
      mutate(`${apiUrl}/v1/benchmark-runs/${benchmarkRunId}`);
      // Also invalidate the list cache to update the status there
      mutate((key) => typeof key === 'string' && key.includes('/v1/benchmark-runs'), undefined, {
        revalidate: true
      });

      toast.success(`Cancelled benchmark run ${benchmarkRunId}`);
    } catch (error) {
      console.error('Failed to cancel benchmark run:', error);
      toast.error(error instanceof Error ? error.message : 'Failed to cancel benchmark run');
    } finally {
      setIsCancelling(false);
    }
  }, [apiUrl, benchmarkRunId, isCancelling]);

  // Check if the run has any running executions
  const hasRunningExecutions = useMemo(() => {
    if (!runDetail?.execution_summary) return false;
    const runningCount = runDetail.execution_summary['running'] || 0;
    const inProgressCount = runDetail.execution_summary['in_progress'] || 0;
    return runningCount > 0 || inProgressCount > 0;
  }, [runDetail?.execution_summary]);

  // Check if run is in a cancellable state (not already cancelled or completed)
  const isCancellable = useMemo(() => {
    if (!runDetail?.status) return false;
    const status = runDetail.status.toLowerCase();
    return status !== 'cancelled' && status !== 'completed' && status !== 'failed';
  }, [runDetail?.status]);

  if (!benchmarkRunId) {
    return (
      <div className="flex h-full items-center justify-center">
        <p className="text-gray-500">Select a benchmark run, task, or execution to view details</p>
      </div>
    );
  }

  if (loading) {
    return (
      <div className="flex h-full items-center justify-center">
        <Loader2 className="h-8 w-8 animate-spin text-gray-400" />
      </div>
    );
  }

  if (!runDetail) {
    return (
      <div className="flex h-full items-center justify-center">
        <p className="text-red-500">Failed to load benchmark run details</p>
      </div>
    );
  }

  // If execution is selected, show execution details
  if (executionId && taskId) {
    const taskData = runDetail.task_runs[taskId];
    // Use taskDetail.executions which has the full execution data including metadata
    const execution = taskDetail?.executions?.find(
      (e: any) => e.execution_id === executionId || e.id === executionId
    );
    const executionStatus = runDetail.status_by_execution_id?.[executionId];
    const modalVolumeUrl = execution?.metadata?.modal_volume_url;
    const modalUrl = execution?.metadata?.modal_url;
    const outputFiles = execution?.output_files;
    const shareUrl = `${typeof window !== 'undefined' ? window.location.origin + window.location.pathname : ''}?benchmark_run_id=${benchmarkRunId}&task_id=${taskId}&execution_id=${executionId}`;

    // Helper to get file URL from path
    const getFileUrl = (path: string) => {
      const withoutLeadingSlash = path.replace(/^\//, '');
      return `${MODAL_API_BASE_URL}/files/${withoutLeadingSlash.startsWith('benchmarks/') ? withoutLeadingSlash : `benchmarks/${withoutLeadingSlash}`}`;
    };

    return (
      <div className="space-y-6 p-6">
        <div>
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-2xl font-bold text-gray-900">Execution Details</h2>
              <p className="mt-1 text-sm text-gray-500">
                Benchmark: {benchmarkRunId} • Task: {taskId}
              </p>
            </div>
            <div className="flex gap-2">
              {/* Share Link - only show if modal_url exists in metadata */}
              {modalUrl && (
                <Button variant="outline" size="sm" asChild title="View on Modal">
                  <a href={modalUrl} target="_blank" rel="noopener noreferrer">
                    <Link className="mr-1.5 h-3.5 w-3.5" />
                    Modal
                  </a>
                </Button>
              )}

              {/* Modal Volume URL */}
              {modalVolumeUrl && (
                <Button variant="outline" size="sm" asChild title="View Modal volume">
                  <a href={modalVolumeUrl} target="_blank" rel="noopener noreferrer">
                    <Folder className="mr-1.5 h-3.5 w-3.5" />
                    Volume
                  </a>
                </Button>
              )}

              {/* Output File - only show if output_files exists */}
              {outputFiles && outputFiles.length > 0 && (
                <Button variant="outline" size="sm" asChild title="View output file">
                  <a
                    href={getAuthenticatedUrl(`${MODAL_API_BASE_URL}/files${outputFiles[0]}`)}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <FileSpreadsheet className="mr-1.5 h-3.5 w-3.5" />
                    Output
                  </a>
                </Button>
              )}

              {/* Init File (from task) */}
              {taskInfo?.initial_files && taskInfo.initial_files.length > 0 && (
                <Button variant="outline" size="sm" asChild title="View init file">
                  <a
                    href={getAuthenticatedUrl(getFileUrl(taskInfo.initial_files[0]))}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <FileSpreadsheet className="mr-1.5 h-3.5 w-3.5" />
                    Initial
                  </a>
                </Button>
              )}

              {/* Golden File (from task) */}
              {(taskInfo?.golden_files?.length > 0 ||
                taskInfo?.reference_data_files?.length > 0) && (
                <Button variant="outline" size="sm" asChild title="View golden file">
                  <a
                    href={getAuthenticatedUrl(
                      getFileUrl(taskInfo.golden_files?.[0] || taskInfo.reference_data_files?.[0])
                    )}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <FileSpreadsheet className="mr-1.5 h-3.5 w-3.5" />
                    Golden
                  </a>
                </Button>
              )}
            </div>
          </div>
        </div>

        {(executionStatus === 'interrupted' || execution?.status === 'interrupted') && (
          <div className="flex items-start gap-3 rounded-lg border border-orange-200 bg-orange-50 p-4">
            <AlertTriangle className="mt-0.5 h-5 w-5 flex-shrink-0 text-orange-500" />
            <div>
              <h3 className="font-medium text-orange-800">Interrupted Execution</h3>
              <p className="mt-1 text-sm text-orange-700">
                This execution was interrupted before the agent finished responding. The output may
                be incomplete and was not verified.
              </p>
            </div>
          </div>
        )}

        <div className="space-y-4 rounded-lg border bg-white p-4">
          <div>
            <h3 className="mb-2 text-sm font-semibold text-gray-700">Execution Info</h3>
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <div>
                <dt className="text-gray-500">Execution ID</dt>
                <dd className="font-mono text-xs">{executionId}</dd>
              </div>
              <div>
                <dt className="text-gray-500">Status</dt>
                <dd
                  className={getStatusColor(
                    executionStatus || execution?.metadata?.status || 'unknown'
                  )}
                >
                  {executionStatus || execution?.metadata?.status || 'unknown'}
                </dd>
              </div>
              {execution?.metadata?.trial_number !== undefined && (
                <div>
                  <dt className="text-gray-500">Trial Number</dt>
                  <dd>{execution.metadata.trial_number}</dd>
                </div>
              )}
              {execution?.execution_context?.api_version?.commit && (
                <div>
                  <dt className="text-gray-500">API Commit</dt>
                  <dd className="font-mono text-xs">
                    {execution.execution_context.api_version.commit.slice(0, 8)}
                  </dd>
                </div>
              )}
            </dl>
          </div>

          {execution?.metadata && Object.keys(execution.metadata).length > 0 && (
            <div>
              <h3 className="mb-2 text-sm font-semibold text-gray-700">Metadata</h3>
              <pre className="overflow-x-auto rounded bg-gray-50 p-3 text-xs">
                {JSON.stringify(execution.metadata, null, 2)}
              </pre>
            </div>
          )}
        </div>
      </div>
    );
  }

  // If task is selected, show task details
  if (taskId) {
    const taskData = runDetail.task_runs[taskId];

    return (
      <div className="space-y-6 p-6">
        {/* Header with task ID as title and score badge */}
        <div>
          <div className="flex items-center gap-3">
            <h2 className="font-mono text-2xl font-bold text-gray-900">{taskId}</h2>
            {runDetail.task_score_details?.[taskId] && (
              <ProgrammaticScoreBadge
                avgScore={runDetail.task_score_details[taskId].avg_programmatic_score}
                scoreStatsByType={runDetail.task_score_details[taskId].score_stats_by_type}
                size="lg"
                showLabel={true}
              />
            )}
          </div>
          <p className="mt-1 text-sm text-gray-500">Benchmark: {benchmarkRunId}</p>
        </div>

        {/* Task Info from /v1/tasks/{task_id} */}
        {taskInfoLoading ? (
          <div className="rounded-lg border bg-white p-4">
            <div className="flex items-center justify-center">
              <Loader2 className="h-4 w-4 animate-spin text-gray-400" />
              <span className="ml-2 text-sm text-gray-500">Loading task info...</span>
            </div>
          </div>
        ) : taskInfo ? (
          <div className="rounded-lg border bg-white p-4">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-gray-700">Task Info</h3>
              <div className="flex gap-2">
                {taskInfo.initial_files && taskInfo.initial_files.length > 0 && (
                  <Button variant="outline" size="sm" asChild>
                    <a
                      href={getAuthenticatedUrl(
                        (() => {
                          const path = taskInfo.initial_files[0];
                          const withoutLeadingSlash = path.replace(/^\//, '');
                          return `${MODAL_API_BASE_URL}/files/${
                            withoutLeadingSlash.startsWith('benchmarks/')
                              ? withoutLeadingSlash
                              : `benchmarks/${withoutLeadingSlash}`
                          }`;
                        })()
                      )}
                      target="_blank"
                      rel="noopener noreferrer"
                      download
                    >
                      <FileSpreadsheet className="mr-1.5 h-3.5 w-3.5" />
                      Initial
                    </a>
                  </Button>
                )}
                {(taskInfo.golden_files && taskInfo.golden_files.length > 0) ||
                (taskInfo.reference_data_files && taskInfo.reference_data_files.length > 0) ? (
                  <Button variant="outline" size="sm" asChild>
                    <a
                      href={getAuthenticatedUrl(
                        (() => {
                          const path =
                            taskInfo.golden_files?.[0] || taskInfo.reference_data_files?.[0];
                          const withoutLeadingSlash = path.replace(/^\//, '');
                          return `${MODAL_API_BASE_URL}/files/${
                            withoutLeadingSlash.startsWith('benchmarks/')
                              ? withoutLeadingSlash
                              : `benchmarks/${withoutLeadingSlash}`
                          }`;
                        })()
                      )}
                      target="_blank"
                      rel="noopener noreferrer"
                      download
                    >
                      <FileSpreadsheet className="mr-1.5 h-3.5 w-3.5" />
                      Golden
                    </a>
                  </Button>
                ) : null}
              </div>
            </div>
            <div className="space-y-2 text-sm">
              {taskInfo.description && <div className="text-gray-900">{taskInfo.description}</div>}
              <div className="flex flex-wrap gap-3 text-xs text-gray-600">
                {taskInfo.tags && taskInfo.tags.length > 0 && (
                  <div className="flex items-center gap-1">
                    <span className="font-medium">Tags:</span>
                    <div className="flex flex-wrap gap-1">
                      {taskInfo.tags.map((tag: string) => (
                        <span key={tag} className="rounded bg-gray-100 px-1.5 py-0.5 text-gray-700">
                          {tag}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
                {taskInfo.source && (
                  <div>
                    <span className="font-medium">Source:</span> {taskInfo.source}
                  </div>
                )}
                {taskInfo.split && (
                  <div>
                    <span className="font-medium">Split:</span> {taskInfo.split}
                  </div>
                )}
              </div>
            </div>
          </div>
        ) : null}

        {/* Compact Overview */}
        <div className="rounded-lg border bg-white p-4">
          <div className="space-y-4">
            {/* Key Stats Row */}
            <div className="flex flex-wrap items-center gap-6">
              <div>
                <span className="text-sm text-gray-500">Status:</span>{' '}
                <span className={getStatusColor(taskData?.status || 'unknown')}>
                  {taskData?.status || 'unknown'}
                </span>
              </div>
              <div>
                <span className="text-sm text-gray-500">Executions:</span>{' '}
                <span className="text-sm">
                  {taskDetail?.executions?.length || taskData?.total_executions || 0}
                </span>
              </div>
            </div>

            {/* Execution Summary */}
            {taskDetail?.execution_summary &&
              Object.keys(taskDetail.execution_summary).length > 0 && (
                <div className="border-t pt-3">
                  <ExecutionSummary
                    data={{
                      total_executions:
                        taskDetail.executions?.length || taskData?.total_executions || 0,
                      execution_summary: taskDetail.execution_summary,
                      status: taskData?.status || 'unknown'
                    }}
                    mode="detailed"
                  />
                </div>
              )}

            {/* Metadata - only if exists */}
            {taskData?.metadata && Object.keys(taskData.metadata).length > 0 && (
              <div className="border-t pt-3">
                <button
                  onClick={() => setIsTaskMetadataExpanded(!isTaskMetadataExpanded)}
                  className="flex items-center gap-1 text-sm text-gray-700 hover:text-gray-900"
                >
                  {isTaskMetadataExpanded ? (
                    <ChevronDown className="h-4 w-4" />
                  ) : (
                    <ChevronRight className="h-4 w-4" />
                  )}
                  <span className="font-medium">Metadata</span>
                </button>
                {isTaskMetadataExpanded && (
                  <pre className="mt-2 overflow-x-auto rounded bg-gray-50 p-3 text-xs">
                    {JSON.stringify(taskData.metadata, null, 2)}
                  </pre>
                )}
              </div>
            )}
          </div>
        </div>

        <div className="space-y-4 rounded-lg border bg-white p-4">
          {taskDetail?.executions && taskDetail.executions.length > 0 && (
            <div>
              <h3 className="mb-2 text-sm font-semibold text-gray-700">Executions</h3>
              <div className="space-y-2">
                {taskDetail.executions.map((execution: any) => {
                  const execId = execution.execution_id || execution.id;
                  const status =
                    execution.status || runDetail.status_by_execution_id?.[execId] || 'unknown';
                  const score = execution.avg_verification_score;
                  const hasModalVolume = execution.metadata?.modal_volume_url;
                  const trialNumber = execution.metadata?.trial_number;

                  return (
                    <div
                      key={execId}
                      className="cursor-pointer rounded border border-gray-200 bg-white p-3 text-sm transition-colors hover:border-blue-300 hover:bg-blue-50"
                      onClick={() => {
                        // Navigate using Next.js router
                        const params = new URLSearchParams(searchParams.toString());
                        params.set('execution_id', execId);
                        router.push(`?${params.toString()}`, { scroll: false });
                      }}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0 flex-1">
                          <div className="mb-1 flex items-center gap-2">
                            {trialNumber !== undefined && trialNumber !== null && (
                              <span className="text-xs font-medium text-gray-700">
                                Trial {trialNumber}
                              </span>
                            )}
                            <span className={getStatusColor(status)}>{status}</span>
                          </div>
                          <div className="truncate font-mono text-xs text-gray-500">{execId}</div>
                        </div>
                        <div className="flex flex-shrink-0 items-center gap-2">
                          {score !== undefined && score !== null && (
                            <div className="rounded bg-green-100 px-2 py-1">
                              <span className="text-xs font-semibold text-green-800">
                                {typeof score === 'number' ? score.toFixed(2) : score}
                              </span>
                            </div>
                          )}
                          {hasModalVolume && (
                            <div className="text-blue-600" title="Has session files">
                              <svg
                                className="h-4 w-4"
                                fill="none"
                                stroke="currentColor"
                                viewBox="0 0 24 24"
                              >
                                <path
                                  strokeLinecap="round"
                                  strokeLinejoin="round"
                                  strokeWidth={2}
                                  d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
                                />
                              </svg>
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>
    );
  }

  // Show benchmark run details
  // Calculate the sum of all execution statuses in execution_summary
  const accountedExecutions = Object.values(runDetail.execution_summary).reduce<number>(
    (sum, count) => sum + (typeof count === 'number' ? count : 0),
    0
  );

  // Calculate unaccounted executions (likely cancelled or not yet started)
  const unaccountedExecutions = runDetail.total_executions - accountedExecutions;

  return (
    <div className="space-y-6 p-6">
      {/* Header with benchmark run ID as title */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <h2 className="font-mono text-2xl font-bold text-gray-900">{benchmarkRunId}</h2>
          {runDetail.avg_programmatic_score !== null &&
            runDetail.avg_programmatic_score !== undefined && (
              <ProgrammaticScoreBadge
                avgScore={runDetail.avg_programmatic_score}
                scoreStatsByType={runDetail.score_stats_by_type}
                size="lg"
                showLabel={true}
              />
            )}
          {!isRunInLoadedList && (
            <FastTooltip content="You're viewing a benchmark run from the URL that isn't in the left-side list">
              <svg
                className="h-5 w-5 flex-shrink-0 text-blue-600"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
                />
              </svg>
            </FastTooltip>
          )}
        </div>
        {/* Cancel button - show when run is cancellable */}
        {isCancellable && (
          <Button
            variant="outline"
            size="sm"
            onClick={handleCancelRun}
            disabled={isCancelling}
            className="border-red-300 text-red-600 hover:bg-red-50 hover:text-red-700"
          >
            {isCancelling ? (
              <>
                <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
                Cancelling...
              </>
            ) : (
              <>
                <XCircle className="mr-1.5 h-3.5 w-3.5" />
                Cancel Run
              </>
            )}
          </Button>
        )}
      </div>

      {/* Compact Overview & Execution Summary */}
      <div className="rounded-lg border bg-white p-4">
        <div className="space-y-4">
          {/* Key Stats Row */}
          <div className="flex flex-wrap items-center justify-between gap-6">
            <div className="flex flex-wrap items-center gap-6">
              <div>
                <span className="text-sm text-gray-500">Status:</span>{' '}
                <span className={getStatusColor(runDetail.status)}>{runDetail.status}</span>
              </div>
              {runDetail.created_by && (
                <div>
                  <span className="text-sm text-gray-500">Created By:</span>{' '}
                  <span className="text-sm">{runDetail.created_by}</span>
                </div>
              )}
              {runDetail.updated_at ? (
                <FastTooltip
                  content={`Updated: ${new Date(runDetail.updated_at).toLocaleString()}`}
                >
                  <div>
                    <span className="text-sm text-gray-500">Created:</span>{' '}
                    <span className="text-sm">
                      {runDetail.created_at
                        ? new Date(runDetail.created_at).toLocaleString()
                        : 'N/A'}
                    </span>
                  </div>
                </FastTooltip>
              ) : (
                <div>
                  <span className="text-sm text-gray-500">Created:</span>{' '}
                  <span className="text-sm">
                    {runDetail.created_at ? new Date(runDetail.created_at).toLocaleString() : 'N/A'}
                  </span>
                </div>
              )}
            </div>
            <div className="flex items-center gap-4">
              {runDetail.agent_server_url && (
                <FastTooltip content={runDetail.agent_server_url}>
                  <a
                    href={runDetail.agent_server_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-sm text-blue-600 underline hover:text-blue-800"
                  >
                    Agent Server
                  </a>
                </FastTooltip>
              )}
              {runDetail.api_url && (
                <FastTooltip content={runDetail.api_url}>
                  <a
                    href={runDetail.api_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-sm text-blue-600 underline hover:text-blue-800"
                  >
                    API URL
                  </a>
                </FastTooltip>
              )}
            </div>
          </div>

          {/* Execution Stats */}
          <div className="border-t pt-3">
            <ExecutionSummary
              data={{
                total_executions: runDetail.total_executions,
                execution_summary: runDetail.execution_summary,
                status: runDetail.status
              }}
              mode="detailed"
            />
          </div>

          {/* Additional Info */}
          {(runDetail.agent_commit_id ||
            runDetail.description ||
            runDetail.metadata?.api_version) && (
            <div className="space-y-2 border-t pt-3">
              {runDetail.agent_commit_id && (
                <div className="text-sm">
                  <span className="text-gray-500">Agent Commit:</span>{' '}
                  <span className="font-mono text-xs">{runDetail.agent_commit_id}</span>
                </div>
              )}
              {runDetail.metadata?.api_version?.commit && (
                <div className="text-sm">
                  <span className="text-gray-500">API Commit:</span>{' '}
                  <span className="font-mono text-xs">
                    {runDetail.metadata.api_version.commit.slice(0, 8)}
                  </span>
                </div>
              )}
              {runDetail.description && (
                <div className="text-sm">
                  <span className="text-gray-500">Description:</span>{' '}
                  <span>{runDetail.description}</span>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Tasks Table */}
      <div className="overflow-hidden rounded-lg border bg-white">
        <div className="border-b bg-gray-50 p-4">
          <h3 className="text-sm font-semibold text-gray-700">
            Tasks ({Object.keys(runDetail.task_runs).length})
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="border-b bg-gray-50 text-xs text-gray-600">
              <tr>
                <th
                  className="cursor-pointer p-3 text-left font-medium hover:bg-gray-100"
                  onClick={() => handleSort('taskId')}
                >
                  <div className="flex items-center gap-1">
                    Task ID
                    {taskSortBy === 'taskId' && (
                      <span className="text-gray-400">{taskSortOrder === 'asc' ? '↑' : '↓'}</span>
                    )}
                  </div>
                </th>
                <th
                  className="cursor-pointer p-3 text-left font-medium hover:bg-gray-100"
                  onClick={() => handleSort('status')}
                >
                  <div className="flex items-center gap-1">
                    Status
                    {taskSortBy === 'status' && (
                      <span className="text-gray-400">{taskSortOrder === 'asc' ? '↑' : '↓'}</span>
                    )}
                  </div>
                </th>
                <th className="p-3 text-left font-medium">Executions</th>
                <th
                  className="cursor-pointer p-3 text-right font-medium hover:bg-gray-100"
                  onClick={() => handleSort('score')}
                >
                  <div className="flex items-center justify-end gap-1">
                    Score
                    {taskSortBy === 'score' && (
                      <span className="text-gray-400">{taskSortOrder === 'asc' ? '↑' : '↓'}</span>
                    )}
                  </div>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {sortedTasks.map(([taskId, taskData]: [string, any]) => (
                <tr
                  key={taskId}
                  className="cursor-pointer transition-colors hover:bg-blue-50"
                  onClick={() => {
                    // Navigate to task detail view
                    const params = new URLSearchParams(searchParams.toString());
                    params.set('task_id', taskId);
                    params.delete('execution_id'); // Clear execution_id when selecting a task
                    router.push(`?${params.toString()}`, { scroll: false });
                  }}
                >
                  <td className="p-3">
                    <div className="max-w-md truncate font-mono text-xs text-gray-600">
                      {taskId}
                    </div>
                  </td>
                  <td className="p-3">
                    <ExecutionSummary
                      data={{
                        total_executions: taskData.total_executions || 0,
                        execution_summary: taskData.execution_summary || {},
                        status: taskData.status
                      }}
                      mode="compact"
                    />
                  </td>
                  <td className="p-3 text-sm text-gray-600">{taskData.total_executions || 0}</td>
                  <td className="p-3 text-right">
                    {runDetail.task_score_details?.[taskId] ? (
                      <div className="flex justify-end">
                        <ProgrammaticScoreBadge
                          avgScore={runDetail.task_score_details[taskId].avg_programmatic_score}
                          scoreStatsByType={
                            runDetail.task_score_details[taskId].score_stats_by_type
                          }
                          size="sm"
                        />
                      </div>
                    ) : (
                      <span className="text-xs text-gray-400">N/A</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Metadata */}
      {runDetail.metadata && Object.keys(runDetail.metadata).length > 0 && (
        <div className="rounded-lg border bg-white">
          <button
            onClick={() => setIsRunMetadataExpanded(!isRunMetadataExpanded)}
            className="flex w-full items-center justify-between p-4 text-left transition-colors hover:bg-gray-50"
          >
            <h3 className="text-sm font-semibold text-gray-700">
              Metadata ({Object.keys(runDetail.metadata).length})
            </h3>
            {isRunMetadataExpanded ? (
              <ChevronDown className="h-4 w-4 text-gray-500" />
            ) : (
              <ChevronRight className="h-4 w-4 text-gray-500" />
            )}
          </button>
          {isRunMetadataExpanded && (
            <div className="px-4 pb-4">
              <pre className="max-h-96 overflow-x-auto rounded bg-gray-50 p-3 text-xs">
                {JSON.stringify(runDetail.metadata, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function getStatusColor(status: string): string {
  switch (status?.toLowerCase()) {
    case 'completed':
    case 'success':
      return 'text-green-600 font-medium';
    case 'running':
    case 'in_progress':
      return 'text-blue-600 font-medium';
    case 'failed':
    case 'error':
      return 'text-red-600 font-medium';
    default:
      return 'text-gray-600';
  }
}
