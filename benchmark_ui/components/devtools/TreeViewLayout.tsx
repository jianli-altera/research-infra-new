'use client';

/**
 * Tree View Layout Component
 * Split pane layout with tree view on left and detail pane on right
 */

import { Button } from '@/components/ui/button';
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from '@/components/ui/resizable';
import { useBenchmarkAgentServerUrls, useBenchmarkCreators } from '@/hooks/useBenchmarkApi';
import { List, Plus } from 'lucide-react';
import { useRouter, useSearchParams } from 'next/navigation';
import { useEffect, useState } from 'react';
import { BenchmarkDetailPane } from './BenchmarkDetailPane';
import { BenchmarkTree } from './BenchmarkTree';

interface TreeViewLayoutProps {
  apiUrl: string;
  onSwitchToListView?: () => void;
  onNewRun?: () => void;
}

export function TreeViewLayout({ apiUrl, onSwitchToListView, onNewRun }: TreeViewLayoutProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [selectedBenchmarkRunId, setSelectedBenchmarkRunId] = useState<string | null>(null);
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);
  const [selectedExecutionId, setSelectedExecutionId] = useState<string | null>(null);
  const [searchTerm, setSearchTerm] = useState<string>('');
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const [agentServerUrlSearchTerm, setAgentServerUrlSearchTerm] = useState<string>('');
  const [isAgentServerUrlDropdownOpen, setIsAgentServerUrlDropdownOpen] = useState(false);
  const [loadedRunIds, setLoadedRunIds] = useState<string[]>([]);

  // Initialize filters from URL query parameters
  const [selectedCreator, setSelectedCreator] = useState<string>(
    searchParams.get('created_by') || ''
  );
  const [selectedAgentServerUrl, setSelectedAgentServerUrl] = useState<string>(
    searchParams.get('agent_server_url') || ''
  );

  // Sync state with URL changes (e.g., browser back/forward navigation)
  useEffect(() => {
    setSelectedCreator(searchParams.get('created_by') || '');
    setSelectedAgentServerUrl(searchParams.get('agent_server_url') || '');
    setSelectedBenchmarkRunId(searchParams.get('benchmark_run_id'));
    setSelectedTaskId(searchParams.get('task_id'));
    setSelectedExecutionId(searchParams.get('execution_id'));
  }, [searchParams]);

  // SWR hooks for filter options
  const { creators } = useBenchmarkCreators(apiUrl);
  const { agentServerUrls } = useBenchmarkAgentServerUrls(apiUrl);

  // Check if selected benchmark run is in loaded runs from tree
  const isRunInLoadedList =
    !selectedBenchmarkRunId || loadedRunIds.includes(selectedBenchmarkRunId);

  // Helper to update URL with benchmark run ID, task ID, and execution ID
  const updateUrlWithSelection = (
    runId: string | null,
    taskId: string | null = null,
    executionId: string | null = null
  ) => {
    const params = new URLSearchParams(searchParams.toString());

    if (runId) {
      params.set('benchmark_run_id', runId);
    } else {
      params.delete('benchmark_run_id');
    }

    if (taskId) {
      params.set('task_id', taskId);
    } else {
      params.delete('task_id');
    }

    if (executionId) {
      params.set('execution_id', executionId);
    } else {
      params.delete('execution_id');
    }

    router.push(`?${params.toString()}`, { scroll: false });
  };

  // Update URL when selectedCreator changes
  const handleCreatorChange = (creator: string) => {
    setSelectedCreator(creator);
    setSearchTerm('');
    setIsDropdownOpen(false);

    const params = new URLSearchParams(searchParams.toString());
    if (creator) {
      params.set('created_by', creator);
    } else {
      params.delete('created_by');
    }

    router.push(`?${params.toString()}`, { scroll: false });
  };

  // Update URL when selectedAgentServerUrl changes
  const handleAgentServerUrlChange = (url: string) => {
    setSelectedAgentServerUrl(url);
    setAgentServerUrlSearchTerm('');
    setIsAgentServerUrlDropdownOpen(false);

    const params = new URLSearchParams(searchParams.toString());
    if (url) {
      params.set('agent_server_url', url);
    } else {
      params.delete('agent_server_url');
    }

    router.push(`?${params.toString()}`, { scroll: false });
  };

  // Filter creators based on search term
  const filteredCreators = creators.filter((creator: string) =>
    creator.toLowerCase().includes(searchTerm.toLowerCase())
  );

  // Filter agent server URLs based on search term
  const filteredAgentServerUrls = agentServerUrls.filter((url: string) =>
    url.toLowerCase().includes(agentServerUrlSearchTerm.toLowerCase())
  );

  return (
    <div className="h-full w-full">
      <ResizablePanelGroup direction="horizontal">
        {/* Left Panel - Tree View */}
        <ResizablePanel defaultSize={30} minSize={20} maxSize={50}>
          <div className="flex h-full flex-col">
            {/* Filter bar */}
            <div className="flex items-center border-b bg-white px-4 py-2">
              <div className="flex flex-1 items-center gap-2">
                {/* Creator Filter */}
                <div className="flex-1">
                  <div className="relative">
                    <input
                      type="text"
                      value={searchTerm}
                      onChange={(e) => setSearchTerm(e.target.value)}
                      onFocus={() => setIsDropdownOpen(true)}
                      placeholder={selectedCreator || 'Creator: All'}
                      className={`h-8 w-full rounded border border-gray-300 px-2 text-xs focus:border-blue-500 focus:ring-1 focus:ring-blue-500 focus:outline-none ${
                        selectedCreator
                          ? 'text-gray-900 placeholder:text-gray-900'
                          : 'placeholder:text-gray-500'
                      }`}
                    />
                    {isDropdownOpen && (
                      <>
                        {/* Backdrop to close dropdown */}
                        <div
                          className="fixed inset-0 z-10"
                          onClick={() => setIsDropdownOpen(false)}
                        />
                        {/* Dropdown list */}
                        <div className="absolute z-20 mt-1 max-h-60 w-full overflow-auto rounded-md border border-gray-200 bg-white shadow-lg">
                          {/* All Creators option */}
                          <div
                            onClick={() => handleCreatorChange('')}
                            className="cursor-pointer px-3 py-2 text-sm hover:bg-blue-50"
                          >
                            <span className={!selectedCreator ? 'font-semibold' : ''}>
                              All Creators
                            </span>
                          </div>
                          {/* Filtered creator options */}
                          {filteredCreators.length > 0 ? (
                            filteredCreators.map((creator: string) => (
                              <div
                                key={creator}
                                onClick={() => handleCreatorChange(creator)}
                                className="cursor-pointer px-3 py-2 text-sm hover:bg-blue-50"
                              >
                                <span
                                  className={selectedCreator === creator ? 'font-semibold' : ''}
                                >
                                  {creator}
                                </span>
                              </div>
                            ))
                          ) : (
                            <div className="px-3 py-2 text-sm text-gray-500">No creators found</div>
                          )}
                        </div>
                      </>
                    )}
                  </div>
                </div>

                {/* Agent Server URL Filter */}
                <div className="flex-1">
                  <div className="relative">
                    <input
                      type="text"
                      value={agentServerUrlSearchTerm}
                      onChange={(e) => setAgentServerUrlSearchTerm(e.target.value)}
                      onFocus={() => setIsAgentServerUrlDropdownOpen(true)}
                      placeholder={selectedAgentServerUrl || 'Agent Server: All'}
                      className={`h-8 w-full rounded border border-gray-300 px-2 text-xs focus:border-blue-500 focus:ring-1 focus:ring-blue-500 focus:outline-none ${
                        selectedAgentServerUrl
                          ? 'text-gray-900 placeholder:text-gray-900'
                          : 'placeholder:text-gray-500'
                      }`}
                    />
                    {isAgentServerUrlDropdownOpen && (
                      <>
                        {/* Backdrop to close dropdown */}
                        <div
                          className="fixed inset-0 z-10"
                          onClick={() => setIsAgentServerUrlDropdownOpen(false)}
                        />
                        {/* Dropdown list */}
                        <div className="absolute z-20 mt-1 max-h-60 w-full overflow-auto rounded-md border border-gray-200 bg-white shadow-lg">
                          {/* All Agent Server URLs option */}
                          <div
                            onClick={() => handleAgentServerUrlChange('')}
                            className="cursor-pointer px-3 py-2 text-sm hover:bg-blue-50"
                          >
                            <span className={!selectedAgentServerUrl ? 'font-semibold' : ''}>
                              All Agent Server URLs
                            </span>
                          </div>
                          {/* Filtered agent server URL options */}
                          {filteredAgentServerUrls.length > 0 ? (
                            filteredAgentServerUrls.map((url: string) => (
                              <div
                                key={url}
                                onClick={() => handleAgentServerUrlChange(url)}
                                className="cursor-pointer px-3 py-2 text-sm hover:bg-blue-50"
                              >
                                <span
                                  className={selectedAgentServerUrl === url ? 'font-semibold' : ''}
                                >
                                  {url}
                                </span>
                              </div>
                            ))
                          ) : (
                            <div className="px-3 py-2 text-sm text-gray-500">
                              No agent server URLs found
                            </div>
                          )}
                        </div>
                      </>
                    )}
                  </div>
                </div>
              </div>
            </div>

            {/* Tree view */}
            <div className="flex-1 overflow-hidden">
              <BenchmarkTree
                apiUrl={apiUrl}
                selectedBenchmarkRunId={selectedBenchmarkRunId}
                selectedTaskId={selectedTaskId}
                selectedExecutionId={selectedExecutionId}
                createdByFilter={selectedCreator}
                agentServerUrlFilter={selectedAgentServerUrl}
                onRunsLoaded={setLoadedRunIds}
                onSelectBenchmarkRun={(runId) => {
                  setSelectedBenchmarkRunId(runId);
                  setSelectedTaskId(null);
                  setSelectedExecutionId(null);
                  updateUrlWithSelection(runId, null, null);
                }}
                onSelectTask={(runId, taskId) => {
                  setSelectedBenchmarkRunId(runId);
                  setSelectedTaskId(taskId);
                  setSelectedExecutionId(null);
                  updateUrlWithSelection(runId, taskId, null);
                }}
                onSelectExecution={(runId, taskId, executionId) => {
                  setSelectedBenchmarkRunId(runId);
                  setSelectedTaskId(taskId);
                  setSelectedExecutionId(executionId);
                  updateUrlWithSelection(runId, taskId, executionId);
                }}
              />
            </div>
          </div>
        </ResizablePanel>

        <ResizableHandle withHandle />

        {/* Right Panel - Detail Pane */}
        <ResizablePanel defaultSize={70}>
          <div className="flex h-full flex-col bg-gray-50">
            {/* Header with view controls */}
            <div className="flex items-center justify-end gap-2 border-b bg-white px-4 py-2">
              {onSwitchToListView && (
                <Button variant="outline" size="sm" onClick={onSwitchToListView}>
                  <List className="mr-2 h-4 w-4" />
                  List View
                </Button>
              )}
              {onNewRun && (
                <Button onClick={onNewRun} size="sm" className="flex items-center gap-2">
                  <Plus className="h-4 w-4" />
                  New Run
                </Button>
              )}
            </div>
            {/* Detail content */}
            <div className="flex-1 overflow-y-auto">
              <BenchmarkDetailPane
                apiUrl={apiUrl}
                benchmarkRunId={selectedBenchmarkRunId}
                taskId={selectedTaskId}
                executionId={selectedExecutionId}
                isRunInLoadedList={isRunInLoadedList}
              />
            </div>
          </div>
        </ResizablePanel>
      </ResizablePanelGroup>
    </div>
  );
}
