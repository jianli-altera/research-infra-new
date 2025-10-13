"use client";

/**
 * Main Benchmark Dashboard Component - Simplified Version
 * Handles benchmark run creation, monitoring, and results display
 */

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Switch } from "@/components/ui/switch";
import { ChevronDown, FolderOpen, Play, Plus } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { BatchImportDialog } from "./BatchImportDialog";
import type {
  BenchmarkRun,
  LongcutBenchmarkRunHttp,
  TestCase,
} from "./benchmark-types";
import { MODAL_API_BASE_URL } from "./benchmark-types";
import { BenchmarkRunsList } from "./BenchmarkRunsList";
import { CreateTestDialog } from "./CreateTestDialog";
import { EditTestDialog } from "./EditTestDialog";
import { NewRunDialog } from "./NewRunDialog";

interface BenchmarkDashboardProps {
  initialTests: TestCase[];
  initialRuns: (BenchmarkRun | LongcutBenchmarkRunHttp)[];
  testsLoading: boolean;
  runsLoading: boolean;
  onTestsUpdate: () => void;
  onRunsUpdate: (hours?: number) => Promise<void>;
  onFetchSpecificRun: (runId: string) => Promise<BenchmarkRun | null>; // Add this
  canEdit?: boolean;
  hoursToFetch?: number;
  onHoursChange?: (hours: number) => void;
  userEmail: string;
  showLongcutRuns: boolean;
  onShowLongcutRunsChange: (value: boolean) => void;
  testsPagination?: {
    currentPage: number;
    hasNext: boolean;
    hasPrev: boolean;
    pageSize: number;
  };
  onTestsPageChange?: (page: number, tags?: string[], search?: string) => void;
  allTags?: string[];
  onTagsUpdate?: () => void;
}

export function BenchmarkDashboard({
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
  testsPagination,
  onTestsPageChange,
  allTags = [],
  onTagsUpdate,
}: BenchmarkDashboardProps) {
  const searchParams = useSearchParams();
  const [runs, setRuns] =
    useState<(BenchmarkRun | LongcutBenchmarkRunHttp)[]>(initialRuns);
  const [loading, setLoading] = useState(false);
  const [selectedRun, setSelectedRun] = useState<string | null>(null);
  const [showNewRunDialog, setShowNewRunDialog] = useState(false);
  const [availableTests, setAvailableTests] =
    useState<TestCase[]>(initialTests);
  const [testsLoading, setTestsLoading] = useState(initialTestsLoading);
  const [showCreateTestDialog, setShowCreateTestDialog] = useState(false);
  const [showBatchImportDialog, setShowBatchImportDialog] = useState(false);

  // Add search state for filtering runs
  const [searchFilter, setSearchFilter] = useState("");

  // Simplified edit state - just track which test is being edited
  const [editingTest, setEditingTest] = useState<TestCase | null>(null);

  // Helper type guard to check if a run is a Shortcut run
  const isShortcutRun = (
    run: BenchmarkRun | LongcutBenchmarkRunHttp,
  ): run is BenchmarkRun => {
    return "run_id" in run && (!("type" in run) || run.type === "shortcut");
  };

  // Calculate real-time metrics from runs data (only for shortcut runs)
  const shortcutRuns = runs.filter(isShortcutRun);
  const metrics = {
    totalRuns: runs.length,
    totalTestCases: shortcutRuns.reduce((sum, run) => sum + run.total_tasks, 0),
    successRate:
      shortcutRuns.length > 0
        ? (
            (shortcutRuns.reduce((sum, run) => sum + run.completed_tasks, 0) /
              shortcutRuns.reduce((sum, run) => sum + run.total_tasks, 0)) *
            100
          ).toFixed(1)
        : "0.0",
    avgRuntime:
      shortcutRuns.length > 0 &&
      shortcutRuns.reduce(
        (sum, run) =>
          sum +
          (run.tasks?.filter((t) => t.status === "completed").length ?? 0),
        0,
      ) > 0
        ? (
            shortcutRuns.reduce(
              (sum, run) =>
                sum +
                (run.tasks
                  ?.filter((t) => t.status === "completed")
                  .reduce((taskSum, task) => taskSum + task.total_time_ms, 0) ??
                  0),
              0,
            ) /
            shortcutRuns.reduce(
              (sum, run) =>
                sum +
                (run.tasks?.filter((t) => t.status === "completed").length ??
                  0),
              0,
            ) /
            1000
          ).toFixed(1)
        : "0.0",
  };

  // Update local state when props change
  useEffect(() => {
    setRuns(initialRuns);
  }, [initialRuns]);

  useEffect(() => {
    setAvailableTests(initialTests);
    setTestsLoading(initialTestsLoading);
  }, [initialTests, initialTestsLoading]);

  /**
   * Auto-refresh benchmark runs every 5 minutes.
   */
  useEffect(() => {
    const interval = setInterval(() => {
      // Just call the parent's update function, don't fetch locally
      onRunsUpdate();
    }, 300000);
    return () => clearInterval(interval);
  }, [onRunsUpdate]);

  // Handle run query parameter from URL
  useEffect(() => {
    const runId = searchParams.get("run");
    if (runId) {
      setSelectedRun(runId);
      // Also set the search filter to help find the run
      setSearchFilter(runId);
    }
  }, [searchParams]);

  // Remove the local fetching logic - just use parent's callback
  const loadBenchmarkRuns = async () => {
    try {
      setLoading(true);
      // Don't fetch here - just trigger parent's fetch
      await onRunsUpdate();
    } catch (error) {
      console.error("Error loading benchmark runs:", error);
    } finally {
      setLoading(false);
    }
  };

  const loadAvailableTests = async () => {
    try {
      setTestsLoading(true);
      // Don't fetch here - just trigger parent's fetch
      await onTestsUpdate();
    } catch (error) {
      console.error("Error loading test cases:", error);
    } finally {
      setTestsLoading(false);
    }
  };

  const handleLongcutTest = async (
    tasks: Record<string, number>,
    vals: Record<string, number>,
    taskType: "name" | "tag",
    prLink: string,
    programmaticOnly: boolean = false,
  ) => {
    setLoading(true);

    try {
      const response = await fetch(`${MODAL_API_BASE_URL}/start-longcut`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          timestamp: new Date(),
          task_type: taskType,
          tasks: tasks,
          vals: vals,
          api_url: prLink || "https://automation.shortcut.ai",
          programmatic_only: programmaticOnly,
        }),
      });

      const data = await response.json();

      console.log(data);
    } catch (error) {
      console.error("Error starting longcut test:", error);
      alert(
        "Failed to complete longcut test: " +
          (error instanceof Error ? error.message : String(error)),
      );
      throw error;
    } finally {
      setLoading(false);
    }
  };

  const handleStartBenchmarkRun = async (
    tests: Record<string, number>,
    targetUrl: string,
    prLink: string,
    model: string,
    numVerificationRuns: number = 1,
    programmaticOnly: boolean = false,
    agentMode?: string,
  ) => {
    setLoading(true);

    try {
      const response = await fetch(`${MODAL_API_BASE_URL}/start-benchmark`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          tests,
          target_url: targetUrl,
          pr_link: prLink,
          model: model,
          num_verification_runs: numVerificationRuns,
          programmatic_only: programmaticOnly,
          agent_mode: agentMode,
        }),
      });

      const data = await response.json();

      if (data.request_id) {
        alert(`Benchmark run started: ${data.request_id}`);
        setShowNewRunDialog(false);
        // Refresh runs after a short delay - use parent's fetch
        setTimeout(() => onRunsUpdate(), 2000);
      } else {
        throw new Error(data.error || "Failed to start benchmark");
      }
    } catch (error) {
      console.error("Error starting benchmark:", error);
      alert("Failed to start benchmark run");
    } finally {
      setLoading(false);
    }
  };

  const handleReverifyRun = async (
    runId: string,
    targetUrl: string = "https://staging.tryshortcut.ai",
  ) => {
    setLoading(true);

    try {
      const response = await fetch(`${MODAL_API_BASE_URL}/start-benchmark`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          existing_run_id: runId,
          target_url: targetUrl, // Use provided URL
          pr_link: "", // Empty for reverification
          model: "claude-sonnet-4-20250514", // Default model
        }),
      });

      const data = await response.json();

      if (data.request_id) {
        alert(`Reverification started: ${data.request_id}`);
        // Refresh runs after a short delay - use parent's fetch
        setTimeout(() => onRunsUpdate(), 2000);
      } else {
        throw new Error(data.error || "Failed to start reverification");
      }
    } catch (error) {
      console.error("Error starting reverification:", error);
      alert("Failed to start reverification");
      throw error; // Re-throw so the UI can handle the error state
    } finally {
      setLoading(false);
    }
  };

  const handleCreateTest = async (
    formData: FormData,
    showAlert: boolean = true,
  ) => {
    setLoading(true);

    try {
      const response = await fetch(`${MODAL_API_BASE_URL}/create-test`, {
        method: "POST",
        body: formData,
      });

      const data = await response.json();

      if (response.ok) {
        if (showAlert) {
          alert(data.message);
        }
        console.log("data", data);
        setShowCreateTestDialog(false);
        // Reload available tests
        loadAvailableTests();
      } else {
        throw new Error(data.error || "Failed to create test");
      }
    } catch (error) {
      console.error("Error creating test:", error);
      alert(
        "Failed to create test: " +
          (error instanceof Error ? error.message : String(error)),
      );
    } finally {
      setLoading(false);
    }
  };

  const deleteTest = async (taskId: string, silent: boolean = false) => {
    if (
      !silent &&
      !confirm(
        `Are you sure you want to delete test "${taskId}"? This cannot be undone.`,
      )
    ) {
      return;
    }

    if (!silent) {
      setLoading(true);
    }

    try {
      const response = await fetch(
        `${MODAL_API_BASE_URL}/delete-test/${taskId}`,
        {
          method: "DELETE",
        },
      );

      const data = await response.json();

      if (response.ok) {
        if (!silent) {
          alert(data.message);
          // Reload available tests
          loadAvailableTests();
        }
      } else {
        throw new Error(data.error || "Failed to delete test");
      }
    } catch (error) {
      console.error("Error deleting test:", error);
      if (!silent) {
        alert(
          "Failed to delete test: " +
            (error instanceof Error ? error.message : String(error)),
        );
      }
      throw error; // Re-throw for batch operations to handle
    } finally {
      if (!silent) {
        setLoading(false);
      }
    }
  };

  // Updated update function for dialog component
  const handleUpdateTest = async (taskId: string, formData: FormData) => {
    setLoading(true);

    try {
      const response = await fetch(
        `${MODAL_API_BASE_URL}/update-test/${taskId}`,
        {
          method: "PUT",
          body: formData,
        },
      );

      const data = await response.json();

      if (response.ok) {
        alert(data.message);
        setEditingTest(null);
        loadAvailableTests();
      } else {
        throw new Error(data.error || "Failed to update test");
      }
    } catch (error) {
      console.error("Error updating test:", error);
      alert(
        "Failed to update test: " +
          (error instanceof Error ? error.message : String(error)),
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Metrics Dashboard */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Total Runs</CardTitle>
            <ChevronDown className="text-muted-foreground h-4 w-4" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{metrics.totalRuns}</div>
            <p className="text-muted-foreground text-xs">
              Benchmark runs loaded
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">
              Total Test Cases
            </CardTitle>
            <ChevronDown className="text-muted-foreground h-4 w-4" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{metrics.totalTestCases}</div>
            <p className="text-muted-foreground text-xs">
              Across all benchmark runs
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Success Rate</CardTitle>
            <ChevronDown className="text-muted-foreground h-4 w-4" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{metrics.successRate}%</div>
            <p className="text-muted-foreground text-xs">
              Overall test success rate
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Avg Runtime</CardTitle>
            <ChevronDown className="text-muted-foreground h-4 w-4" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{metrics.avgRuntime}s</div>
            <p className="text-muted-foreground text-xs">
              Average test execution time
            </p>
          </CardContent>
        </Card>
      </div>

      {/* New Run Section - Add hours selector here */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-4">
          <h2 className="text-2xl font-bold">Benchmark Runs</h2>
          {/* Add hours selector */}
          <div className="flex items-center gap-2">
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" size="sm" className="w-[140px]">
                  Last {hoursToFetch} hours
                  <ChevronDown className="ml-2 h-4 w-4" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent>
                <DropdownMenuItem onClick={() => onHoursChange?.(6)}>
                  Last 6 hours
                </DropdownMenuItem>
                <DropdownMenuItem onClick={() => onHoursChange?.(12)}>
                  Last 12 hours
                </DropdownMenuItem>
                <DropdownMenuItem onClick={() => onHoursChange?.(24)}>
                  Last 24 hours
                </DropdownMenuItem>
                <DropdownMenuItem onClick={() => onHoursChange?.(48)}>
                  Last 2 days
                </DropdownMenuItem>
                <DropdownMenuItem onClick={() => onHoursChange?.(72)}>
                  Last 3 days
                </DropdownMenuItem>
                <DropdownMenuItem onClick={() => onHoursChange?.(168)}>
                  Last week
                </DropdownMenuItem>
                <DropdownMenuItem onClick={() => onHoursChange?.(336)}>
                  Last 2 weeks
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
            {/* Show small loading indicator when fetching */}
            {initialRunsLoading && (
              <div className="h-4 w-4 animate-spin rounded-full border-b-2 border-blue-600"></div>
            )}
          </div>
          {/* Longcut runs toggle */}
          <div className="flex items-center gap-2">
            <Switch
              id="longcut-runs"
              checked={showLongcutRuns}
              onCheckedChange={onShowLongcutRunsChange}
            />
            <label
              htmlFor="longcut-runs"
              className="cursor-pointer text-sm text-gray-600 select-none"
            >
              Longcut Runs
            </label>
          </div>
        </div>

        {/* Move existing buttons to the right */}
        {canEdit ? (
          <div className="flex gap-2">
            <Button
              onClick={() => setShowBatchImportDialog(true)}
              variant="outline"
            >
              <FolderOpen className="mr-2 h-4 w-4" />
              Batch Import
            </Button>
            <Button
              onClick={() => setShowCreateTestDialog(true)}
              variant="outline"
            >
              <Plus className="mr-2 h-4 w-4" />
              Create Test
            </Button>
            <Button
              onClick={() => setShowNewRunDialog(true)}
              className="flex items-center gap-2"
            >
              <Play className="h-4 w-4" />
              New Benchmark Run
            </Button>
          </div>
        ) : (
          <div className="flex items-center gap-2">
            <span className="rounded-md bg-gray-100 px-3 py-2 text-sm text-gray-500">
              View-only access • Only @altera.al users can create tests or run
              benchmarks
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
        currentPage={testsPagination?.currentPage}
        hasNext={testsPagination?.hasNext}
        hasPrev={testsPagination?.hasPrev}
        onPageChange={onTestsPageChange}
        allTags={allTags}
        onTagsUpdate={onTagsUpdate}
      />

      {/* Runs List */}
      <div className="relative">
        {/* Loading overlay - shown on top of existing data, but hidden when dialog is open */}
        {(loading || initialRunsLoading) &&
          runs.length > 0 &&
          !showNewRunDialog && (
            <div className="absolute inset-0 z-10 flex items-start justify-center bg-white/50 pt-8 backdrop-blur-sm">
              <div className="flex items-center gap-3 rounded-lg bg-white px-4 py-3 shadow-lg">
                <div className="h-5 w-5 animate-spin rounded-full border-b-2 border-blue-600"></div>
                <span className="text-sm font-medium text-gray-700">
                  Loading benchmark runs...
                </span>
              </div>
            </div>
          )}

        <BenchmarkRunsList
          runs={runs}
          loading={loading || initialRunsLoading}
          selectedRun={selectedRun}
          onSelectRun={setSelectedRun}
          onRefresh={loadBenchmarkRuns}
          searchFilter={searchFilter}
          onSearchChange={setSearchFilter}
          onFetchSpecificRun={onFetchSpecificRun}
          onReverifyRun={handleReverifyRun} // Add reverify handler
          userEmail={userEmail}
          availableTests={availableTests}
          showLongcutRuns={showLongcutRuns}
        />
      </div>
    </div>
  );
}
