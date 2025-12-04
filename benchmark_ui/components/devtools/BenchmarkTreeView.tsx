/**
 * BenchmarkTreeView Component
 * Wrapper for the tree view layout
 */

import { TreeViewLayout } from './TreeViewLayout';

interface BenchmarkTreeViewProps {
  apiUrl: string;
  onNewRun: () => void;
}

export const BenchmarkTreeView = ({ apiUrl, onNewRun }: BenchmarkTreeViewProps) => {
  return (
    <div className="absolute inset-0 flex flex-col bg-white">
      <div className="flex-1 overflow-hidden">
        <TreeViewLayout apiUrl={apiUrl} onNewRun={onNewRun} />
      </div>
    </div>
  );
};
