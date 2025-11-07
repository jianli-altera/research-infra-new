/**
 * BenchmarkTreeView Component
 * Wrapper for the tree view layout with header and controls
 */

import { Button } from '@/components/ui/button';
import { Plus } from 'lucide-react';
import { TreeViewLayout } from './TreeViewLayout';

interface BenchmarkTreeViewProps {
  apiUrl: string;
  onSwitchToListView: () => void;
  onNewRun: () => void;
}

export const BenchmarkTreeView = ({
  apiUrl,
  onSwitchToListView,
  onNewRun
}: BenchmarkTreeViewProps) => {
  return (
    <div className="absolute inset-0 flex flex-col bg-white">
      <div className="flex items-center justify-between border-b bg-white px-6 py-4">
        <div className="flex items-center gap-3">
          <h2 className="text-2xl font-bold">Benchmark Runs (Tree View)</h2>
          <div className="flex items-center gap-2 rounded-md border border-yellow-200 bg-yellow-50 px-3 py-1.5">
            <span className="text-2xl">🚧</span>
            <span className="text-sm font-medium text-yellow-800">Under Construction</span>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={onSwitchToListView}>
            Switch to List View
          </Button>
          <Button onClick={onNewRun} size="sm" className="flex items-center gap-2">
            <Plus className="h-4 w-4" />
            New Run
          </Button>
        </div>
      </div>
      <div className="flex-1 overflow-hidden">
        <TreeViewLayout apiUrl={apiUrl} />
      </div>
    </div>
  );
};
