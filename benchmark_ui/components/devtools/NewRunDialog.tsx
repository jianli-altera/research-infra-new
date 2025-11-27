'use client';

import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { useRepositoryBranches } from '@/hooks/useRepositoryBranches';
import { AGENT_NAMES } from '@/lib/constants/agent-names';
import { MODEL_NAMES } from '@/lib/constants/models';
import { ChevronLeft, ChevronRight, Play, RefreshCw, Search, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import type { TestCase } from './benchmark-types';
import { MODAL_API_BASE_URL } from './benchmark-types';

interface NewRunDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  availableTests: TestCase[];
  testsLoading: boolean;
  onLongcutTest: (
    tasks: Record<string, number>,
    taskType: 'name' | 'tag',
    agentUrl: string,
    triggerAnalysis?: boolean
  ) => Promise<void>;
  onStartRun: (
    tests: Record<string, number>,
    targetUrl: string,
    prLink: string,
    model: string,
    agentMode?: string,
    triggerAnalysis?: boolean,
    runMode?: 'shortcut' | 'v1-sdk',
    customAgentUrl?: string,
    maxConcurrentSessions?: number
  ) => Promise<void>;
  loading?: boolean;
  // Pagination props
  currentPage?: number;
  hasNext?: boolean;
  hasPrev?: boolean;
  onPageChange?: (page: number, tags?: string[], search?: string) => void;
  // Tags props
  allTags?: string[];
}

interface NewRunForm {
  targetUrl: string;
  agentUrl: string;
  selectedBranch: string; // Selected branch from lyfegame/longcut for v1-sdk mode
  selectedTests: Set<string>;
  selectedModel: string;
  selectedAgentMode: string;
  trialsPerTest: number;
  runMode: 'shortcut' | 'longcut' | 'v1-sdk'; // Which mode to use
  runsPerTask?: { [key: string]: number };
  triggerAnalysis: boolean;
  maxConcurrentSessions?: number; // Max concurrent sessions for v1-sdk mode
}

// Helper function to validate URL
const isValidUrl = (urlString: string): boolean => {
  const trimmed = urlString.trim();
  if (!trimmed) return false;

  if (!trimmed.startsWith('http://') && !trimmed.startsWith('https://')) {
    return false;
  }

  try {
    new URL(trimmed);
    return true;
  } catch {
    return false;
  }
};

export function NewRunDialog({
  open,
  onOpenChange,
  availableTests,
  testsLoading,
  onStartRun,
  onLongcutTest,
  loading = false,
  currentPage = 1,
  hasNext = false,
  hasPrev = false,
  onPageChange,
  allTags = []
}: NewRunDialogProps) {
  const [newRun, setNewRun] = useState<NewRunForm>({
    targetUrl: 'https://staging.tryshortcut.ai/?useInterrupt=false',
    agentUrl: 'https://automation.shortcut.ai',
    selectedBranch: '', // Will be set to first PR when loaded
    selectedTests: new Set<string>(),
    selectedModel: MODEL_NAMES.SONNET45,
    selectedAgentMode: AGENT_NAMES.MEDIUM_ACTION,
    trialsPerTest: 1,
    runMode: 'shortcut',
    runsPerTask: {},
    triggerAnalysis: false,
    maxConcurrentSessions: undefined
  });

  // Fetch PRs when in v1-sdk mode
  const {
    pullRequests,
    loading: prsLoading,
    error: prsError
  } = useRepositoryBranches(MODAL_API_BASE_URL, newRun.runMode === 'v1-sdk');

  // Auto-select first PR when PRs are loaded
  useEffect(() => {
    if (pullRequests.length > 0 && !newRun.selectedBranch && newRun.runMode === 'v1-sdk') {
      setNewRun((prev) => ({ ...prev, selectedBranch: pullRequests[0].branch }));
    }
  }, [pullRequests, newRun.selectedBranch, newRun.runMode]);

  // Backend health check state
  const [backendStatus, setBackendStatus] = useState<'checking' | 'active' | 'inactive' | null>(
    null
  );
  const [agentServerUrl, setAgentServerUrl] = useState<string>('');

  // Function to construct agent URL from PR/branch selection
  const constructAgentUrl = (branch: string): string => {
    const selectedPr = pullRequests.find((pr) => pr.branch === branch);

    if (!selectedPr) return '';

    // If it's the default branch, use staging-agent
    if (selectedPr.is_default_branch) {
      return 'https://staging-agent.fundamentalresearch.ai';
    }

    // For PRs, use preview URL pattern: https://{pr_number}.preview.fundamentalresearch.ai
    if (selectedPr.number) {
      return `https://${selectedPr.number}.preview.fundamentalresearch.ai`;
    }

    return '';
  };

  // Check backend health when branch selection changes
  useEffect(() => {
    if (!newRun.selectedBranch || newRun.runMode !== 'v1-sdk') {
      setBackendStatus(null);
      setAgentServerUrl('');
      return;
    }

    const url = constructAgentUrl(newRun.selectedBranch);
    setAgentServerUrl(url);

    if (!url) {
      setBackendStatus(null);
      return;
    }

    // Check if backend is active
    const checkBackendHealth = async () => {
      setBackendStatus('checking');
      try {
        const response = await fetch(url, {
          method: 'GET',
          signal: AbortSignal.timeout(5000) // 5 second timeout
        });
        setBackendStatus(response.ok ? 'active' : 'inactive');
      } catch (error) {
        setBackendStatus('inactive');
      }
    };

    checkBackendHealth();
  }, [newRun.selectedBranch, newRun.runMode, pullRequests]);

  const [urlError, setUrlError] = useState('');
  const [selectedTagFilters, setSelectedTagFilters] = useState<Set<string>>(new Set());
  const [tagSearchText, setTagSearchText] = useState('');
  const [searchText, setSearchText] = useState('');
  const searchDebounceTimer = useRef<NodeJS.Timeout | null>(null);

  // Store full test details for selected tests (persists across pages)
  const [selectedTestDetails, setSelectedTestDetails] = useState<Map<string, TestCase>>(new Map());

  // Filter tags based on search text - ensure allTags is always an array
  const safeAllTags = Array.isArray(allTags) ? allTags : [];
  const filteredTags = tagSearchText
    ? safeAllTags.filter((tag) => tag.toLowerCase().includes(tagSearchText.toLowerCase()))
    : safeAllTags;

  // Apply tag filters by refetching from server
  const applyTagFilters = (tagsToUse?: Set<string>) => {
    if (onPageChange) {
      const selectedTags = Array.from(tagsToUse || selectedTagFilters);
      onPageChange(1, selectedTags.length > 0 ? selectedTags : undefined, searchText || undefined);
    }
  };

  // Debounced search handler
  const handleSearchChange = (value: string) => {
    setSearchText(value);

    // Clear existing timer
    if (searchDebounceTimer.current) {
      clearTimeout(searchDebounceTimer.current);
    }

    // Set new timer to trigger search after 500ms
    searchDebounceTimer.current = setTimeout(() => {
      if (onPageChange) {
        const selectedTags = Array.from(selectedTagFilters);
        onPageChange(1, selectedTags.length > 0 ? selectedTags : undefined, value || undefined);
      }
    }, 500);
  };

  // Cleanup debounce timer on unmount
  useEffect(() => {
    return () => {
      if (searchDebounceTimer.current) {
        clearTimeout(searchDebounceTimer.current);
      }
    };
  }, []);

  // Tag filtering and search are done server-side
  const filteredTests = availableTests;

  const handleStartRun = async () => {
    if (newRun.selectedTests.size === 0) {
      alert('Please select at least one test case');
      return;
    }

    if (newRun.runMode === 'shortcut' || newRun.runMode === 'v1-sdk') {
      if (!isValidUrl(newRun.targetUrl)) {
        alert('Please enter a valid URL starting with http:// or https://');
        return;
      }

      const tests: Record<string, number> = {};
      newRun.selectedTests.forEach((testId) => {
        tests[testId] = newRun.trialsPerTest;
      });

      await onStartRun(
        tests,
        newRun.targetUrl,
        '',
        newRun.selectedModel,
        newRun.selectedAgentMode,
        newRun.triggerAnalysis,
        newRun.runMode === 'v1-sdk' ? 'v1-sdk' : 'shortcut',
        agentServerUrl || undefined, // Pass the resolved URL instead of branch name
        newRun.maxConcurrentSessions
      );
    } else {
      // Longcut mode
      const tasks = Array.from(newRun.selectedTests.values()).reduce(
        (acc, testId) => {
          acc[testId] = newRun.runsPerTask?.[testId] ?? newRun.trialsPerTest;
          return acc;
        },
        {} as Record<string, number>
      );

      await onLongcutTest(tasks, 'name', newRun.agentUrl, newRun.triggerAnalysis);
    }

    resetForm();
  };

  const resetForm = () => {
    setNewRun({
      targetUrl: 'https://staging.tryshortcut.ai/?useInterrupt=false',
      agentUrl: 'https://automation.shortcut.ai',
      selectedBranch: '',
      selectedTests: new Set<string>(),
      selectedModel: MODEL_NAMES.SONNET45,
      selectedAgentMode: AGENT_NAMES.MEDIUM_ACTION,
      trialsPerTest: 1,
      runMode: 'shortcut',
      runsPerTask: {},
      triggerAnalysis: false,
      maxConcurrentSessions: undefined
    });
    setSelectedTagFilters(new Set());
    setTagSearchText('');
    setSearchText('');
    setSelectedTestDetails(new Map());
    onOpenChange(false);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[95vh]" style={{ maxWidth: '1800px', width: '95%' }}>
        <DialogHeader>
          <DialogTitle>Start New Benchmark Run</DialogTitle>
        </DialogHeader>

        <div className="flex flex-col space-y-3" style={{ height: 'calc(95vh - 150px)' }}>
          {/* Run Configuration - Compact */}
          <div className="flex-shrink-0 rounded-lg border bg-gray-50 p-3">
            <div className="mb-2 flex items-center justify-between">
              <h3 className="text-sm font-semibold">Run Configuration</h3>
              {/* Mode Selection */}
              <div className="flex items-center gap-2">
                <button
                  onClick={() => setNewRun({ ...newRun, runMode: 'shortcut' })}
                  className={`rounded px-3 py-1 text-xs ${
                    newRun.runMode === 'shortcut'
                      ? 'bg-blue-500 text-white'
                      : 'border bg-white hover:bg-gray-50'
                  }`}
                >
                  Shortcut (Playwright)
                </button>
                <button
                  onClick={() => setNewRun({ ...newRun, runMode: 'v1-sdk' })}
                  className={`flex items-center gap-1 rounded px-3 py-1 text-xs ${
                    newRun.runMode === 'v1-sdk'
                      ? 'bg-yellow-500 text-white'
                      : 'border bg-white hover:bg-gray-50'
                  }`}
                >
                  V1 SDK
                  <span className="rounded bg-white/20 px-1 text-xs">EXP</span>
                </button>
                <button
                  onClick={() => setNewRun({ ...newRun, runMode: 'longcut' })}
                  className={`rounded px-3 py-1 text-xs ${
                    newRun.runMode === 'longcut'
                      ? 'bg-blue-500 text-white'
                      : 'border bg-white hover:bg-gray-50'
                  }`}
                >
                  Longcut
                </button>
              </div>
            </div>

            <div className="grid grid-cols-4 gap-2">
              {/* Environment URL - visible for shortcut and v1-sdk */}
              <div
                style={{
                  visibility: newRun.runMode !== 'longcut' ? 'visible' : 'hidden'
                }}
              >
                <Label htmlFor="targetUrl" className="text-xs">
                  Environment URL
                </Label>
                <Input
                  id="targetUrl"
                  value={newRun.targetUrl}
                  onChange={(e) => {
                    const value = e.target.value;
                    setNewRun({ ...newRun, targetUrl: value });
                    if (value && !isValidUrl(value)) {
                      setUrlError('Please enter a valid URL');
                    } else {
                      setUrlError('');
                    }
                  }}
                  placeholder="https://staging.tryshortcut.ai"
                  className={`h-8 text-xs ${urlError ? 'border-red-500' : ''}`}
                  disabled={newRun.runMode === 'longcut'}
                />
                {urlError && <p className="mt-0.5 text-xs text-red-500">{urlError}</p>}
              </div>

              {/* PR Selector - visible only for v1-sdk mode */}
              {newRun.runMode === 'v1-sdk' && (
                <div>
                  <Label htmlFor="selectedBranch" className="text-xs">
                    Branch / Pull Request
                  </Label>
                  {prsLoading ? (
                    <div className="flex h-8 items-center gap-2 rounded border px-2 text-xs text-gray-500">
                      <RefreshCw className="h-3 w-3 animate-spin" />
                      Loading PRs...
                    </div>
                  ) : prsError ? (
                    <div className="text-xs text-red-500">Error loading PRs: {prsError}</div>
                  ) : pullRequests.length === 0 ? (
                    <div className="text-xs text-gray-500">No open pull requests found</div>
                  ) : (
                    <>
                      <select
                        id="selectedBranch"
                        value={newRun.selectedBranch}
                        onChange={(e) => setNewRun({ ...newRun, selectedBranch: e.target.value })}
                        className="h-8 w-full rounded-md border border-gray-300 px-2 text-xs"
                      >
                        {pullRequests.map((pr, index) => (
                          <option key={pr.number || `default-${index}`} value={pr.branch}>
                            {pr.is_default_branch
                              ? pr.title
                              : `PR #${pr.number}: ${pr.title}${pr.draft ? ' (draft)' : ''}`}
                          </option>
                        ))}
                      </select>
                      {/* Backend status indicator */}
                      {agentServerUrl && (
                        <div className="mt-1 flex items-center gap-2 text-xs">
                          <div className="flex items-center gap-1">
                            {backendStatus === 'checking' ? (
                              <RefreshCw className="h-3 w-3 animate-spin text-gray-400" />
                            ) : backendStatus === 'active' ? (
                              <span
                                className="h-2 w-2 rounded-full bg-green-500"
                                title="Backend is active"
                              ></span>
                            ) : backendStatus === 'inactive' ? (
                              <span
                                className="h-2 w-2 rounded-full bg-red-500"
                                title="Backend is not responding"
                              ></span>
                            ) : null}
                            <span
                              className={
                                backendStatus === 'active'
                                  ? 'text-green-600'
                                  : backendStatus === 'inactive'
                                    ? 'text-red-600'
                                    : 'text-gray-500'
                              }
                            >
                              {backendStatus === 'checking'
                                ? 'Checking...'
                                : backendStatus === 'active'
                                  ? 'Active'
                                  : backendStatus === 'inactive'
                                    ? 'Inactive'
                                    : ''}
                            </span>
                          </div>
                          <span className="text-gray-400">•</span>
                          <a
                            href={agentServerUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="truncate text-blue-600 hover:underline"
                          >
                            {agentServerUrl}
                          </a>
                        </div>
                      )}
                    </>
                  )}
                </div>
              )}

              {/* AI Model (shortcut/v1-sdk) / Agent URL (longcut) - same position, different controls */}
              <div>
                <Label
                  htmlFor={newRun.runMode === 'longcut' ? 'agentUrl' : 'model'}
                  className="text-xs"
                >
                  {newRun.runMode === 'longcut' ? 'Agent URL' : 'AI Model'}
                </Label>
                {newRun.runMode !== 'longcut' ? (
                  <div className="space-y-1">
                    <select
                      id="model"
                      value={newRun.selectedModel}
                      disabled
                      className="h-8 w-full cursor-not-allowed rounded-md border border-gray-300 bg-gray-50 px-2 text-xs"
                    >
                      {Object.entries(MODEL_NAMES).map(([_key, value]) => (
                        <option key={value} value={value}>
                          {value}
                        </option>
                      ))}
                    </select>
                    <p className="text-xs text-gray-500 italic">
                      Only Claude Sonnet 4.5 is currently supported
                    </p>
                  </div>
                ) : (
                  <Input
                    id="agentUrl"
                    value={newRun.agentUrl}
                    onChange={(e) => setNewRun({ ...newRun, agentUrl: e.target.value })}
                    placeholder="https://automation.shortcut.ai"
                    className="h-8 text-xs"
                  />
                )}
              </div>

              {/* Agent Mode - only visible for shortcut (not v1-sdk or longcut) */}
              <div
                style={{
                  visibility: newRun.runMode === 'shortcut' ? 'visible' : 'hidden'
                }}
              >
                <Label htmlFor="agentMode" className="text-xs">
                  Agent Mode
                </Label>
                <div className="space-y-1">
                  <select
                    id="agentMode"
                    value={newRun.selectedAgentMode}
                    disabled
                    className="h-8 w-full cursor-not-allowed rounded-md border border-gray-300 bg-gray-50 px-2 text-xs"
                  >
                    <option value={AGENT_NAMES.MEDIUM_ACTION}>action</option>
                    <option value={AGENT_NAMES.ASK}>ask</option>
                  </select>
                  <p className="text-xs text-gray-500 italic">Agent mode is locked to action</p>
                </div>
              </div>

              {/* Trials per Test */}
              <div>
                <Label htmlFor="trialsPerTest" className="text-xs">
                  Trials per Test
                </Label>
                <Input
                  id="trialsPerTest"
                  type="number"
                  min="1"
                  max="10"
                  value={newRun.trialsPerTest}
                  onChange={(e) => {
                    const value = parseInt(e.target.value) || 1;
                    const clampedValue = Math.min(10, Math.max(1, value));
                    setNewRun({ ...newRun, trialsPerTest: clampedValue });
                  }}
                  className="h-8 text-xs"
                />
              </div>

              {/* Max Concurrent Sessions - visible for both shortcut and v1-sdk mode, next to Trials per Test */}
              <div>
                <Label htmlFor="maxConcurrentSessions" className="text-xs">
                  Max Concurrent Sessions (optional)
                </Label>
                <Input
                  id="maxConcurrentSessions"
                  type="number"
                  min="1"
                  placeholder="Use internal batching (~300)"
                  value={newRun.maxConcurrentSessions ?? ''}
                  onChange={(e) => {
                    const value = e.target.value ? parseInt(e.target.value) : undefined;
                    setNewRun({ ...newRun, maxConcurrentSessions: value });
                  }}
                  className="h-8 text-xs"
                />
                <p className="mt-0.5 text-xs text-gray-500">
                  Limit parallel task execution (e.g., 10)
                </p>
              </div>
            </div>
          </div>

          {/* Filters Section - Horizontal Below Run Config */}
          <div className="flex-shrink-0 rounded-lg border bg-gray-50 p-3">
            <div className="grid grid-cols-2 gap-4">
              {/* Search by Test Name */}
              <div>
                <Label className="text-xs">Search by Test Name</Label>
                <div className="relative">
                  <Search className="absolute top-1/2 left-2 h-3 w-3 -translate-y-1/2 transform text-gray-400" />
                  <Input
                    type="text"
                    value={searchText}
                    onChange={(e) => handleSearchChange(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Escape') {
                        handleSearchChange('');
                      }
                    }}
                    placeholder="Search tests..."
                    className="h-7 pr-7 pl-7 text-xs"
                  />
                  {searchText && (
                    <button
                      onClick={() => handleSearchChange('')}
                      className="absolute top-1/2 right-2 -translate-y-1/2 transform text-gray-400 hover:text-gray-600"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  )}
                </div>
              </div>

              {/* Search by Tags */}
              <div>
                <div className="mb-1 flex items-center justify-between">
                  <Label className="text-xs">Search by Tags</Label>
                  {selectedTagFilters.size > 0 && (
                    <button
                      onClick={() => {
                        setSelectedTagFilters(new Set());
                        applyTagFilters(new Set());
                      }}
                      className="text-xs text-red-600 hover:text-red-700"
                    >
                      Clear ({selectedTagFilters.size})
                    </button>
                  )}
                </div>
                <div className="relative">
                  <Input
                    type="text"
                    value={tagSearchText}
                    onChange={(e) => setTagSearchText(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Escape') {
                        setTagSearchText('');
                      }
                    }}
                    placeholder="Search tags..."
                    className="h-7 w-full pr-6 text-xs"
                  />
                  {tagSearchText && (
                    <button
                      onClick={() => setTagSearchText('')}
                      className="absolute top-1/2 right-1.5 -translate-y-1/2 transform text-gray-400 hover:text-gray-600"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  )}
                </div>
                <div className="mt-1 max-h-20 overflow-y-auto rounded-md border bg-white p-1.5">
                  <div className="flex flex-wrap gap-1">
                    {filteredTags.length === 0 ? (
                      <div className="py-1 text-xs text-gray-500">No tags found</div>
                    ) : (
                      filteredTags.map((tag) => {
                        const isSelected = selectedTagFilters.has(tag);
                        return (
                          <button
                            key={tag}
                            onClick={() => {
                              const newFilters = new Set(selectedTagFilters);
                              if (isSelected) {
                                newFilters.delete(tag);
                              } else {
                                newFilters.add(tag);
                              }
                              setSelectedTagFilters(newFilters);
                              applyTagFilters(newFilters);
                            }}
                            className={`rounded px-1.5 py-0.5 text-xs ${
                              isSelected
                                ? 'bg-blue-500 text-white'
                                : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
                            }`}
                          >
                            {tag}
                          </button>
                        );
                      })
                    )}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Two-Panel Layout: Available Tests (Left) | Selected Tests (Right) */}
          <div className="grid min-h-0 flex-1 grid-cols-2 gap-4">
            {/* Left Panel - Available Tests */}
            <div className="flex flex-col overflow-hidden rounded-lg border bg-white">
              <div className="flex flex-shrink-0 items-center justify-between border-b bg-gray-50 p-3">
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-semibold">Available Tests</h3>
                  <span className="text-xs text-gray-500">
                    ({filteredTests.filter((t) => !newRun.selectedTests.has(t.task_id)).length})
                  </span>
                </div>
                {/* Pagination Controls */}
                {(hasNext || hasPrev) && (
                  <div className="flex items-center gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        if (onPageChange) {
                          const selectedTags = Array.from(selectedTagFilters);
                          onPageChange(
                            currentPage - 1,
                            selectedTags.length > 0 ? selectedTags : undefined,
                            searchText || undefined
                          );
                        }
                      }}
                      disabled={!hasPrev || testsLoading}
                      className="h-6 w-6 p-0"
                    >
                      <ChevronLeft className="h-3 w-3" />
                    </Button>
                    <span className="text-xs text-gray-600">Page {currentPage}</span>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        if (onPageChange) {
                          const selectedTags = Array.from(selectedTagFilters);
                          onPageChange(
                            currentPage + 1,
                            selectedTags.length > 0 ? selectedTags : undefined,
                            searchText || undefined
                          );
                        }
                      }}
                      disabled={!hasNext || testsLoading}
                      className="h-6 w-6 p-0"
                    >
                      <ChevronRight className="h-3 w-3" />
                    </Button>
                  </div>
                )}
              </div>

              {/* Available Test Grid - Scrollable - Exclude Selected Tests */}
              <div className="flex-1 overflow-y-auto p-2">
                {testsLoading ? (
                  <div className="p-4 text-center text-sm text-gray-500">Loading tests...</div>
                ) : filteredTests.filter((t) => !newRun.selectedTests.has(t.task_id)).length ===
                  0 ? (
                  <div className="p-4 text-center text-sm text-gray-500">
                    {selectedTagFilters.size > 0 || searchText
                      ? filteredTests.length > 0 &&
                        filteredTests.every((t) => newRun.selectedTests.has(t.task_id))
                        ? 'All tests with this tag(s) are already selected'
                        : 'No available tests matching filters'
                      : newRun.selectedTests.size > 0
                        ? 'All tests on this page are selected'
                        : 'No tests available'}
                  </div>
                ) : (
                  <div className="space-y-2">
                    {filteredTests
                      .filter((test) => !newRun.selectedTests.has(test.task_id))
                      .map((test) => (
                        <div
                          key={test.task_id}
                          onClick={() => {
                            const newSelected = new Set(newRun.selectedTests);
                            const newRunsPerTask = { ...newRun.runsPerTask };
                            newSelected.add(test.task_id);
                            if (newRun.runMode === 'longcut') {
                              if (!(test.task_id in newRunsPerTask)) {
                                newRunsPerTask[test.task_id] = newRun.trialsPerTest;
                              }
                            }
                            // Store test details
                            const newTestDetails = new Map(selectedTestDetails);
                            newTestDetails.set(test.task_id, test);
                            setSelectedTestDetails(newTestDetails);

                            setNewRun({
                              ...newRun,
                              selectedTests: newSelected,
                              runsPerTask: newRunsPerTask
                            });
                          }}
                          className="flex h-[100px] cursor-pointer flex-col rounded border p-2 transition-colors hover:border-blue-300 hover:bg-blue-50"
                        >
                          <div
                            className="flex-shrink-0 truncate text-xs font-medium"
                            title={test.task_id}
                          >
                            {test.task_id}
                          </div>
                          <div
                            className="mt-1 line-clamp-2 flex-shrink-0 text-xs text-gray-600"
                            title={test.user_query}
                          >
                            {test.user_query}
                          </div>
                          {test.tags && test.tags.length > 0 && (
                            <div className="mt-1 flex flex-wrap gap-1 overflow-hidden">
                              {test.tags.slice(0, 3).map((tag, idx) => (
                                <span
                                  key={idx}
                                  className="inline-flex flex-shrink-0 items-center rounded bg-gray-100 px-1.5 py-0.5 text-xs"
                                >
                                  {tag}
                                </span>
                              ))}
                              {test.tags.length > 3 && (
                                <span className="flex-shrink-0 text-xs text-gray-500">
                                  +{test.tags.length - 3}
                                </span>
                              )}
                            </div>
                          )}
                        </div>
                      ))}
                  </div>
                )}
              </div>
            </div>

            {/* Right Panel - Selected Tests */}
            <div className="flex flex-col overflow-hidden rounded-lg border bg-white">
              <div className="flex flex-shrink-0 items-center justify-between border-b bg-gray-50 p-3">
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-semibold">Selected Tests</h3>
                  <span className="text-xs text-gray-500">({newRun.selectedTests.size})</span>
                </div>
                {newRun.selectedTests.size > 0 && (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      setNewRun({ ...newRun, selectedTests: new Set(), runsPerTask: {} });
                      setSelectedTestDetails(new Map());
                    }}
                    className="h-6 text-xs text-red-600 hover:bg-red-100 hover:text-red-700"
                  >
                    Clear All
                  </Button>
                )}
              </div>

              {/* Selected Tests List with Details - Scrollable */}
              <div className="flex-1 overflow-y-auto p-2">
                {newRun.selectedTests.size === 0 ? (
                  <div className="p-4 text-center text-sm text-gray-500">
                    No tests selected. Click on tests from the left panel to add them.
                  </div>
                ) : (
                  <div className="space-y-2">
                    {Array.from(newRun.selectedTests).map((testId) => {
                      const test = selectedTestDetails.get(testId);
                      return (
                        <div
                          key={testId}
                          className="flex h-[120px] flex-col rounded border border-blue-200 bg-blue-50 p-3"
                        >
                          <div className="flex flex-shrink-0 items-start justify-between gap-2">
                            <div className="min-w-0 flex-1">
                              <div
                                className="truncate text-xs font-semibold text-blue-900"
                                title={testId}
                              >
                                {testId}
                              </div>
                              {test && (
                                <div className="mt-1 line-clamp-3 text-xs text-gray-700">
                                  {test.user_query}
                                </div>
                              )}
                            </div>
                            <button
                              onClick={() => {
                                const newSelected = new Set(newRun.selectedTests);
                                newSelected.delete(testId);
                                const newRunsPerTask = { ...newRun.runsPerTask };
                                delete newRunsPerTask[testId];
                                // Remove test details
                                const newTestDetails = new Map(selectedTestDetails);
                                newTestDetails.delete(testId);
                                setSelectedTestDetails(newTestDetails);

                                setNewRun({
                                  ...newRun,
                                  selectedTests: newSelected,
                                  runsPerTask: newRunsPerTask
                                });
                              }}
                              className="flex-shrink-0 text-red-600 hover:text-red-800"
                            >
                              <X className="h-4 w-4" />
                            </button>
                          </div>
                          {test && test.tags && test.tags.length > 0 && (
                            <div className="mt-2 flex flex-wrap gap-1 overflow-hidden">
                              {test.tags.slice(0, 5).map((tag, idx) => (
                                <span
                                  key={idx}
                                  className="inline-flex flex-shrink-0 items-center rounded bg-blue-100 px-2 py-0.5 text-xs"
                                >
                                  {tag}
                                </span>
                              ))}
                              {test.tags.length > 5 && (
                                <span className="text-xs text-gray-600">
                                  +{test.tags.length - 5}
                                </span>
                              )}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* Footer Actions */}
        <div className="flex items-center justify-between border-t pt-3">
          <div className="flex flex-wrap gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                const newSelected = new Set(newRun.selectedTests);
                const newRunsPerTask = { ...newRun.runsPerTask };
                const newTestDetails = new Map(selectedTestDetails);

                filteredTests
                  .filter((t) => !newRun.selectedTests.has(t.task_id))
                  .forEach((t) => {
                    newSelected.add(t.task_id);
                    newTestDetails.set(t.task_id, t);
                    if (newRun.runMode === 'longcut' && !(t.task_id in newRunsPerTask)) {
                      newRunsPerTask[t.task_id] = newRun.trialsPerTest;
                    }
                  });

                setSelectedTestDetails(newTestDetails);
                setNewRun({ ...newRun, selectedTests: newSelected, runsPerTask: newRunsPerTask });
              }}
            >
              Add All on Page
            </Button>
          </div>

          <div className="flex items-center gap-2">
            {newRun.selectedTests.size > 0 && (
              <div className="text-xs whitespace-nowrap text-gray-500">
                {(() => {
                  let totalRuns = 0;

                  if (newRun.runMode === 'shortcut') {
                    const numTests = newRun.selectedTests.size;
                    totalRuns = numTests * newRun.trialsPerTest;
                  } else {
                    Array.from(newRun.selectedTests).forEach((testId) => {
                      const runs = newRun.runsPerTask?.[testId] ?? newRun.trialsPerTest;
                      totalRuns += runs;
                    });
                  }

                  return `${totalRuns} runs`;
                })()}
              </div>
            )}
            <Button variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button
              onClick={handleStartRun}
              disabled={loading || !!urlError || newRun.selectedTests.size === 0}
            >
              {loading ? (
                <RefreshCw className="mr-2 h-4 w-4 animate-spin" />
              ) : (
                <Play className="mr-2 h-4 w-4" />
              )}
              Start Benchmark ({newRun.selectedTests.size})
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
