'use client';

/**
 * Unified Benchmark Dashboard Component
 * Handles both Shortcut and Longcut runs with unified cards
 */

import { Button } from '@/components/ui/button';

import { UnifiedRun } from '@/lib/types/unified-types';
import { FolderOpen, Play, Plus } from 'lucide-react';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { memo, useEffect, useMemo, useState } from 'react';
import { mutate } from 'swr';
import { BatchImportDialog } from './BatchImportDialog';
import type { BenchmarkRun, LongcutBenchmarkRunHttp, TestCase } from './benchmark-types';
import { MODAL_API_BASE_URL } from './benchmark-types';
import { BenchmarkRunsList } from './BenchmarkRunsList';
import { CreateTestDialog } from './CreateTestDialog';
import { EditTestDialog } from './EditTestDialog';
import { NewRunDialog } from './NewRunDialog';
import { TreeViewLayout } from './TreeViewLayout';
import { adaptRun } from './unified-adapter';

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
  const searchParams = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const [runs, setRuns] = useState<UnifiedRun[]>([]);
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

  // Get view mode from URL params (default to list view)
  const viewMode = searchParams.get('view') || 'list';

  // Get search filter from URL params
  const searchFilter = searchParams.get('search') || '';

  // Function to update search parameter
  const updateSearchFilter = (value: string) => {
    const params = new URLSearchParams(searchParams.toString());
    if (value) {
      params.set('search', value);
    } else {
      params.delete('search');
    }
    router.push(`${pathname}?${params.toString()}`);
  };

  // Simplified edit state - just track which test is being edited
  const [editingTest, setEditingTest] = useState<TestCase | null>(null);

  // Helper type guard to check if a run is a Shortcut run
  const isShortcutRun = (run: BenchmarkRun | LongcutBenchmarkRunHttp): run is BenchmarkRun => {
    return !(
      'benchmark_id' in run ||
      ('type' in run && (run as any).type === 'longcut') ||
      ('run_id' in run && typeof run.run_id === 'string' && run.run_id.includes('_longcut_'))
    );
  };

  // Create a stable reference for initialRuns that changes when content changes
  const initialRunsKey = useMemo(() => {
    return initialRuns
      .map((run) => {
        const id =
          'run_id' in run ? run.run_id : 'benchmark_id' in run ? run.benchmark_id : 'unknown';
        const hasTasks = 'tasks' in run && run.tasks && run.tasks.length > 0;
        return `${id}-${hasTasks}`;
      })
      .join('|');
  }, [initialRuns]);

  // Helper to fetch Longcut details if needed
  const fetchLongcutDetails = async (benchmarkId: string) => {
    try {
      const url = `${apiUrl}/runs/${benchmarkId}/longcut-details`;
      const response = await fetch(url);

      if (response.ok) {
        const data = await response.json();
        return data;
      } else if (response.status === 404) {
        console.warn(`Longcut benchmark ${benchmarkId} not found (404)`);
      } else {
        console.error(`Failed to fetch Longcut details for ${benchmarkId}: ${response.status}`);
        const errorText = await response.text();
        console.error(`Error response: ${errorText}`);
      }
    } catch (e) {
      console.error('Failed to fetch Longcut details:', e);
    }
    return null;
  };

  // Helper to fetch programmatic scores for Longcut
  const fetchProgrammaticScores = async (benchmarkId: string) => {
    try {
      const url = `${apiUrl}/runs/${benchmarkId}/programmatic-scores`;
      const response = await fetch(url);

      if (response.ok) {
        const data = await response.json();
        return data.programmatic_scores || [];
      } else {
        console.error(
          `Failed to fetch programmatic scores: ${response.status} ${response.statusText}`
        );
        const errorText = await response.text();
        console.error(`Error response: ${errorText}`);
      }
    } catch (e) {
      console.error('Failed to fetch programmatic scores:', e);
    }
    return [];
  };

  // Function to handle on-demand loading of additional details
  const loadFullDataIfNeeded = async (runId: string): Promise<UnifiedRun | null> => {
    const run = initialRuns.find((r) => {
      // Check both Shortcut (run_id) and Longcut (benchmark_id) runs
      return (
        ('run_id' in r && r.run_id === runId) || ('benchmark_id' in r && r.benchmark_id === runId)
      );
    });
    if (run) {
      // Check if run has full data - different for Shortcut vs Longcut runs
      const hasFullData =
        ('tasks' in run && run.tasks && run.tasks.length > 0) ||
        ('task_groups' in run && run.task_groups && run.task_groups.length > 0);
      if (!hasFullData) {
        if ('benchmark_id' in run) {
          // For longcut runs, use fetchLongcutDetails
          const longcutData = await fetchLongcutDetails(run.benchmark_id);
          if (longcutData && longcutData.task_groups && longcutData.task_groups.length > 0) {
            // Create updated run with task groups
            const updatedRun = {
              ...run,
              task_groups: longcutData.task_groups,
              average_programmatic_score: longcutData.average_programmatic_score
            };
            const adaptedRun = adaptRun(updatedRun);
            setRuns((prevRuns) => {
              const newRuns = prevRuns.map((r) => (r.id === runId ? adaptedRun : r));
              return newRuns;
            });
            return adaptedRun;
          } else {
            return null;
          }
        } else {
          // For shortcut runs, use the original method
          const updatedRun = await onFetchSpecificRun(runId);
          if (updatedRun) {
            const adaptedRun = adaptRun(updatedRun);
            setRuns((prevRuns) => prevRuns.map((r) => (r.id === runId ? adaptedRun : r)));
            return adaptedRun;
          }
          return null;
        }
      } else {
        return runs.find((r) => r.id === runId) || null;
      }
    } else {
      const updatedRun = await onFetchSpecificRun(runId);
      if (updatedRun) {
        const adaptedRun = adaptRun(updatedRun);
        // Add the new run to the runs state
        setRuns((prevRuns) => {
          // Check if it already exists
          const exists = prevRuns.some((r) => r.id === adaptedRun.id);
          if (exists) {
            return prevRuns.map((r) => (r.id === adaptedRun.id ? adaptedRun : r));
          } else {
            return [...prevRuns, adaptedRun];
          }
        });
        return adaptedRun;
      }
      return null;
    }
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
          const scores = await fetchProgrammaticScores(longcutRun.benchmark_id);
          programmaticScores = scores;
        } catch (error) {
          console.error(`Failed to fetch scores for benchmark ${longcutRun.benchmark_id}:`, error);
          programmaticScores = [];
        }
      } else {
        // This is a Shortcut run - fetch normally
        programmaticScores = await fetchProgrammaticScores(runId);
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

  // Convert initial runs to unified format on mount and when they change
  useEffect(() => {
    const convertRuns = async () => {
      setLoading(true);
      const unifiedRuns: UnifiedRun[] = [];

      for (const run of initialRuns) {
        if (!isShortcutRun(run)) {
          const longcutRun = run as LongcutBenchmarkRunHttp;

          // Check if this Longcut run already has full data (task_groups)
          const hasFullData = longcutRun.task_groups && longcutRun.task_groups.length > 0;

          if (hasFullData) {
          } else {
          }

          // Only skip runs that we know have no data at all
          if (longcutRun.total_runs === 0 && longcutRun.total_vals === 0) {
            continue;
          }

          unifiedRuns.push(adaptRun(longcutRun));
        } else {
          const shortcutRun = run as BenchmarkRun;

          // Check if this Shortcut run already has full data (tasks)
          const hasFullData = shortcutRun.tasks && shortcutRun.tasks.length > 0;

          if (hasFullData) {
          } else {
          }

          unifiedRuns.push(adaptRun(shortcutRun));
        }
      }

      // Sort by timestamp (newest first)
      unifiedRuns.sort((a, b) => {
        const aTime = a.timestamp ? new Date(a.timestamp).getTime() : 0;
        const bTime = b.timestamp ? new Date(b.timestamp).getTime() : 0;
        return bTime - aTime;
      });

      // Deduplicate runs by ID to prevent React key warnings
      const uniqueRuns = unifiedRuns.filter(
        (run, index, self) => index === self.findIndex((r) => r.id === run.id)
      );

      setRuns(uniqueRuns);
      setLoading(false);
    };

    convertRuns();
  }, [initialRunsKey]);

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
    triggerAnalysis?: boolean
  ) => {
    try {
      setLoading(true);

      // Convert parameters to JSON
      const requestBody = {
        tests: tests,
        target_url: targetUrl,
        pr_link: prLink,
        model: model,
        num_verification_runs: 0, // Always 0 for programmatic only
        programmatic_only: true, // Always true
        agent_mode: agentMode,
        trigger_analysis: triggerAnalysis ?? false
      };

      // Prepare headers with authorization if available
      const headers: Record<string, string> = {
        'Content-Type': 'application/json'
      };

      // Add authorization header if user is authenticated
      if (userEmail) {
        headers['Authorization'] = `Bearer ${userEmail.split('@')[0]}`;
      }

      const response = await fetch(`${apiUrl}/start-benchmark`, {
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
      if (userEmail) {
        headers['Authorization'] = `Bearer ${userEmail.split('@')[0]}`;
      }

      const response = await fetch(`${apiUrl}/start-longcut`, {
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
      const response = await fetch(`${apiUrl}/create-test`, {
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
      const response = await fetch(`${apiUrl}/delete-test/${taskId}`, {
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
      const response = await fetch(`${apiUrl}/update-test/${taskId}`, {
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
      const response = await fetch(`${apiUrl}/start-benchmark`, {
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
      const response = await fetch(`${apiUrl}/analyze_benchmark/${runId}`, {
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
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  const params = new URLSearchParams(searchParams.toString());
                  params.delete('view');
                  router.push(`${pathname}?${params.toString()}`);
                }}
              >
                Switch to List View
              </Button>
              <Button
                onClick={() => setShowNewRunDialog(true)}
                size="sm"
                className="flex items-center gap-2"
              >
                <Plus className="h-4 w-4" />
                New Run
              </Button>
            </div>
          </div>
          <div className="flex-1 overflow-hidden">
            <TreeViewLayout apiUrl={apiUrl} />
          </div>
        </div>

        {/* New Run Dialog - shared between list and tree views */}
        <NewRunDialog
          open={showNewRunDialog}
          onOpenChange={setShowNewRunDialog}
          availableTests={availableTests}
          testsLoading={testsLoading}
          onStartRun={handleStartBenchmarkRun}
          onLongcutTest={handleLongcutTest}
          loading={loading}
          allTags={allTags}
          currentPage={testsPagination?.currentPage}
          hasNext={testsPagination?.hasNext}
          hasPrev={testsPagination?.hasPrev}
          onPageChange={onTestsPageChange}
        />
      </>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-2xl font-bold">Benchmark Runs</h2>

        {/* Move existing buttons to the right */}
        {canEdit ? (
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                const params = new URLSearchParams(searchParams.toString());
                params.set('view', 'tree');
                router.push(`${pathname}?${params.toString()}`);
              }}
            >
              Switch to Tree View
              <span className="ml-2 rounded-full bg-blue-100 px-2 py-0.5 text-xs font-medium text-blue-700">
                Preview
              </span>
            </Button>
            <Button onClick={() => setShowBatchImportDialog(true)} variant="outline">
              <FolderOpen className="mr-2 h-4 w-4" />
              Batch Import
            </Button>
            <Button onClick={() => setShowCreateTestDialog(true)} variant="outline">
              <Plus className="mr-2 h-4 w-4" />
              Create Test
            </Button>
            <Button onClick={() => setShowNewRunDialog(true)} className="flex items-center gap-2">
              <Play className="h-4 w-4" />
              New Benchmark Run
            </Button>
          </div>
        ) : (
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                const params = new URLSearchParams(searchParams.toString());
                params.set('view', 'tree');
                router.push(`${pathname}?${params.toString()}`);
              }}
            >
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

      {/* Batch Import Dialog - simplified props */}
      <BatchImportDialog
        open={showBatchImportDialog}
        onOpenChange={setShowBatchImportDialog}
        onSave={(formData) => handleCreateTest(formData, false)}
        onSuccess={loadAvailableTests} // Just pass the refresh callback
      />

      {/* Create Test Dialog */}
      <CreateTestDialog
        open={showCreateTestDialog}
        onOpenChange={setShowCreateTestDialog}
        onSave={handleCreateTest}
        loading={loading}
      />

      {/* Edit Test Dialog */}
      <EditTestDialog
        test={editingTest}
        open={!!editingTest}
        onOpenChange={(open) => !open && setEditingTest(null)}
        onSave={handleUpdateTest}
        loading={loading}
        canEdit={canEdit}
      />

      {/* New Run Dialog */}
      <NewRunDialog
        open={showNewRunDialog}
        onOpenChange={setShowNewRunDialog}
        availableTests={availableTests}
        testsLoading={testsLoading}
        onStartRun={handleStartBenchmarkRun}
        onLongcutTest={handleLongcutTest}
        loading={loading}
        allTags={allTags}
        // Pagination props
        currentPage={testsPagination?.currentPage}
        hasNext={testsPagination?.hasNext}
        hasPrev={testsPagination?.hasPrev}
        onPageChange={onTestsPageChange}
      />

      <BenchmarkRunsList
        runs={runs}
        loading={loading || initialRunsLoading}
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
