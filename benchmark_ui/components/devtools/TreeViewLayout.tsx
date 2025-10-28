'use client';

/**
 * Tree View Layout Component
 * Split pane layout with tree view on left and detail pane on right
 */

import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from '@/components/ui/resizable';
import { useState } from 'react';
import { BenchmarkDetailPane } from './BenchmarkDetailPane';
import { BenchmarkTree } from './BenchmarkTree';

interface TreeViewLayoutProps {
  apiUrl: string;
}

export function TreeViewLayout({ apiUrl }: TreeViewLayoutProps) {
  const [selectedBenchmarkRunId, setSelectedBenchmarkRunId] = useState<string | null>(null);
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);
  const [selectedExecutionId, setSelectedExecutionId] = useState<string | null>(null);
  const [refreshTrigger, setRefreshTrigger] = useState(0);
  const [loadingRunId, setLoadingRunId] = useState<string | null>(null);

  return (
    <div className="h-full w-full">
      <ResizablePanelGroup direction="horizontal">
        {/* Left Panel - Tree View */}
        <ResizablePanel defaultSize={30} minSize={20} maxSize={50}>
          <div className="h-full overflow-y-auto border-r bg-white">
            <BenchmarkTree
              apiUrl={apiUrl}
              selectedBenchmarkRunId={selectedBenchmarkRunId}
              selectedTaskId={selectedTaskId}
              selectedExecutionId={selectedExecutionId}
              refreshTrigger={refreshTrigger}
              loadingRunId={loadingRunId}
              onSelectBenchmarkRun={(runId) => {
                setSelectedBenchmarkRunId(runId);
                setSelectedTaskId(null);
                setSelectedExecutionId(null);
              }}
              onSelectTask={(runId, taskId) => {
                setSelectedBenchmarkRunId(runId);
                setSelectedTaskId(taskId);
                setSelectedExecutionId(null);
              }}
              onSelectExecution={(runId, taskId, executionId) => {
                setSelectedBenchmarkRunId(runId);
                setSelectedTaskId(taskId);
                setSelectedExecutionId(executionId);
              }}
            />
          </div>
        </ResizablePanel>

        <ResizableHandle withHandle />

        {/* Right Panel - Detail Pane */}
        <ResizablePanel defaultSize={70}>
          <div className="h-full overflow-y-auto bg-gray-50">
            <BenchmarkDetailPane
              apiUrl={apiUrl}
              benchmarkRunId={selectedBenchmarkRunId}
              taskId={selectedTaskId}
              executionId={selectedExecutionId}
              onDataFetched={() => setRefreshTrigger((prev) => prev + 1)}
              onLoadingChange={(loading) => {
                setLoadingRunId(loading ? selectedBenchmarkRunId : null);
              }}
            />
          </div>
        </ResizablePanel>
      </ResizablePanelGroup>
    </div>
  );
}
