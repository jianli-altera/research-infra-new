'use client';

/**
 * Unified Benchmark Dashboard Component
 * Handles both Shortcut and Longcut runs with unified cards
 */

import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger
} from '@/components/ui/dropdown-menu';
import { UnifiedRun } from '@/lib/types/unified-types';
import { ChevronDown, FolderOpen, Play, Plus } from 'lucide-react';
import { useSearchParams } from 'next/navigation';
import { memo, useEffect, useMemo, useState } from 'react';
import { BatchImportDialog } from './BatchImportDialog';
import type { BenchmarkRun, LongcutBenchmarkRunHttp, TestCase } from './benchmark-types';
import { MODAL_API_BASE_URL } from './benchmark-types';
import { BenchmarkRunsList } from './BenchmarkRunsList';
import { CreateTestDialog } from './CreateTestDialog';
import { EditTestDialog } from './EditTestDialog';
import { NewRunDialog } from './NewRunDialog';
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
  onTagsUpdate
}: BenchmarkDashboardProps) {
  const searchParams = useSearchParams();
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

  // Add search state for filtering runs
  const [searchFilter, setSearchFilter] = useState('');

  // Simplified edit state - just track which test is being edited
  const [editingTest, setEditingTest] = useState<TestCase | null>(null);

  // Helper type guard to check if a run is a Shortcut run
  const isShortcutRun = (run: BenchmarkRun | LongcutBenchmarkRunHttp): run is BenchmarkRun => {
    return 'run_id' in run && (!('type' in run) || run.type === 'shortcut');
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
      const url = `${MODAL_API_BASE_URL}/runs/${benchmarkId}/longcut-details`;
      const response = await fetch(url);

      if (response.ok) {
        const data = await response.json();
        return data.task_groups || [];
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
    return [];
  };

  // Helper to fetch programmatic scores for Longcut
  const fetchProgrammaticScores = async (benchmarkId: string) => {
    try {
      const url = `${MODAL_API_BASE_URL}/runs/${benchmarkId}/programmatic-scores`;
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
  const loadFullDataIfNeeded = async (runId: string) => {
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
        const updatedRun = await onFetchSpecificRun(runId);
        if (updatedRun) {
          // Update the runs state with the new data
          setRuns((prevRuns) => prevRuns.map((r) => (r.id === runId ? adaptRun(updatedRun) : r)));
        }
      } else {
        // Run already has full data, no need to fetch
      }
    } else {
      const updatedRun = await onFetchSpecificRun(runId);
      if (updatedRun) {
        // Add the new run to the runs state
        setRuns((prevRuns) => {
          const newUnifiedRun = adaptRun(updatedRun);
          // Check if it already exists
          const exists = prevRuns.some((r) => r.id === newUnifiedRun.id);
          if (exists) {
            return prevRuns.map((r) => (r.id === newUnifiedRun.id ? newUnifiedRun : r));
          } else {
            return [...prevRuns, newUnifiedRun];
          }
        });
      }
    }
  };

  // Function to load programmatic scores on demand when user clicks "View Details"
  const loadProgrammaticScoresForRun = async (runId: string) => {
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

    // Find the original run to determine if it's a Longcut or Shortcut run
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

        // Ensure we have task groups loaded - fetch if not present
        if (!longcutRun.task_groups || longcutRun.task_groups.length === 0) {
          const taskGroups = await fetchLongcutDetails(longcutRun.benchmark_id);
          if (taskGroups.length === 0) {
            console.error(`No task groups found for Longcut benchmark: ${longcutRun.benchmark_id}`);
            return;
          }
          longcutRun.task_groups = taskGroups;
        }

        // Get all individual run IDs from the task groups
        const individualRunIds: string[] = [];
        if (longcutRun.task_groups) {
          longcutRun.task_groups.forEach((taskGroup, groupIndex) => {
            if (taskGroup.runs) {
              taskGroup.runs.forEach((run, runIndex) => {
                if (run.run_id) {
                  individualRunIds.push(run.run_id);
                } else {
                  console.warn(`Run ${runIndex} in group ${groupIndex} missing run_id:`, run);
                }
              });
            } else {
              console.warn(`Task group ${groupIndex} has no runs property:`, taskGroup);
            }
          });
        } else {
          console.warn(`Longcut run has no task_groups:`, longcutRun);
        }

        if (individualRunIds.length === 0) {
          console.warn(
            `No individual runs found for Longcut benchmark: ${longcutRun.benchmark_id}`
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

      setRuns(unifiedRuns);
      setLoading(false);
    };

    convertRuns();
  }, [initialRunsKey]);

  // Calculate real-time metrics from runs data
  // Filter to only shortcut runs for test case counting (like original dashboard)
  const shortcutRuns = runs.filter((run) => run.kind === 'shortcut');

  const metrics = {
    totalRuns: runs.length,
    totalTestCases: shortcutRuns.reduce((sum, run) => sum + (run.total_items || 0), 0),
    successRate:
      shortcutRuns.length > 0
        ? Math.round(
            (shortcutRuns.reduce((sum, run) => sum + (run.completed_items || 0), 0) /
              shortcutRuns.reduce((sum, run) => sum + (run.total_items || 0), 0)) *
              100
          ) || 0
        : 0,
    avgRuntime: (() => {
      if (shortcutRuns.length === 0) return 0;

      // Calculate total execution time across all individual tests/tasks
      let totalExecutionTime = 0;
      let totalTestCount = 0;

      shortcutRuns.forEach((run) => {
        run.groups.forEach((group) => {
          group.items.forEach((item) => {
            if (item.total_time_ms && item.total_time_ms > 0) {
              totalExecutionTime += item.total_time_ms;
              totalTestCount++;
            }
          });
        });
      });

      // Return average execution time per test in seconds
      return totalTestCount > 0 ? Math.round(totalExecutionTime / totalTestCount / 1000) : 0;
    })()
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
    numVerificationRuns: number,
    programmaticOnly?: boolean,
    agentMode?: string
  ) => {
    try {
      setLoading(true);

      // Convert parameters to JSON
      const requestBody = {
        tests: tests,
        target_url: targetUrl,
        pr_link: prLink,
        model: model,
        num_verification_runs: numVerificationRuns,
        programmatic_only: programmaticOnly,
        agent_mode: agentMode
      };

      // Prepare headers with authorization if available
      const headers: Record<string, string> = {
        'Content-Type': 'application/json'
      };

      // Add authorization header if user is authenticated
      if (userEmail) {
        headers['Authorization'] = `Bearer ${userEmail.split('@')[0]}`;
      }

      const response = await fetch(`${MODAL_API_BASE_URL}/start-benchmark`, {
        method: 'POST',
        headers,
        body: JSON.stringify(requestBody)
      });

      if (response.ok) {
        const result = await response.json();
        // Refresh runs after starting
        loadBenchmarkRuns();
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
    vals: Record<string, number>,
    taskType: 'name' | 'tag',
    agentUrl: string,
    programmaticOnly?: boolean
  ) => {
    try {
      setLoading(true);

      // Convert parameters to JSON
      const requestBody = {
        timestamp: new Date().toISOString(),
        task_type: taskType,
        tasks: tasks,
        vals: vals,
        api_url: agentUrl,
        programmatic_only: programmaticOnly || false,
        large: false,
        verify_only: false
      };

      // Prepare headers with authorization if available
      const headers: Record<string, string> = {
        'Content-Type': 'application/json'
      };

      // Add authorization header if user is authenticated
      if (userEmail) {
        headers['Authorization'] = `Bearer ${userEmail.split('@')[0]}`;
      }

      const response = await fetch(`${MODAL_API_BASE_URL}/start-longcut`, {
        method: 'POST',
        headers,
        body: JSON.stringify(requestBody)
      });

      if (response.ok) {
        const result = await response.json();
        // Refresh runs after starting
        loadBenchmarkRuns();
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
      const response = await fetch(`${MODAL_API_BASE_URL}/create-test`, {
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
      const response = await fetch(`${MODAL_API_BASE_URL}/delete-test/${taskId}`, {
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
      const response = await fetch(`${MODAL_API_BASE_URL}/update-test/${taskId}`, {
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
      const response = await fetch(`${MODAL_API_BASE_URL}/start-benchmark`, {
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

  return (
    <div className="space-y-6">
      {/* Overview Cards */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Total Runs</CardTitle>
            <ChevronDown className="text-muted-foreground h-4 w-4" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{metrics.totalRuns}</div>
            <p className="text-muted-foreground text-xs">Benchmark runs loaded</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Total Test Cases</CardTitle>
            <ChevronDown className="text-muted-foreground h-4 w-4" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{metrics.totalTestCases}</div>
            <p className="text-muted-foreground text-xs">Across all benchmark runs</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Success Rate</CardTitle>
            <ChevronDown className="text-muted-foreground h-4 w-4" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{metrics.successRate}%</div>
            <p className="text-muted-foreground text-xs">Overall test success rate</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Avg Runtime</CardTitle>
            <ChevronDown className="text-muted-foreground h-4 w-4" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{metrics.avgRuntime}s</div>
            <p className="text-muted-foreground text-xs">Average test execution time</p>
          </CardContent>
        </Card>
      </div>

      {/* New Run Section - Add hours selector here */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-4">
          <h2 className="text-2xl font-bold">Benchmark Runs</h2>
          {/* Add hours selector */}
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="outline" size="sm" className="w-[140px]">
                Last {hoursToFetch} hours
                <ChevronDown className="ml-2 h-4 w-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent>
              <DropdownMenuItem onClick={() => onHoursChange?.(6)}>Last 6 hours</DropdownMenuItem>
              <DropdownMenuItem onClick={() => onHoursChange?.(12)}>Last 12 hours</DropdownMenuItem>
              <DropdownMenuItem onClick={() => onHoursChange?.(24)}>Last 24 hours</DropdownMenuItem>
              <DropdownMenuItem onClick={() => onHoursChange?.(48)}>Last 2 days</DropdownMenuItem>
              <DropdownMenuItem onClick={() => onHoursChange?.(72)}>Last 3 days</DropdownMenuItem>
              <DropdownMenuItem onClick={() => onHoursChange?.(168)}>Last week</DropdownMenuItem>
              <DropdownMenuItem onClick={() => onHoursChange?.(336)}>Last 2 weeks</DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>

        {/* Move existing buttons to the right */}
        {canEdit ? (
          <div className="flex gap-2">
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
        onEditTest={setEditingTest}
        onDeleteTest={canEdit ? deleteTest : async () => {}}
        onRefreshTests={loadAvailableTests} // Add this prop
        loading={loading}
        allTags={allTags}
        onTagsUpdate={onTagsUpdate}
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
        onSearchChange={setSearchFilter}
        availableTests={availableTests}
        onLoadFullData={loadFullDataIfNeeded}
        onLoadProgrammaticScores={loadProgrammaticScoresForRun}
        loadingProgrammaticScores={loadingProgrammaticScores}
        userEmail={userEmail}
        onReverifyRun={handleReverifyRun}
      />
    </div>
  );
});
