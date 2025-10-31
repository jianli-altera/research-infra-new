/**
 * useExecutionSummary Hook
 *
 * Processes execution summary data and computes aggregated statistics.
 * Memoized for performance - only recomputes when data changes.
 */

import { useMemo } from 'react';

export interface ExecutionSummaryData {
  total_executions: number;
  execution_summary: { [key: string]: number };
  status?: string;
}

export interface ExecutionStats {
  total: number;
  completed: number;
  agent_running: number;
  verifying: number;
  analysing: number;
  agent_failed: number;
  verification_failed: number;
  analysis_failed: number;
  cancelled: number;
  not_started: number;
  in_progress: number;
  failed: number;
  hasExecutions: boolean;
}

/**
 * Hook to compute execution statistics from raw execution summary data.
 *
 * Handles:
 * - Extracting individual status counts
 * - Computing aggregated counts (in_progress, failed)
 * - Calculating unaccounted executions for cancelled runs
 * - Distinguishing between cancelled vs not_started executions
 *
 * @param data - Execution summary data
 * @returns Computed execution statistics
 */
export function useExecutionSummary(data: ExecutionSummaryData): ExecutionStats {
  const { total_executions, execution_summary, status } = data;

  return useMemo(() => {
    // Return early if no executions
    if (!total_executions || total_executions === 0) {
      return {
        total: 0,
        completed: 0,
        agent_running: 0,
        verifying: 0,
        analysing: 0,
        agent_failed: 0,
        verification_failed: 0,
        analysis_failed: 0,
        cancelled: 0,
        not_started: 0,
        in_progress: 0,
        failed: 0,
        hasExecutions: false
      };
    }

    // Extract individual counts
    const completed = execution_summary.completed || 0;
    const agent_running = execution_summary.agent_running || 0;
    const verifying = execution_summary.verifying || 0;
    const analysing = execution_summary.analysing || 0;
    const agent_failed = execution_summary.agent_failed || 0;
    const verification_failed = execution_summary.verification_failed || 0;
    const analysis_failed = execution_summary.analysis_failed || 0;
    let cancelled = execution_summary.cancelled || 0;
    const not_started = execution_summary.not_started || 0;

    // Calculate unaccounted executions (legacy handling for old data)
    // If no cancelled count but run is cancelled, compute from difference
    if (cancelled === 0 && not_started === 0 && status?.toLowerCase() === 'cancelled') {
      const accountedExecutions = Object.values(execution_summary).reduce(
        (sum: number, count: number) => sum + (count || 0),
        0
      );
      const unaccounted = total_executions - accountedExecutions;
      if (unaccounted > 0) {
        cancelled = unaccounted;
      }
    }

    // Compute aggregated statistics
    const in_progress = agent_running + verifying + analysing;
    const failed = agent_failed + verification_failed + analysis_failed;

    return {
      total: total_executions,
      completed,
      agent_running,
      verifying,
      analysing,
      agent_failed,
      verification_failed,
      analysis_failed,
      cancelled,
      not_started,
      in_progress,
      failed,
      hasExecutions: true
    };
  }, [total_executions, execution_summary, status]); // Only recompute when data values change
}
