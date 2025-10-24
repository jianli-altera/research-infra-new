/**
 * Reusable progress indicator for batch operations
 *
 * Shows:
 * - Progress bar with percentage
 * - Success/error counts
 * - Current item being processed
 * - Cancel button (optional)
 */

import { Button } from '@/components/ui/button';
import { CheckCircle, XCircle } from 'lucide-react';

export interface BatchOperationProgressProps {
  /** Number of completed items */
  completed: number;

  /** Total number of items */
  total: number;

  /** Number of successful operations */
  successCount: number;

  /** Number of failed operations */
  errorCount: number;

  /** ID or description of current item (optional) */
  currentItem?: string;

  /** Cancel callback (optional) */
  onCancel?: () => void;

  /** Whether operation was cancelled */
  cancelled?: boolean;
}

export function BatchOperationProgress({
  completed,
  total,
  successCount,
  errorCount,
  currentItem,
  onCancel,
  cancelled
}: BatchOperationProgressProps) {
  const percentage = total > 0 ? Math.round((completed / total) * 100) : 0;
  const isComplete = completed >= total;

  return (
    <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-4">
      {/* Header with counts */}
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium text-slate-700">
          {cancelled ? (
            <span className="text-orange-600">Cancelled</span>
          ) : isComplete ? (
            <span className="text-green-600">Complete</span>
          ) : (
            <>
              Processing: {completed} / {total}
            </>
          )}
        </span>
        <span className="text-xs text-slate-500">{percentage}%</span>
      </div>

      {/* Progress bar */}
      <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
        <div
          className={`h-2 transition-all duration-300 ${
            cancelled
              ? 'bg-orange-500'
              : isComplete && errorCount === 0
                ? 'bg-green-600'
                : errorCount > 0
                  ? 'bg-yellow-500'
                  : 'bg-excelgreen'
          }`}
          style={{ width: `${percentage}%` }}
        />
      </div>

      {/* Success/Error counts */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3 text-xs">
          {successCount > 0 && (
            <div className="flex items-center gap-1 text-green-600">
              <CheckCircle className="h-3 w-3" />
              <span className="font-medium">{successCount} succeeded</span>
            </div>
          )}
          {errorCount > 0 && (
            <div className="flex items-center gap-1 text-red-600">
              <XCircle className="h-3 w-3" />
              <span className="font-medium">{errorCount} failed</span>
            </div>
          )}
        </div>

        {/* Cancel button */}
        {onCancel && !isComplete && !cancelled && (
          <Button
            variant="ghost"
            size="sm"
            onClick={onCancel}
            className="h-7 px-3 text-xs text-red-600 hover:bg-red-50 hover:text-red-700"
          >
            Cancel
          </Button>
        )}
      </div>

      {/* Current item */}
      {currentItem && !isComplete && !cancelled && (
        <div className="border-t border-slate-200 pt-2 text-xs text-slate-600">
          <span className="text-slate-400">Current:</span>{' '}
          <span className="font-medium">{currentItem}</span>
        </div>
      )}

      {/* Cancelled message */}
      {cancelled && (
        <div className="border-t border-orange-200 pt-2 text-xs text-orange-600">
          Operation was cancelled after processing {completed} of {total} items
        </div>
      )}
    </div>
  );
}
