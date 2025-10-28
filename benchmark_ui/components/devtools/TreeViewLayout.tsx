'use client';

/**
 * Tree View Layout Component
 * Split pane layout with tree view on left and detail pane on right
 */

import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from '@/components/ui/resizable';
import { useRouter, useSearchParams } from 'next/navigation';
import { useEffect, useState } from 'react';
import { BenchmarkDetailPane } from './BenchmarkDetailPane';
import { BenchmarkTree } from './BenchmarkTree';
import type { AgentServerUrlsResponse, CreatorsResponse } from './benchmark-types';

interface TreeViewLayoutProps {
  apiUrl: string;
}

export function TreeViewLayout({ apiUrl }: TreeViewLayoutProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [selectedBenchmarkRunId, setSelectedBenchmarkRunId] = useState<string | null>(null);
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);
  const [selectedExecutionId, setSelectedExecutionId] = useState<string | null>(null);
  const [refreshTrigger, setRefreshTrigger] = useState(0);
  const [loadingRunId, setLoadingRunId] = useState<string | null>(null);
  const [creators, setCreators] = useState<string[]>([]);
  const [searchTerm, setSearchTerm] = useState<string>('');
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const [agentServerUrls, setAgentServerUrls] = useState<string[]>([]);
  const [agentServerUrlSearchTerm, setAgentServerUrlSearchTerm] = useState<string>('');
  const [isAgentServerUrlDropdownOpen, setIsAgentServerUrlDropdownOpen] = useState(false);

  // Initialize selectedCreator from URL query parameter
  const [selectedCreator, setSelectedCreator] = useState<string>(
    searchParams.get('created_by') || ''
  );

  // Initialize selectedAgentServerUrl from URL query parameter
  const [selectedAgentServerUrl, setSelectedAgentServerUrl] = useState<string>(
    searchParams.get('agent_server_url') || ''
  );

  // Sync selectedCreator with URL changes
  useEffect(() => {
    const createdByParam = searchParams.get('created_by') || '';
    setSelectedCreator(createdByParam);
  }, [searchParams]);

  // Sync selectedAgentServerUrl with URL changes
  useEffect(() => {
    const agentServerUrlParam = searchParams.get('agent_server_url') || '';
    setSelectedAgentServerUrl(agentServerUrlParam);
  }, [searchParams]);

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
  const filteredCreators = creators.filter((creator) =>
    creator.toLowerCase().includes(searchTerm.toLowerCase())
  );

  // Filter agent server URLs based on search term
  const filteredAgentServerUrls = agentServerUrls.filter((url) =>
    url.toLowerCase().includes(agentServerUrlSearchTerm.toLowerCase())
  );

  // Fetch creators list
  useEffect(() => {
    const fetchCreators = async () => {
      try {
        const response = await fetch(`${apiUrl}/v1/benchmark-runs/creators`);
        const data: CreatorsResponse = await response.json();
        setCreators(data.creators);
      } catch (error) {
        console.error('Failed to fetch creators:', error);
      }
    };

    fetchCreators();
  }, [apiUrl]);

  // Fetch agent server URLs list
  useEffect(() => {
    const fetchAgentServerUrls = async () => {
      try {
        const response = await fetch(`${apiUrl}/v1/benchmark-runs/agent-server-urls`);
        const data: AgentServerUrlsResponse = await response.json();
        setAgentServerUrls(data.agent_server_urls);
      } catch (error) {
        console.error('Failed to fetch agent server URLs:', error);
      }
    };

    fetchAgentServerUrls();
  }, [apiUrl]);

  return (
    <div className="h-full w-full">
      <ResizablePanelGroup direction="horizontal">
        {/* Left Panel - Tree View */}
        <ResizablePanel defaultSize={30} minSize={20} maxSize={50}>
          <div className="flex h-full flex-col">
            {/* Filter bar */}
            <div className="border-b bg-white p-2">
              <div className="flex gap-2">
                {/* Creator Filter */}
                <div className="flex-1">
                  <div className="relative">
                    <input
                      type="text"
                      value={searchTerm}
                      onChange={(e) => setSearchTerm(e.target.value)}
                      onFocus={() => setIsDropdownOpen(true)}
                      placeholder={selectedCreator || 'Creator: All'}
                      className="w-full rounded border border-gray-300 px-2 py-1 text-xs focus:border-blue-500 focus:ring-1 focus:ring-blue-500 focus:outline-none"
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
                            filteredCreators.map((creator) => (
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
                      className="w-full rounded border border-gray-300 px-2 py-1 text-xs focus:border-blue-500 focus:ring-1 focus:ring-blue-500 focus:outline-none"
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
                            filteredAgentServerUrls.map((url) => (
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
                refreshTrigger={refreshTrigger}
                loadingRunId={loadingRunId}
                createdByFilter={selectedCreator}
                agentServerUrlFilter={selectedAgentServerUrl}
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
