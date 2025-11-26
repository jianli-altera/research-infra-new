import { shouldContinuePolling } from '@/lib/utils/executionStatus';
import { useEffect, useRef, useState } from 'react';
import useSWR from 'swr';

interface UseBenchmarkRunsParams {
  apiUrl: string;
  page?: number;
  pageSize?: number;
  createdBy?: string;
  agentServerUrl?: string;
}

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

interface BenchmarkRunsResponse {
  runs: BenchmarkRun[];
  page: number;
  page_size: number;
  total: number;
  has_more: boolean;
}

// Hook for fetching benchmark runs list with infinite scroll support
export function useBenchmarkRuns({
  apiUrl,
  page = 1,
  pageSize = 20,
  createdBy,
  agentServerUrl
}: UseBenchmarkRunsParams) {
  // Accumulate runs across pages for infinite scroll
  const [allRuns, setAllRuns] = useState<BenchmarkRun[]>([]);
  const prevFilterRef = useRef({ createdBy, agentServerUrl });

  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize)
  });

  if (createdBy) params.append('created_by', createdBy);
  if (agentServerUrl) params.append('agent_server_url', agentServerUrl);

  const key = `${apiUrl}/v1/benchmark-runs?${params}`;

  const { data, error, isLoading, mutate } = useSWR<BenchmarkRunsResponse>(key, {
    // Keep previous data while fetching new page
    keepPreviousData: true
  });

  // Reset accumulated runs when filters change
  useEffect(() => {
    const filtersChanged =
      prevFilterRef.current.createdBy !== createdBy ||
      prevFilterRef.current.agentServerUrl !== agentServerUrl;

    if (filtersChanged) {
      setAllRuns([]);
      prevFilterRef.current = { createdBy, agentServerUrl };
    }
  }, [createdBy, agentServerUrl]);

  // Accumulate runs when new data arrives
  useEffect(() => {
    if (data?.runs) {
      setAllRuns((prev) => {
        // If page is 1, replace all runs (filter changed or initial load)
        if (page === 1) {
          return data.runs;
        }

        // Otherwise, append new runs and deduplicate
        const existingIds = new Set(prev.map((r) => r.benchmark_run_id));
        const newRuns = data.runs.filter((r) => !existingIds.has(r.benchmark_run_id));
        return [...prev, ...newRuns];
      });
    }
  }, [data, page]);

  return {
    runs: allRuns,
    hasMore: data?.has_more || false,
    total: data?.total || 0,
    isLoading,
    isError: !!error,
    error,
    refetch: mutate
  };
}

// Hook for fetching single benchmark run details
export function useBenchmarkRun(apiUrl: string, runId: string | null) {
  const key = runId ? `${apiUrl}/v1/benchmark-runs/${runId}` : null;

  const { data, error, isLoading, mutate } = useSWR(key, {
    // Poll every 15 seconds if there are any non-terminal executions
    refreshInterval: (data) => {
      return shouldContinuePolling(data) ? 15000 : 0;
    }
  });

  return {
    run: data || null,
    isLoading,
    isError: !!error,
    error,
    refetch: mutate
  };
}

// Hook for fetching creators list
export function useBenchmarkCreators(apiUrl: string) {
  const { data, error, isLoading } = useSWR<{ creators: string[] }>(
    `${apiUrl}/v1/benchmark-runs/creators`
  );

  return {
    creators: data?.creators || [],
    isLoading,
    isError: !!error
  };
}

// Hook for fetching agent server URLs
export function useBenchmarkAgentServerUrls(apiUrl: string) {
  const { data, error, isLoading } = useSWR<{ agent_server_urls: string[] }>(
    `${apiUrl}/v1/benchmark-runs/agent-server-urls`
  );

  return {
    agentServerUrls: data?.agent_server_urls || [],
    isLoading,
    isError: !!error
  };
}

// Hook for fetching task execution details with analysis
export function useBenchmarkTaskDetail(
  apiUrl: string,
  benchmarkRunId: string | null,
  taskId: string | null
) {
  const key =
    benchmarkRunId && taskId ? `${apiUrl}/v1/benchmark-runs/${benchmarkRunId}/${taskId}` : null;

  const { data, error, isLoading, mutate } = useSWR(key);

  return {
    taskDetail: data || null,
    isLoading,
    isError: !!error,
    error,
    refetch: mutate
  };
}

// Hook for fetching task info from /v1/tasks/{task_id}
export function useBenchmarkTaskInfo(apiUrl: string, taskId: string | null) {
  const key = taskId ? `${apiUrl}/v1/tasks/${taskId}` : null;

  const { data, error, isLoading, mutate } = useSWR(key);

  return {
    taskInfo: data || null,
    isLoading,
    isError: !!error,
    error,
    refetch: mutate
  };
}

// Response type for delete benchmark run
export interface DeleteBenchmarkRunResponse {
  benchmark_run_id: string;
  status: string;
  cancelled_executions: number;
  cancelled_functions: number;
  message: string;
}

// Function to delete/cancel a benchmark run using v1 API
export async function deleteBenchmarkRun(
  apiUrl: string,
  benchmarkRunId: string
): Promise<DeleteBenchmarkRunResponse> {
  const token = typeof window !== 'undefined' ? localStorage.getItem('benchmark_auth_token') : null;

  const headers: Record<string, string> = {
    'Content-Type': 'application/json'
  };

  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const response = await fetch(`${apiUrl}/v1/benchmark-runs/${benchmarkRunId}`, {
    method: 'DELETE',
    headers
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({ error: 'Unknown error' }));
    throw new Error(errorData.error || `Failed to cancel benchmark run: ${response.status}`);
  }

  return response.json();
}
