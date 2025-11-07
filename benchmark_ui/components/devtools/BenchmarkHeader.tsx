/**
 * BenchmarkHeader Component
 * Top bar with title, filters, and action buttons
 */

import { Button } from '@/components/ui/button';
import { FolderOpen, Play, Plus } from 'lucide-react';

interface BenchmarkHeaderProps {
  canEdit: boolean;
  onSwitchToTreeView: () => void;
  onBatchImport: () => void;
  onCreateTest: () => void;
  onNewRun: () => void;
}

export const BenchmarkHeader = ({
  canEdit,
  onSwitchToTreeView,
  onBatchImport,
  onCreateTest,
  onNewRun
}: BenchmarkHeaderProps) => {
  return (
    <div className="flex items-center justify-between">
      <h2 className="text-2xl font-bold">Benchmark Runs</h2>

      {canEdit ? (
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={onSwitchToTreeView}>
            Switch to Tree View
            <span className="ml-2 rounded-full bg-blue-100 px-2 py-0.5 text-xs font-medium text-blue-700">
              Preview
            </span>
          </Button>
          <Button onClick={onBatchImport} variant="outline">
            <FolderOpen className="mr-2 h-4 w-4" />
            Batch Import
          </Button>
          <Button onClick={onCreateTest} variant="outline">
            <Plus className="mr-2 h-4 w-4" />
            Create Test
          </Button>
          <Button onClick={onNewRun} className="flex items-center gap-2">
            <Play className="h-4 w-4" />
            New Benchmark Run
          </Button>
        </div>
      ) : (
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={onSwitchToTreeView}>
            Switch to Tree View
            <span className="ml-2 rounded-full bg-blue-100 px-2 py-0.5 text-xs font-medium text-blue-700">
              Preview
            </span>
          </Button>
          <span className="rounded-md bg-gray-100 px-3 py-2 text-sm text-gray-500">
            View-only access • Only @altera.al users can create tests or run benchmarks
          </span>
        </div>
      )}
    </div>
  );
};
