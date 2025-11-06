/**
 * Utility functions for working with execution and benchmark run statuses
 */

import { BenchmarkRunStatus, ExecutionStatus } from '@/types/execution';

/**
 * Check if an execution is in a terminal state
 * Terminal states: completed, agent_failed, verification_failed, analysis_failed, cancelled
 */
export function isExecutionTerminal(status: string): boolean {
  const terminalStates = [
    ExecutionStatus.COMPLETED,
    ExecutionStatus.AGENT_FAILED,
    ExecutionStatus.VERIFICATION_FAILED,
    ExecutionStatus.ANALYSIS_FAILED,
    ExecutionStatus.CANCELLED
  ];
  return terminalStates.includes(status as ExecutionStatus);
}

/**
 * Check if there are any non-terminal executions in the run data
 */
export function hasNonTerminalExecutions(data: any): boolean {
  if (!data?.status_by_execution_id) return false;

  const executionStatuses = Object.values(data.status_by_execution_id) as string[];
  return executionStatuses.some((status) => !isExecutionTerminal(status));
}

/**
 * Determine if polling should continue for a benchmark run
 * Uses a three-tier decision process:
 * 1. Check if run is in terminal state (stop immediately)
 * 2. Check execution-level status if available (fine-grained control)
 * 3. Fallback to run status if execution data is missing
 */
export function shouldContinuePolling(data: any): boolean {
  if (!data) return false;

  // Stop polling if run is in a terminal state
  const terminalRunStates = [
    BenchmarkRunStatus.COMPLETED,
    BenchmarkRunStatus.FAILED,
    BenchmarkRunStatus.CANCELLED,
    BenchmarkRunStatus.TIMEOUT
  ];
  if (terminalRunStates.includes(data.status as BenchmarkRunStatus)) {
    return false;
  }

  // If we have execution-level status data, use it for fine-grained control
  if (data?.status_by_execution_id && Object.keys(data.status_by_execution_id).length > 0) {
    return hasNonTerminalExecutions(data);
  }

  // Fallback: check if the run itself is still active
  const isRunActive =
    data.status === BenchmarkRunStatus.RUNNING || data.status === BenchmarkRunStatus.ANALYSING;
  return isRunActive;
}
