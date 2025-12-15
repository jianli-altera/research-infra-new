/**
 * ExecutionSummary Component
 *
 * Reusable component for displaying execution statistics summary.
 * Shows total count and breakdown by status (completed, running, failed, etc.)
 *
 * Can be rendered in two modes:
 * - "detailed": Full text labels (e.g., "Completed: 5")
 * - "compact": Symbols only (e.g., "5 ✓")
 */

import { ExecutionSummaryData, useExecutionSummary } from '@/hooks/useExecutionSummary';
import React from 'react';

interface ExecutionSummaryProps {
  data: ExecutionSummaryData;
  mode?: 'detailed' | 'compact';
  className?: string;
}

export const ExecutionSummary: React.FC<ExecutionSummaryProps> = ({
  data,
  mode = 'detailed',
  className = ''
}) => {
  // Use hook for all computation logic (memoized)
  const stats = useExecutionSummary(data);

  // Return null if no executions
  if (!stats.hasExecutions) {
    return null;
  }

  if (mode === 'compact') {
    return (
      <span className={className}>
        <span>{stats.total}</span>
        {stats.completed > 0 && (
          <>
            {' • '}
            <span className="text-green-600">{stats.completed} ✓</span>
          </>
        )}
        {stats.in_progress > 0 && (
          <>
            {' • '}
            <span className="text-blue-600">{stats.in_progress} ↻</span>
          </>
        )}
        {stats.failed > 0 && (
          <>
            {' • '}
            <span className="text-red-600">{stats.failed} ✗</span>
          </>
        )}
        {stats.cancelled > 0 && (
          <>
            {' • '}
            <span className="text-gray-500">{stats.cancelled} –</span>
          </>
        )}
        {stats.not_started > 0 && (
          <>
            {' • '}
            <span className="text-gray-400">{stats.not_started} ○</span>
          </>
        )}
        {stats.interrupted > 0 && (
          <>
            {' • '}
            <span className="text-orange-500">{stats.interrupted} ⚠</span>
          </>
        )}
      </span>
    );
  }

  // Detailed mode
  return (
    <div className={`flex flex-wrap items-center gap-4 text-sm ${className}`}>
      <div className="font-semibold text-gray-700">
        Total: <span className="text-base">{stats.total}</span>
      </div>
      {stats.completed > 0 && (
        <div className="font-medium text-green-600">Completed: {stats.completed}</div>
      )}
      {stats.agent_running > 0 && (
        <div className="font-medium text-blue-600">Running: {stats.agent_running}</div>
      )}
      {stats.verifying > 0 && (
        <div className="font-medium text-blue-600">Verifying: {stats.verifying}</div>
      )}
      {stats.agent_failed > 0 && (
        <div className="font-medium text-red-600">Agent Failed: {stats.agent_failed}</div>
      )}
      {stats.verification_failed > 0 && (
        <div className="font-medium text-orange-600">
          Verification Failed: {stats.verification_failed}
        </div>
      )}
      {stats.cancelled > 0 && (
        <div className="font-medium text-gray-600">Cancelled: {stats.cancelled}</div>
      )}
      {stats.not_started > 0 && (
        <div className="font-medium text-gray-400">Not Started: {stats.not_started}</div>
      )}
      {stats.interrupted > 0 && (
        <div className="font-medium text-orange-500">Interrupted: {stats.interrupted}</div>
      )}
    </div>
  );
};

export default ExecutionSummary;
