'use client';

/**
 * Benchmark Detail Pane Component
 * Shows details for selected benchmark run, task, or execution
 * Uses v1 API endpoints exclusively
 */

import { Loader2 } from 'lucide-react';
import { useEffect, useState } from 'react';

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
}

interface BenchmarkDetailPaneProps {
  apiUrl: string;
  benchmarkRunId: string | null;
  taskId: string | null;
  executionId: string | null;
  onDataFetched?: () => void;
  onLoadingChange?: (loading: boolean) => void;
}

export function BenchmarkDetailPane({
  apiUrl,
  benchmarkRunId,
  taskId,
  executionId,
  onDataFetched,
  onLoadingChange
}: BenchmarkDetailPaneProps) {
  const [runDetail, setRunDetail] = useState<BenchmarkRunDetail | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!benchmarkRunId) {
      setRunDetail(null);
      if (onLoadingChange) {
        onLoadingChange(false);
      }
      return;
    }

    const fetchRunDetail = async () => {
      try {
        setLoading(true);
        if (onLoadingChange) {
          onLoadingChange(true);
        }
        const response = await fetch(`${apiUrl}/v1/benchmark-runs/${benchmarkRunId}`);
        const data = await response.json();
        setRunDetail(data);
        // Notify parent that data was fetched
        if (onDataFetched) {
          onDataFetched();
        }
      } catch (error) {
        console.error('Failed to fetch run details:', error);
        setRunDetail(null);
      } finally {
        setLoading(false);
        if (onLoadingChange) {
          onLoadingChange(false);
        }
      }
    };

    fetchRunDetail();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [apiUrl, benchmarkRunId]);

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
    const execution = taskData?.executions?.find(
      (e: any) => e.execution_id === executionId || e.id === executionId
    );
    const executionStatus = runDetail.status_by_execution_id?.[executionId];

    return (
      <div className="space-y-6 p-6">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Execution Details</h2>
          <p className="mt-1 text-sm text-gray-500">
            Benchmark: {benchmarkRunId} • Task: {taskId}
          </p>
        </div>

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
                <dd className={getStatusColor(executionStatus || execution?.status || 'unknown')}>
                  {executionStatus || execution?.status || 'unknown'}
                </dd>
              </div>
              {execution?.trial_number !== undefined && (
                <div>
                  <dt className="text-gray-500">Trial Number</dt>
                  <dd>{execution.trial_number}</dd>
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
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Task Details</h2>
          <p className="mt-1 text-sm text-gray-500">Benchmark: {benchmarkRunId}</p>
        </div>

        <div className="space-y-4 rounded-lg border bg-white p-4">
          <div>
            <h3 className="mb-2 text-sm font-semibold text-gray-700">Task Info</h3>
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <div>
                <dt className="text-gray-500">Task ID</dt>
                <dd className="font-mono text-xs">{taskId}</dd>
              </div>
              <div>
                <dt className="text-gray-500">Status</dt>
                <dd className={getStatusColor(taskData?.status || 'unknown')}>
                  {taskData?.status || 'unknown'}
                </dd>
              </div>
              <div>
                <dt className="text-gray-500">Executions</dt>
                <dd>{taskData?.executions?.length || 0}</dd>
              </div>
            </dl>
          </div>

          {taskData?.metadata && Object.keys(taskData.metadata).length > 0 && (
            <div>
              <h3 className="mb-2 text-sm font-semibold text-gray-700">Metadata</h3>
              <pre className="overflow-x-auto rounded bg-gray-50 p-3 text-xs">
                {JSON.stringify(taskData.metadata, null, 2)}
              </pre>
            </div>
          )}

          {taskData?.executions && taskData.executions.length > 0 && (
            <div>
              <h3 className="mb-2 text-sm font-semibold text-gray-700">Executions</h3>
              <div className="space-y-2">
                {taskData.executions.map((execution: any) => {
                  const execId = execution.execution_id || execution.id;
                  return (
                    <div key={execId} className="rounded bg-gray-50 p-3 text-sm">
                      <div className="font-mono text-xs text-gray-600">{execId}</div>
                      <div
                        className={getStatusColor(
                          runDetail.status_by_execution_id?.[execId] ||
                            execution.status ||
                            'unknown'
                        )}
                      >
                        {runDetail.status_by_execution_id?.[execId] ||
                          execution.status ||
                          'unknown'}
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
  return (
    <div className="space-y-6 p-6">
      <div>
        <h2 className="text-2xl font-bold text-gray-900">Benchmark Run Details</h2>
        <p className="mt-1 text-sm text-gray-500">{benchmarkRunId}</p>
      </div>

      {/* Overview */}
      <div className="rounded-lg border bg-white p-4">
        <h3 className="mb-3 text-sm font-semibold text-gray-700">Overview</h3>
        <dl className="grid grid-cols-2 gap-4 text-sm">
          <div>
            <dt className="text-gray-500">Status</dt>
            <dd className={getStatusColor(runDetail.status)}>{runDetail.status}</dd>
          </div>
          {runDetail.created_by && (
            <div>
              <dt className="text-gray-500">Created By</dt>
              <dd>{runDetail.created_by}</dd>
            </div>
          )}
          <div>
            <dt className="text-gray-500">Created</dt>
            <dd>
              {runDetail.created_at ? new Date(runDetail.created_at).toLocaleString() : 'N/A'}
            </dd>
          </div>
          <div>
            <dt className="text-gray-500">Updated</dt>
            <dd>
              {runDetail.updated_at ? new Date(runDetail.updated_at).toLocaleString() : 'N/A'}
            </dd>
          </div>
          {runDetail.agent_commit_id && (
            <div>
              <dt className="text-gray-500">Agent Commit</dt>
              <dd className="font-mono text-xs">{runDetail.agent_commit_id}</dd>
            </div>
          )}
          {runDetail.description && (
            <div className="col-span-2">
              <dt className="text-gray-500">Description</dt>
              <dd>{runDetail.description}</dd>
            </div>
          )}
        </dl>
      </div>

      {/* Execution Summary */}
      <div className="rounded-lg border bg-white p-4">
        <h3 className="mb-3 text-sm font-semibold text-gray-700">Execution Summary</h3>
        <dl className="grid grid-cols-4 gap-4 text-sm">
          <div>
            <dt className="text-gray-500">Total Executions</dt>
            <dd className="text-lg font-semibold">
              {Object.values(runDetail.execution_summary).reduce(
                (sum: number, count: number) => sum + count,
                0
              )}
            </dd>
          </div>
          <div>
            <dt className="text-gray-500">Completed</dt>
            <dd className="text-lg font-semibold text-green-600">
              {runDetail.execution_summary.completed || 0}
            </dd>
          </div>
          <div>
            <dt className="text-gray-500">Agent Failed</dt>
            <dd className="text-lg font-semibold text-red-600">
              {runDetail.execution_summary.agent_failed || 0}
            </dd>
          </div>
          <div>
            <dt className="text-gray-500">Verification Failed</dt>
            <dd className="text-lg font-semibold text-orange-600">
              {runDetail.execution_summary.verification_failed || 0}
            </dd>
          </div>
          <div>
            <dt className="text-gray-500">Running</dt>
            <dd className="text-lg font-semibold text-blue-600">
              {runDetail.execution_summary.agent_running || 0}
            </dd>
          </div>
          <div>
            <dt className="text-gray-500">Verifying</dt>
            <dd className="text-lg font-semibold text-blue-600">
              {runDetail.execution_summary.verifying || 0}
            </dd>
          </div>
          <div>
            <dt className="text-gray-500">Analysing</dt>
            <dd className="text-lg font-semibold text-blue-600">
              {runDetail.execution_summary.analysing || 0}
            </dd>
          </div>
          <div>
            <dt className="text-gray-500">Cancelled</dt>
            <dd className="text-lg font-semibold text-gray-600">
              {runDetail.execution_summary.cancelled || 0}
            </dd>
          </div>
        </dl>
      </div>

      {/* Agent Configuration */}
      {(runDetail.agent_server_url || runDetail.api_url) && (
        <div className="rounded-lg border bg-white p-4">
          <h3 className="mb-3 text-sm font-semibold text-gray-700">Configuration</h3>
          <dl className="space-y-2 text-sm">
            {runDetail.agent_server_url && (
              <div>
                <dt className="text-gray-500">Agent Server URL</dt>
                <dd className="font-mono text-xs break-all">{runDetail.agent_server_url}</dd>
              </div>
            )}
            {runDetail.api_url && (
              <div>
                <dt className="text-gray-500">API URL</dt>
                <dd className="font-mono text-xs break-all">{runDetail.api_url}</dd>
              </div>
            )}
          </dl>
        </div>
      )}

      {/* Tasks */}
      <div className="rounded-lg border bg-white p-4">
        <h3 className="mb-3 text-sm font-semibold text-gray-700">
          Tasks ({Object.keys(runDetail.task_runs).length})
        </h3>
        <div className="max-h-96 space-y-2 overflow-y-auto">
          {Object.entries(runDetail.task_runs).map(([taskId, taskData]: [string, any]) => (
            <div key={taskId} className="rounded bg-gray-50 p-3">
              <div className="flex items-center justify-between">
                <div className="font-mono text-xs text-gray-600">{taskId}</div>
                <div className={`text-xs ${getStatusColor(taskData.status)}`}>
                  {taskData.status || 'unknown'}
                </div>
              </div>
              {taskData.executions && (
                <div className="mt-1 text-xs text-gray-500">
                  {taskData.executions.length} execution
                  {taskData.executions.length !== 1 ? 's' : ''}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Metadata */}
      {runDetail.metadata && Object.keys(runDetail.metadata).length > 0 && (
        <div className="rounded-lg border bg-white p-4">
          <h3 className="mb-3 text-sm font-semibold text-gray-700">Metadata</h3>
          <pre className="max-h-96 overflow-x-auto rounded bg-gray-50 p-3 text-xs">
            {JSON.stringify(runDetail.metadata, null, 2)}
          </pre>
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
