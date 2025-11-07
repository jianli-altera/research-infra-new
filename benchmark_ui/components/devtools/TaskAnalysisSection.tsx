import { Loader2 } from 'lucide-react';
import { AnalysisDisplay } from './AnalysisDisplay';

interface TaskAnalysisSectionProps {
  taskDetail: any | null;
  isLoading: boolean;
  taskId: string | null;
}

/**
 * Component for displaying task-level analysis with loading and empty states.
 *
 * Handles three states:
 * 1. Loading - Shows spinner while fetching task detail
 * 2. Has analysis - Displays the analysis using AnalysisDisplay component
 * 3. No analysis - Shows message when analysis is not available
 */
export function TaskAnalysisSection({ taskDetail, isLoading, taskId }: TaskAnalysisSectionProps) {
  // Don't render anything if no task is selected
  if (!taskId) {
    return null;
  }

  // Loading state
  if (isLoading) {
    return (
      <div className="rounded border border-blue-200 bg-blue-50 p-3 text-xs text-gray-500">
        <Loader2 className="mr-2 inline h-3 w-3 animate-spin" />
        Loading analysis...
      </div>
    );
  }

  // Has analysis - display it
  if (taskDetail?.analysis) {
    return (
      <AnalysisDisplay analysis={taskDetail.analysis} title="Task Analysis" maxHeight="max-h-96" />
    );
  }

  // No analysis available
  if (taskDetail && !taskDetail.analysis) {
    return (
      <div className="rounded border border-gray-200 bg-gray-50 p-3 text-xs text-gray-500">
        No analysis available for this task.
      </div>
    );
  }

  // Fallback - shouldn't normally reach here
  return null;
}
