'use client';

/**
 * Unified Benchmark Dashboard Component
 * Handles both Shortcut and Longcut runs with unified cards
 */

import { authenticatedFetch } from '@/lib/api-client';
import { UnifiedRun } from '@/lib/types/unified-types';
import { memo, useEffect, useState } from 'react';
import { toast } from 'sonner';
import { mutate } from 'swr';
import type { BenchmarkRun, LongcutBenchmarkRunHttp, TestCase } from './benchmark-types';
import { MODAL_API_BASE_URL } from './benchmark-types';
import {
  fetchProgrammaticScores,
  loadFullDataIfNeeded as loadFullDataIfNeededUtil
} from './benchmarkDataUtils';
import { BenchmarkDialogs } from './BenchmarkDialogs';
import { BenchmarkHeader } from './BenchmarkHeader';
import { BenchmarkRunsList } from './BenchmarkRunsList';
import { BenchmarkTreeView } from './BenchmarkTreeView';
import { adaptRun } from './unified-adapter';
import { useBenchmarkRouting } from './useBenchmarkRouting';
import { useUnifiedRuns } from './useUnifiedRuns';

interface BenchmarkDashboardProps {
  initialTests: TestCase[];
  initialRuns: (BenchmarkRun | LongcutBenchmarkRunHttp)[];
  testsLoading: boolean;
  runsLoading: boolean;
  onTestsUpdate: () => void;
  onRunsUpdate: () => void;
  onFetchSpecificRun: (runId: string) => Promise<BenchmarkRun | LongcutBenchmarkRunHttp | null>;
  canEdit?: boolean;
  hoursToFetch?: number;
  onHoursChange?: (hours: number) => void;
  userEmail: string;
  authToken?: string | null;
  showLongcutRuns: boolean;
  onShowLongcutRunsChange: (value: boolean) => void;
  useLegacyLoading: boolean;
  onUseLegacyLoadingChange: (value: boolean) => void;
  // Pagination props
  testsPagination?: {
    currentPage: number;
    hasNext: boolean;
    hasPrev: boolean;
    pageSize: number;
  };
  onTestsPageChange?: (page: number, tags?: string[], search?: string) => void;
  // Tags
  allTags?: string[];
  onTagsUpdate?: () => void;
  // API URL
  apiUrl?: string;
}

export const BenchmarkDashboard = memo(function BenchmarkDashboard({
  initialTests,
  initialRuns,
  testsLoading: initialTestsLoading,
  runsLoading: initialRunsLoading,
  onTestsUpdate,
  onRunsUpdate,
  onFetchSpecificRun,
  canEdit = false,
  hoursToFetch,
  onHoursChange,
  userEmail,
  authToken,
  showLongcutRuns,
  onShowLongcutRunsChange,
  useLegacyLoading,
  onUseLegacyLoadingChange,
  testsPagination,
  onTestsPageChange,
  allTags = [],
  onTagsUpdate,
  apiUrl = MODAL_API_BASE_URL
}: BenchmarkDashboardProps) {
  // Use custom hooks
  const {
    viewMode,
    searchFilter,
    updateSearchFilter,
    switchViewMode,
    searchParams,
    router,
    pathname
  } = useBenchmarkRouting();
  const { runs, loading: runsLoadingState, setRuns } = useUnifiedRuns({ initialRuns });

  // Local state
  const [loading, setLoading] = useState(false);
  const [selectedRun, setSelectedRun] = useState<string | null>(null);
  const [loadingProgrammaticScores, setLoadingProgrammaticScores] = useState<Set<string>>(
    new Set()
  );
  const [showNewRunDialog, setShowNewRunDialog] = useState(false);
  const [availableTests, setAvailableTests] = useState<TestCase[]>(initialTests);
  const [testsLoading, setTestsLoading] = useState(initialTestsLoading);
  const [showCreateTestDialog, setShowCreateTestDialog] = useState(false);
  const [showBatchImportDialog, setShowBatchImportDialog] = useState(false);

  // Simplified edit state - just track which test is being edited
  const [editingTest, setEditingTest] = useState<TestCase | null>(null);

  // Function to handle on-demand loading of additional details
  const loadFullDataIfNeeded = async (runId: string): Promise<UnifiedRun | null> => {
    return loadFullDataIfNeededUtil(
      runId,
      initialRuns,
      onFetchSpecificRun,
      adaptRun,
      apiUrl,
      runs,
      setRuns
    );
  };

  // Function to load programmatic scores on demand when user clicks "View Details"
  // IMPORTANT: For longcut runs, this function depends on loadFullDataIfNeeded having already
  // been called to fetch task_groups via the longcut-details API.
  const loadProgrammaticScoresForRun = async (
    runId: string,
    updatedRun?: UnifiedRun | null
  ): Promise<void> => {
    // Check if already loading or already loaded
    if (loadingProgrammaticScores.has(runId)) {
      return;
    }

    // Check if this run already has programmatic scores
    const existingRun = runs.find((r) => r.id === runId);
    if (
      existingRun &&
      existingRun.groups.some((group) =>
        group.items.some(
          (item) =>
            item.programmatic_score ||
            (item.verifications && item.verifications.some((v) => v.metadata?.programmaticScores))
        )
      )
    ) {
      return;
    }

    setLoadingProgrammaticScores((prev) => new Set(prev).add(runId));

    let currentRun = updatedRun || runs.find((r) => r.id === runId);
    let originalRun = initialRuns.find(
      (r) =>
        ('run_id' in r && r.run_id === runId) || ('benchmark_id' in r && r.benchmark_id === runId)
    );

    // If we can't find the run by exact match, check if it's an individual run ID from a Longcut benchmark
    if (!originalRun) {
      // Check if this is an individual run ID from a Longcut benchmark
      const longcutRun = initialRuns.find(
        (r) => 'benchmark_id' in r && r.benchmark_id && runId.includes(r.benchmark_id.split('_')[0]) // Match the prefix part
      );

      if (longcutRun && 'benchmark_id' in longcutRun) {
        originalRun = longcutRun;
      } else {
        console.error(`Original run not found for ${runId}`);
        setLoadingProgrammaticScores((prev) => {
          const next = new Set(prev);
          next.delete(runId);
          return next;
        });
        return;
      }
    }

    try {
      let programmaticScores: any[] = [];

      if ('benchmark_id' in originalRun) {
        // This is a Longcut run - we need to fetch programmatic scores for each individual run
        const longcutRun = originalRun as LongcutBenchmarkRunHttp;

        // Check if we're already loading programmatic scores for this benchmark
        if (loadingProgrammaticScores.has(longcutRun.benchmark_id)) {
          return;
        }

        // Add the benchmark ID to loading state
        setLoadingProgrammaticScores((prev) => new Set(prev).add(longcutRun.benchmark_id));

        // Check if this benchmark already has programmatic scores loaded
        const existingBenchmarkRun = runs.find((r) => r.id === longcutRun.benchmark_id);
        if (
          existingBenchmarkRun &&
          existingBenchmarkRun.groups.some((group) =>
            group.items.some(
              (item) =>
                item.programmatic_score ||
                (item.verifications &&
                  item.verifications.some((v) => v.metadata?.programmaticScores))
            )
          )
        ) {
          return;
        }
        // For longcut runs, we should ONLY use currentRun.groups (from loadFullDataIfNeeded)
        const hasTaskGroups = currentRun && currentRun.groups && currentRun.groups.length > 0;

        if (!hasTaskGroups) {
          console.error(
            `No task groups found for Longcut benchmark: ${longcutRun.benchmark_id}. This should have been loaded by loadFullDataIfNeeded.`
          );
          return;
        }

        // Fetch programmatic scores using the benchmark ID (not individual run IDs)
        // The programmatic scores API returns scores organized by benchmark ID
        try {
          const scores = await fetchProgrammaticScores(longcutRun.benchmark_id, apiUrl);
          programmaticScores = scores;
        } catch (error) {
          console.error(`Failed to fetch scores for benchmark ${longcutRun.benchmark_id}:`, error);
          programmaticScores = [];
        }
      } else {
        // This is a Shortcut run - fetch normally
        programmaticScores = await fetchProgrammaticScores(runId, apiUrl);
      }

      // Update the run with programmatic scores
      const targetRunId = 'benchmark_id' in originalRun ? originalRun.benchmark_id : runId;
      setRuns((prevRuns) =>
        prevRuns.map((run) => {
          if (run.id === targetRunId) {
            // For Longcut runs, we need to ensure we have full data before adding programmatic scores
            if ('benchmark_id' in originalRun && run.groups.length === 0) {
              // This is a Longcut run with light data - we need to load full data first
              // Check if the originalRun now has task_groups (full data was loaded)
              const longcutRun = originalRun as LongcutBenchmarkRunHttp;
              if (longcutRun.task_groups && longcutRun.task_groups.length > 0) {
                // Full data is available in originalRun, reconvert with programmatic scores
                return adaptRun(longcutRun, programmaticScores);
              } else {
                // Still no full data available
                console.warn(
                  `Longcut run ${targetRunId} has no groups and no task_groups in originalRun - full data may not be loaded yet`
                );
                return run; // Return unchanged if no groups available
              }
            }

            // For Shortcut runs or Longcut runs that already have groups
            // Preserve the existing run data and just add programmatic scores
            return {
              ...run,
              // Update programmatic scores in the run's groups
              groups: run.groups.map((group) => ({
                ...group,
                items: group.items.map((item) => ({
                  ...item,
                  // Add programmatic scores to verification metadata if available
                  verifications:
                    item.verifications?.map((verification) => ({
                      ...verification,
                      metadata: {
                        ...verification.metadata,
                        programmaticScores: programmaticScores.filter(
                          (ps) => ps.task_id === group.id || ps.original_task_id === group.id
                        )
                      }
                    })) || item.verifications
                }))
              }))
            };
          }
          return run;
        })
      );
    } catch (error) {
      console.error(`Failed to load programmatic scores for run ${runId}:`, error);
    } finally {
      setLoadingProgrammaticScores((prev) => {
        const next = new Set(prev);
        // Remove both the original runId and the benchmark ID if it's a Longcut run
        next.delete(runId);
        if ('benchmark_id' in originalRun) {
          next.delete(originalRun.benchmark_id);
        }
        return next;
      });
    }
  };

  // Update availableTests when initialTests changes
  useEffect(() => {
    setAvailableTests(initialTests);
    setTestsLoading(initialTestsLoading);
  }, [initialTests, initialTestsLoading]);

  // Check for run_id in URL params on mount
  useEffect(() => {
    const runId = searchParams.get('run_id');
    if (runId) {
      setSelectedRun(runId);
      // Fetch the specific run
      onFetchSpecificRun(runId);
    }
  }, [searchParams, onFetchSpecificRun]);

  const loadAvailableTests = async () => {
    onTestsUpdate();
  };

  const loadBenchmarkRuns = async () => {
    onRunsUpdate();
  };

  const handleStartBenchmarkRun = async (
    tests: Record<string, number>,
    targetUrl: string,
    prLink: string,
    model: string,
    agentMode?: string,
    triggerAnalysis?: boolean,
    runMode?: 'shortcut' | 'v1-sdk',
    customAgentUrl?: string,
    maxConcurrentSessions?: number
  ) => {
    try {
      setLoading(true);

      // Prepare headers with authorization if available
      const headers: Record<string, string> = {
        'Content-Type': 'application/json'
      };

      // Add authorization header if user is authenticated
      if (authToken) {
        headers['Authorization'] = `Bearer ${authToken}`;
      }

      let response;

      if (runMode === 'v1-sdk') {
        // Use new /v1/benchmark-runs route with SDK runner
        // Convert tests to task_runs format for v1 API
        const taskRuns: Record<string, any> = {};
        Object.entries(tests).forEach(([taskId, repeatCount]) => {
          taskRuns[taskId] = {
            task_id: taskId,
            task_repeat_count: repeatCount,
            verifier_repeat_counts_per_task_repeat: {
              accuracy_verification: 1 // Run 1 accuracy verification per task
            }
          };
        });

        // Agent server URL must be explicitly provided (defaults to staging-agent)
        const agentServerUrl = customAgentUrl || 'https://staging-agent.fundamentalresearch.ai';

        const requestBody = {
          task_runs: taskRuns,
          agent_server_url: agentServerUrl, // Agent backend API URL
          api_url: targetUrl, // Browser/frontend URL
          model: model,
          bypass_rate_limit: false,
          description: prLink || undefined,
          agent_commit_id: '',
          trigger_analysis: triggerAnalysis ?? false,
          max_concurrent_sessions: maxConcurrentSessions ?? undefined
        };

        response = await authenticatedFetch(`${apiUrl}/v1/benchmark-runs`, {
          method: 'POST',
          headers,
          body: JSON.stringify(requestBody)
        });
      } else {
        // Use legacy /start-benchmark route with Playwright
        const requestBody = {
          tests: tests,
          target_url: targetUrl,
          pr_link: prLink,
          model: model,
          num_verification_runs: 0, // Always 0 for programmatic only
          programmatic_only: true, // Always true
          agent_mode: agentMode,
          trigger_analysis: triggerAnalysis ?? false,
          max_concurrent_sessions: maxConcurrentSessions ?? undefined
        };

        response = await authenticatedFetch(`${apiUrl}/start-benchmark`, {
          method: 'POST',
          headers,
          body: JSON.stringify(requestBody)
        });
      }

      if (response.ok) {
        const result = await response.json();
        // Refresh runs after starting
        loadBenchmarkRuns();
        // Also invalidate SWR cache for tree view
        mutate((key) => typeof key === 'string' && key.includes('/v1/benchmark-runs'));
        setShowNewRunDialog(false);

        // Show success toast for v1-sdk runs with benchmark run ID
        if (runMode === 'v1-sdk' && result.benchmark_run_id) {
          toast.success(`Started benchmark run ${result.benchmark_run_id}`);
        }

        return result;
      } else {
        const error = await response.text();
        throw new Error(error || 'Failed to start benchmark run');
      }
    } catch (error) {
      console.error('Error starting benchmark run:', error);
      throw error;
    } finally {
      setLoading(false);
    }
  };

  const handleLongcutTest = async (
    tasks: Record<string, number>,
    taskType: 'name' | 'tag',
    agentUrl: string,
    triggerAnalysis?: boolean
  ) => {
    try {
      setLoading(true);

      // Convert parameters to JSON - no vals needed for programmatic only
      const vals: Record<string, number> = {};
      Object.keys(tasks).forEach((key) => {
        vals[key] = 0; // Always 0 for programmatic only
      });

      const requestBody = {
        timestamp: new Date().toISOString(),
        task_type: taskType,
        tasks: tasks,
        vals: vals,
        api_url: agentUrl,
        programmatic_only: true, // Always true
        large: false,
        verify_only: false,
        trigger_analysis: triggerAnalysis ?? false
      };

      // Prepare headers with authorization if available
      const headers: Record<string, string> = {
        'Content-Type': 'application/json'
      };

      // Add authorization header if user is authenticated
      if (authToken) {
        headers['Authorization'] = `Bearer ${authToken}`;
      }

      const response = await authenticatedFetch(`${apiUrl}/start-longcut`, {
        method: 'POST',
        headers,
        body: JSON.stringify(requestBody)
      });

      if (response.ok) {
        const result = await response.json();
        // Refresh runs after starting
        loadBenchmarkRuns();
        // Also invalidate SWR cache for tree view
        mutate((key) => typeof key === 'string' && key.includes('/v1/benchmark-runs'));
        setShowNewRunDialog(false);
        return result;
      } else {
        const error = await response.text();
        throw new Error(error || 'Failed to start Longcut test');
      }
    } catch (error) {
      console.error('Error starting Longcut test:', error);
      throw error;
    } finally {
      setLoading(false);
    }
  };

  const handleCreateTest = async (formData: FormData, showSuccessDialog = true) => {
    setLoading(true);

    try {
      const response = await authenticatedFetch(`${apiUrl}/create-test`, {
        method: 'POST',
        body: formData
      });

      if (response.ok) {
        const result = await response.json();

        // Refresh the test list
        loadAvailableTests();

        if (showSuccessDialog) {
          setShowCreateTestDialog(false);
        }

        return result;
      } else {
        const error = await response.text();
        throw new Error(error || 'Failed to create test');
      }
    } catch (error) {
      console.error('Error creating test:', error);
      throw error;
    } finally {
      setLoading(false);
    }
  };

  const deleteTest = async (taskId: string) => {
    if (!confirm('Are you sure you want to delete this test?')) {
      return;
    }

    try {
      const response = await authenticatedFetch(`${apiUrl}/delete-test/${taskId}`, {
        method: 'DELETE'
      });

      if (response.ok) {
        // Refresh the test list
        loadAvailableTests();
      } else {
        throw new Error('Failed to delete test');
      }
    } catch (error) {
      console.error('Error deleting test:', error);
      throw error;
    }
  };

  const handleUpdateTest = async (taskId: string, formData: FormData) => {
    setLoading(true);

    try {
      const response = await authenticatedFetch(`${apiUrl}/update-test/${taskId}`, {
        method: 'PUT',
        body: formData
      });

      if (response.ok) {
        const result = await response.json();

        // Refresh the test list
        loadAvailableTests();
        setEditingTest(null);

        return result;
      } else {
        const error = await response.text();
        throw new Error(error || 'Failed to update test');
      }
    } catch (error) {
      console.error('Error updating test:', error);
      throw error;
    } finally {
      setLoading(false);
    }
  };

  const handleReverifyRun = async (
    runId: string,
    targetUrl: string = 'https://staging.tryshortcut.ai'
  ) => {
    setLoading(true);

    try {
      const response = await authenticatedFetch(`${apiUrl}/start-benchmark`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          existing_run_id: runId,
          target_url: targetUrl, // Use provided URL
          pr_link: '', // Empty for reverification
          model: 'claude-sonnet-4-20250514' // Default model
        })
      });

      const data = await response.json();

      if (data.request_id) {
        alert(`Reverification started: ${data.request_id}`);
        // Refresh runs after a short delay - use parent's fetch
        setTimeout(() => loadBenchmarkRuns(), 2000);
      } else {
        throw new Error(data.error || 'Failed to start reverification');
      }
    } catch (error) {
      console.error('Error starting reverification:', error);
      alert('Failed to start reverification');
      throw error; // Re-throw so the UI can handle the error state
    } finally {
      setLoading(false);
    }
  };

  const handleAnalyzeBenchmark = async (runId: string) => {
    try {
      const response = await authenticatedFetch(`${apiUrl}/analyze_benchmark/${runId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' }
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.error || 'Failed to start analysis');
      }

      // Refresh the runs list to pick up the updated metadata with trigger_analysis flag
      // This will cause the analyze button to hide and the analysis dropdowns to show
      onRunsUpdate();
    } catch (error) {
      console.error('Error starting analysis:', error);
      throw error;
    }
  };

  // If tree view mode is enabled, show tree view layout instead
  if (viewMode === 'tree') {
    return (
      <>
        <BenchmarkTreeView
          apiUrl={apiUrl}
          onSwitchToListView={() => switchViewMode('list')}
          onNewRun={() => setShowNewRunDialog(true)}
        />

        {/* Dialogs - shared between list and tree views */}
        <BenchmarkDialogs
          showBatchImportDialog={showBatchImportDialog}
          onBatchImportOpenChange={setShowBatchImportDialog}
          onBatchImportSave={(formData) => handleCreateTest(formData, false)}
          onBatchImportSuccess={loadAvailableTests}
          showCreateTestDialog={showCreateTestDialog}
          onCreateTestOpenChange={setShowCreateTestDialog}
          onCreateTestSave={handleCreateTest}
          editingTest={editingTest}
          onEditTestOpenChange={(open) => !open && setEditingTest(null)}
          onEditTestSave={handleUpdateTest}
          canEdit={canEdit}
          showNewRunDialog={showNewRunDialog}
          onNewRunOpenChange={setShowNewRunDialog}
          availableTests={availableTests}
          testsLoading={testsLoading}
          onStartRun={handleStartBenchmarkRun}
          onLongcutTest={handleLongcutTest}
          allTags={allTags}
          testsPagination={testsPagination}
          onTestsPageChange={onTestsPageChange}
          loading={loading}
        />
      </>
    );
  }

  return (
    <div className="space-y-6">
      <BenchmarkHeader
        canEdit={canEdit}
        onSwitchToTreeView={() => switchViewMode('tree')}
        onBatchImport={() => setShowBatchImportDialog(true)}
        onCreateTest={() => setShowCreateTestDialog(true)}
        onNewRun={() => setShowNewRunDialog(true)}
      />

      {/* All Dialogs */}
      <BenchmarkDialogs
        showBatchImportDialog={showBatchImportDialog}
        onBatchImportOpenChange={setShowBatchImportDialog}
        onBatchImportSave={(formData) => handleCreateTest(formData, false)}
        onBatchImportSuccess={loadAvailableTests}
        showCreateTestDialog={showCreateTestDialog}
        onCreateTestOpenChange={setShowCreateTestDialog}
        onCreateTestSave={handleCreateTest}
        editingTest={editingTest}
        onEditTestOpenChange={(open) => !open && setEditingTest(null)}
        onEditTestSave={handleUpdateTest}
        canEdit={canEdit}
        showNewRunDialog={showNewRunDialog}
        onNewRunOpenChange={setShowNewRunDialog}
        availableTests={availableTests}
        testsLoading={testsLoading}
        onStartRun={handleStartBenchmarkRun}
        onLongcutTest={handleLongcutTest}
        allTags={allTags}
        testsPagination={testsPagination}
        onTestsPageChange={onTestsPageChange}
        loading={loading}
      />

      <BenchmarkRunsList
        runs={runs}
        loading={runsLoadingState || loading || initialRunsLoading}
        onRefresh={loadBenchmarkRuns}
        searchFilter={searchFilter}
        onSearchChange={updateSearchFilter}
        availableTests={availableTests}
        onLoadFullData={loadFullDataIfNeeded}
        onLoadProgrammaticScores={loadProgrammaticScoresForRun}
        loadingProgrammaticScores={loadingProgrammaticScores}
        userEmail={userEmail}
        onReverifyRun={handleReverifyRun}
        onAnalyzeBenchmark={handleAnalyzeBenchmark}
        hoursToFetch={hoursToFetch}
        onHoursChange={onHoursChange}
      />
    </div>
  );
});
