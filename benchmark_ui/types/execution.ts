/**
 * Execution status types
 *
 * These match the ExecutionStatus enum from the backend (fundamental-ocean/models.py)
 * and should be kept in sync.
 */

export enum ExecutionStatus {
  AGENT_RUNNING = 'agent_running',
  VERIFYING = 'verifying',
  ANALYSING = 'analysing',
  COMPLETED = 'completed',
  AGENT_FAILED = 'agent_failed',
  VERIFICATION_FAILED = 'verification_failed',
  ANALYSIS_FAILED = 'analysis_failed',
  CANCELLED = 'cancelled',
  NOT_STARTED = 'not_started'
}

/**
 * Task status types (computed from execution statuses)
 */
export enum TaskStatus {
  AGENT_FAILED = 'agent_failed',
  VERIFICATION_FAILED = 'verification_failed',
  RUNNING = 'running',
  PARTIAL = 'partial',
  COMPLETED = 'completed',
  CANCELLED = 'cancelled',
  NOT_STARTED = 'not_started',
  UNKNOWN = 'unknown'
}

/**
 * Benchmark run status types
 */
export enum BenchmarkRunStatus {
  RUNNING = 'running',
  ANALYSING = 'analysing',
  COMPLETED = 'completed',
  FAILED = 'failed',
  CANCELLED = 'cancelled',
  TIMEOUT = 'timeout'
}
