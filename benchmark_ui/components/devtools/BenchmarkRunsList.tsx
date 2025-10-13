"use client";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  ChevronDown,
  ChevronUp,
  ClipboardCheck,
  Download,
  ExternalLink,
  FileJson,
  FileSpreadsheet,
  MoreHorizontal,
  RefreshCw,
  Share2,
  Video,
} from "lucide-react";
import { useState } from "react";
import { fetchAgenticAnalyses } from "./agenticAnalysesUtils";
import { AgenticAnalysisDisplay } from "./AgenticAnalysisDisplay";
import type {
  AgenticAnalysis,
  BenchmarkRun,
  LongcutBenchmarkRunHttp,
  ProgrammaticScore,
  TaskResult,
  TestCase,
} from "./benchmark-types";
import { MODAL_API_BASE_URL } from "./benchmark-types";
import LongcutCard from "./LongcutCard";
import { SimpleGradingForm } from "./SimpleGradingForm";

interface BenchmarkRunsListProps {
  runs: (BenchmarkRun | LongcutBenchmarkRunHttp)[];
  loading: boolean;
  selectedRun: string | null;
  onSelectRun: (runId: string | null) => void;
  onRefresh: () => void;
  searchFilter: string;
  onSearchChange: (value: string) => void;
  onFetchSpecificRun: (runId: string) => Promise<BenchmarkRun | null>;
  onReverifyRun?: (runId: string, targetUrl?: string) => Promise<void>;
  userEmail: string;
  availableTests: TestCase[];
  showLongcutRuns: boolean;
}

// Helper function to calculate average score across all verification runs
const calculateAverageScore = (
  run: BenchmarkRun | LongcutBenchmarkRunHttp,
): { avgScore: number; count: number } | null => {
  let totalScore = 0;
  let scoreCount = 0;

  // Check if it's a BenchmarkRun (has 'tasks' property)
  if ("tasks" in run && run.tasks) {
    // Iterate through all tasks
    for (const task of run.tasks) {
      // Check if task has verification results
      if (task.verification_results && task.verification_results.length > 0) {
        for (const verification of task.verification_results) {
          // Only count if golden_score exists and is a valid number
          if (
            verification.golden_score !== null &&
            verification.golden_score !== undefined &&
            !isNaN(verification.golden_score)
          ) {
            totalScore += verification.golden_score;
            scoreCount++;
          }
        }
      }
    }
  }
  // Check if it's a LongcutBenchmarkRunHttp (has 'task_groups' property)
  else if ("task_groups" in run && run.task_groups) {
    // Iterate through all task groups
    for (const taskGroup of run.task_groups) {
      if (taskGroup.runs) {
        for (const taskRun of taskGroup.runs) {
          if (taskRun.vfs) {
            for (const vf of taskRun.vfs) {
              // Only count if score exists and is a valid number
              if (
                vf.score !== null &&
                vf.score !== undefined &&
                !isNaN(vf.score)
              ) {
                totalScore += vf.score;
                scoreCount++;
              }
            }
          }
        }
      }
    }
  }

  if (scoreCount === 0) {
    return null; // No scores available
  }

  return { avgScore: totalScore / scoreCount, count: scoreCount };
};

// Helper function to extract PR number from GitHub URL
const extractPRNumber = (prLink: string): string | null => {
  try {
    const match = prLink.match(/\/pull\/(\d+)/);
    return match ? match[1] : null;
  } catch {
    return null;
  }
};

// Helper function to parse and format benchmark run ID timestamp
export const formatBenchmarkTimestamp = (runId: string): string | null => {
  try {
    // Parse format: benchmark_YYYYMMDD_HHMMSS_XXXXXXXX
    const match = runId.match(
      /benchmark_(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})/,
    );
    if (!match) return null;

    const [, year, month, day, hour, minute, second] = match;

    // Create UTC date
    const utcDate = new Date(
      Date.UTC(
        parseInt(year),
        parseInt(month) - 1, // Month is 0-indexed
        parseInt(day),
        parseInt(hour),
        parseInt(minute),
        parseInt(second),
      ),
    );

    // Format in local timezone
    return utcDate.toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: true,
      timeZoneName: "short",
    });
  } catch {
    return null;
  }
};

// Add a helper component at the top of the file (before the main component):
const ConsoleErrorsDisplay: React.FC<{
  errors: string[];
  title?: string;
}> = ({ errors, title = "Console Errors" }) => {
  if (!errors || errors.length === 0) return null;

  return (
    <div className="mt-2 rounded border border-orange-200 bg-orange-50 p-2">
      <div className="mb-1 flex items-center">
        <span className="text-xs font-semibold text-orange-800">
          {title} ({errors.length})
        </span>
      </div>
      <div className="max-h-32 space-y-0.5 overflow-y-auto">
        {errors.map((error, idx) => (
          <div
            key={idx}
            className="rounded border border-orange-100 bg-white p-0.5 font-mono text-xs text-orange-700"
          >
            [{idx + 1}] {error}
          </div>
        ))}
      </div>
    </div>
  );
};

// Add this after ConsoleErrorsDisplay component (around line 110):
const ConsoleErrorButton: React.FC<{
  errorCount: number;
  isExpanded: boolean;
  onToggle: () => void;
  size?: "sm" | "xs";
}> = ({ errorCount, isExpanded, onToggle, size = "sm" }) => {
  const sizeClasses =
    size === "xs" ? "px-2 py-0.5 text-xs" : "px-2 py-1 text-xs";

  return (
    <button
      onClick={onToggle}
      className={`${sizeClasses} flex items-center gap-1 rounded bg-orange-100 font-medium text-orange-800 transition-colors hover:bg-orange-200`}
    >
      ⚠️ {errorCount} error{errorCount > 1 ? "s" : ""}
      {isExpanded ? (
        <ChevronUp className={size === "xs" ? "h-2 w-2" : "h-3 w-3"} />
      ) : (
        <ChevronDown className={size === "xs" ? "h-2 w-2" : "h-3 w-3"} />
      )}
    </button>
  );
};

export function BenchmarkRunsList({
  runs,
  loading,
  selectedRun,
  onSelectRun,
  onRefresh,
  searchFilter,
  onSearchChange,
  onFetchSpecificRun,
  onReverifyRun,
  userEmail,
  availableTests,
  showLongcutRuns,
}: BenchmarkRunsListProps) {
  // Track which tasks have expanded console errors
  const [expandedConsoleErrors, setExpandedConsoleErrors] = useState<
    Set<string>
  >(new Set());
  // Track programmatic scores for runs
  const [programmaticScores, setProgrammaticScores] = useState<
    Map<string, ProgrammaticScore[]>
  >(new Map());
  // Track agentic analyses for runs
  const [agenticAnalyses, setAgenticAnalyses] = useState<
    Map<string, AgenticAnalysis[]>
  >(new Map());

  // ADD: Track which tasks have expanded verification results
  const [expandedVerifications, setExpandedVerifications] = useState<
    Set<string>
  >(new Set());

  // Track which tasks have expanded programmatic scores
  const [expandedProgrammaticScores, setExpandedProgrammaticScores] = useState<
    Set<string>
  >(new Set());

  // Add a new state tracker at the top with the other state (around line 99):
  const [
    expandedVerificationConsoleErrors,
    setExpandedVerificationConsoleErrors,
  ] = useState<Set<string>>(new Set());

  // Add task search state
  const [taskSearchFilter, setTaskSearchFilter] = useState("");

  // Add state to store fetched run details
  const [runDetails, setRunDetails] = useState<Map<string, BenchmarkRun>>(
    new Map(),
  );
  const [loadingDetails, setLoadingDetails] = useState<Set<string>>(new Set());
  const [fetchingRun, setFetchingRun] = useState(false);
  const [reverifyingRuns, setReverifyingRuns] = useState<Set<string>>(
    new Set(),
  );
  const [showReverifyDialog, setShowReverifyDialog] = useState(false);
  const [selectedRunForReverify, setSelectedRunForReverify] = useState<
    string | null
  >(null);
  const [reverifyUrl, setReverifyUrl] = useState(
    "https://staging.tryshortcut.ai",
  );

  // Add state for grading
  const [selectedGradeTask, setSelectedGradeTask] = useState<string | null>(
    null,
  );

  // Add state for tracking graded tasks
  const [loadingGrading, setLoadingGrading] = useState(false);

  // Add state to store actual grading data
  const [gradingData, setGradingData] = useState<Map<string, any>>(new Map());

  // Add new state for grading counts (around line 260)
  const [gradingCounts, setGradingCounts] = useState<
    Record<string, { count: number; testers: string[] }>
  >({});

  // Add state for tracking CSV downloads
  const [downloadingCsv, setDownloadingCsv] = useState<Set<string>>(new Set());

  // Handler for CSV download
  const handleDownloadCsv = async (runId: string) => {
    setDownloadingCsv((prev) => new Set(prev).add(runId));

    try {
      const url = `${MODAL_API_BASE_URL}/runs/${runId}/task-details-csv?api_url=${encodeURIComponent(MODAL_API_BASE_URL)}`;
      const response = await fetch(url);

      if (!response.ok) {
        throw new Error("Failed to download CSV");
      }

      const blob = await response.blob();
      const downloadUrl = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = downloadUrl;
      a.download = `benchmark_${runId}_details.csv`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      window.URL.revokeObjectURL(downloadUrl);
    } catch (error) {
      console.error("Error downloading CSV:", error);
      alert("Failed to download CSV. Please try again.");
    } finally {
      setDownloadingCsv((prev) => {
        const newSet = new Set(prev);
        newSet.delete(runId);
        return newSet;
      });
    }
  };

  const toggleConsoleErrors = (taskId: string) => {
    setExpandedConsoleErrors((prev) => {
      const newSet = new Set(prev);
      if (newSet.has(taskId)) {
        newSet.delete(taskId);
      } else {
        newSet.add(taskId);
      }
      return newSet;
    });
  };

  // ADD: Toggle function for verifications
  const toggleVerifications = (taskId: string) => {
    setExpandedVerifications((prev) => {
      const newSet = new Set(prev);
      if (newSet.has(taskId)) {
        newSet.delete(taskId);
      } else {
        newSet.add(taskId);
      }
      return newSet;
    });
  };

  // Toggle function for programmatic scores
  const toggleProgrammaticScores = (taskId: string) => {
    setExpandedProgrammaticScores((prev) => {
      const newSet = new Set(prev);
      if (newSet.has(taskId)) {
        newSet.delete(taskId);
      } else {
        newSet.add(taskId);
      }
      return newSet;
    });
  };

  // Add toggle function (around line 127):
  const toggleVerificationConsoleErrors = (
    taskId: string,
    verificationNumber: number,
  ) => {
    const key = `${taskId}-${verificationNumber}`;
    setExpandedVerificationConsoleErrors((prev) => {
      const newSet = new Set(prev);
      if (newSet.has(key)) {
        newSet.delete(key);
      } else {
        newSet.add(key);
      }
      return newSet;
    });
  };

  // Function to fetch run details
  const fetchRunDetails = async (runId: string) => {
    // Check if we already have the details
    if (runDetails.has(runId)) {
      return;
    }

    // Mark as loading
    setLoadingDetails((prev) => new Set(prev).add(runId));

    try {
      const response = await fetch(
        `${MODAL_API_BASE_URL}/runs/${runId}?bypass_cache=false`,
      );
      if (response.ok) {
        const data: BenchmarkRun = await response.json();
        setRunDetails((prev) => new Map(prev).set(runId, data));
      } else {
        console.error(`Failed to fetch details for run ${runId}`);
      }
    } catch (error) {
      console.error(`Error fetching details for run ${runId}:`, error);
    } finally {
      setLoadingDetails((prev) => {
        const newSet = new Set(prev);
        newSet.delete(runId);
        return newSet;
      });
    }
  };

  const fetchBenchmarkGradings = async (benchmarkId: string) => {
    try {
      const response = await fetch(
        `/api/benchmark/grading?benchmark_id=${benchmarkId}`,
      );
      if (response.ok) {
        const data = await response.json();
        setGradingCounts(data.gradings || {});
      }
    } catch (error) {
      console.error("Error fetching benchmark gradings:", error);
    }
  };

  // Modify handleViewDetails to fetch gradings when expanding (around line 332)
  const handleViewDetails = async (
    run: BenchmarkRun | LongcutBenchmarkRunHttp,
  ) => {
    if (!isShortcutRun(run)) {
      return;
    }

    if (selectedRun === run.run_id) {
      // Collapsing - just update selection
      onSelectRun(null);
      setGradingCounts({}); // Clear grading counts when collapsing
    } else {
      // Expanding - fetch details AND gradings
      onSelectRun(run.run_id);

      // Fetch run details
      await fetchRunDetails(run.run_id);

      // Fetch all gradings for this benchmark
      await fetchBenchmarkGradings(run.run_id);

      // Fetch programmatic scores for this benchmark
      await fetchProgrammaticScores(run.run_id);

      // Fetch agentic analyses for this benchmark
      const analyses = await fetchAgenticAnalyses(run.run_id);
      if (analyses.length > 0) {
        setAgenticAnalyses((prev) => new Map(prev).set(run.run_id, analyses));
      }
    }
  };

  // Enhanced search handler - just add an alert for failed fetches
  const handleSearchChange = async (value: string) => {
    onSearchChange(value);

    // If the search looks like a full run ID and it's not in the current list
    if (
      value.startsWith("benchmark_") &&
      value.length > 20 && // Reasonable length for a run ID
      onFetchSpecificRun &&
      !runs.find((r) => {
        if (isShortcutRun(r)) {
          return r.run_id === value;
        } else if (isLongcutRun(r)) {
          return r.benchmark_id === value;
        }
        return false;
      })
    ) {
      setFetchingRun(true);
      try {
        const fetchedRun = await onFetchSpecificRun(value);
        if (fetchedRun) {
          // Auto-select the fetched run
          onSelectRun(fetchedRun.run_id);
        } else {
          // Just add this alert
          alert(`Run "${value}" not found`);
        }
      } finally {
        setFetchingRun(false);
      }
    }
  };

  // Reverify handler - show dialog to get URL
  const handleReverifyRun = (runId: string) => {
    if (!onReverifyRun) return;

    setSelectedRunForReverify(runId);
    setShowReverifyDialog(true);
  };

  // Execute reverify with specified URL
  const executeReverify = async () => {
    if (!onReverifyRun || !selectedRunForReverify) return;

    setReverifyingRuns((prev) => new Set(prev).add(selectedRunForReverify));

    try {
      await onReverifyRun(selectedRunForReverify, reverifyUrl);
      // Refresh runs list to show the new reverify run
      onRefresh();
      setShowReverifyDialog(false);
      setSelectedRunForReverify(null);
    } catch (error) {
      console.error("Error reverifying run:", error);
      alert("Failed to start reverification. Please try again.");
    } finally {
      setReverifyingRuns((prev) => {
        const newSet = new Set(prev);
        if (selectedRunForReverify) {
          newSet.delete(selectedRunForReverify);
        }
        return newSet;
      });
    }
  };

  // Function to fetch programmatic scores for a run
  const fetchProgrammaticScores = async (runId: string) => {
    try {
      const response = await fetch(
        `${MODAL_API_BASE_URL}/runs/${runId}/programmatic-scores`,
      );
      if (response.ok) {
        const data = await response.json();
        console.log("Programmatic scores fetched:", data);
        if (data.programmatic_scores && data.programmatic_scores.length > 0) {
          setProgrammaticScores((prev) =>
            new Map(prev).set(runId, data.programmatic_scores),
          );
        }
      }
    } catch (error) {
      console.error("Error fetching programmatic scores:", error);
    }
  };

  // Function to check if task is graded
  const checkExistingGrading = async (
    task: TaskResult,
    run: BenchmarkRun,
  ): Promise<any> => {
    const parts = task.task_id.split("_run_");
    const baseTaskId = parts[0];
    const runNumber = parts[1] ? parseInt(parts[1]) : 1;

    try {
      const params = new URLSearchParams({
        benchmark_id: run.run_id,
        task_id: baseTaskId,
        run_number: runNumber.toString(),
        tester_name: userEmail,
      });

      const response = await fetch(`/api/benchmark/grading?${params}`);
      const data = await response.json();

      if (data.exists && data.grading) {
        return data.grading;
      }
      return null;
    } catch (error) {
      console.error("Error checking existing grading:", error);
      return null;
    }
  };

  // Update the Grade button click handler
  const handleGradeClick = async (task: TaskResult, run: BenchmarkRun) => {
    console.log("Grade Task clicked", task.task_id);
    setLoadingGrading(true);

    // Refresh grading counts to get latest data
    await fetchBenchmarkGradings(run.run_id);

    const existingGrading = await checkExistingGrading(task, run);

    // Store the actual grading data
    if (existingGrading) {
      setGradingData((prev) =>
        new Map(prev).set(task.task_id, existingGrading),
      );
    }

    setLoadingGrading(false);
    setSelectedGradeTask(task.task_id);
  };

  // Helper type guard to check if a run is a Shortcut run (including external benchmarks)
  const isShortcutRun = (
    run: BenchmarkRun | LongcutBenchmarkRunHttp,
  ): run is BenchmarkRun => {
    // Check for explicit type (shortcut or external) or presence of run_id without benchmark_id
    const result =
      ("type" in run && (run.type === "shortcut" || run.type === "external")) ||
      ("run_id" in run && !("benchmark_id" in run));

    return result;
  };

  // Helper type guard to check if a run is a Longcut run
  const isLongcutRun = (
    run: BenchmarkRun | LongcutBenchmarkRunHttp,
  ): run is LongcutBenchmarkRunHttp => {
    // Check for explicit type or presence of benchmark_id (longcut specific field)
    // Exclude external benchmarks which have type === 'external'
    const result =
      ("type" in run && run.type === "longcut") ||
      ("benchmark_id" in run && !("type" in run && run.type === "external"));

    return result;
  };

  // Filter runs based on search and run type
  const filteredRuns = runs.filter((run) => {
    // First filter by run type: show only selected type
    const typeMatches = showLongcutRuns
      ? isLongcutRun(run)
      : isShortcutRun(run);
    if (!typeMatches) return false;

    // Then apply search filter if present
    if (!searchFilter) return true;

    if (isShortcutRun(run)) {
      return run.run_id.toLowerCase().includes(searchFilter.toLowerCase());
    } else if (isLongcutRun(run)) {
      return run.benchmark_id
        .toLowerCase()
        .includes(searchFilter.toLowerCase());
    }
    return false;
  });

  // In the component, create the submission handler:
  const handleGradeSubmit = async (
    task: TaskResult,
    run: BenchmarkRun | LongcutBenchmarkRunHttp,
    formData: any,
  ) => {
    // Split the task_id to get base task name and run number
    // Format: LBO_120min_run_1
    if (isShortcutRun(run)) {
      const parts = task.task_id.split("_run_");
      const baseTaskId = parts[0]; // LBO_120min
      const runNumber = parts[1] ? parseInt(parts[1]) : 1; // 1

      // Find the test case using the BASE task_id to get tags
      const testCase = availableTests.find((t) => t.task_id === baseTaskId);

      // Combine all data
      const gradingData = {
        // From context
        environment: run.target_url || "", // Just use the URL directly
        tester_name: userEmail,
        benchmark_id: run.run_id,
        task_id: testCase?.task_id,
        run_number: runNumber, // Use the extracted run number
        tags: testCase?.tags || [],

        // From form (convert strings to numbers)
        tabs_graded: parseInt(formData.tabs_graded),
        accuracy_completeness_score: parseInt(
          formData.accuracy_completeness_score,
        ),
        accuracy_cell_contents_score: parseInt(
          formData.accuracy_cell_contents_score,
        ),
        accuracy_cell_placement_score: parseInt(
          formData.accuracy_cell_placement_score,
        ),
        accuracy_comments: formData.accuracy_comments || "",
        format_column_widths_score: parseInt(
          formData.format_column_widths_score,
        ),
        format_alignment_score: parseInt(formData.format_alignment_score),
        format_decimal_places_score: parseInt(
          formData.format_decimal_places_score,
        ),
        format_colors_score: parseInt(formData.format_colors_score),
        format_negative_numbers_score: parseInt(
          formData.format_negative_numbers_score,
        ),
        format_thousands_separator_score: parseInt(
          formData.format_thousands_separator_score,
        ),
        format_comments: formData.format_comments || "",
      };
      console.log("Grading data:", gradingData);

      try {
        const response = await fetch("/api/benchmark/grading", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(gradingData),
        });

        if (response.ok) {
          alert("Grading saved successfully!");
          setSelectedGradeTask(null);

          // Refresh grading counts to show updated UI
          await fetchBenchmarkGradings(run.run_id);
        } else {
          const error = await response.json();
          alert(`Failed to save: ${error.message}`);
        }
      } catch (error) {
        alert("Failed to save grading");
        console.error(error);
      }
    } else {
      alert("Longcut runs should not be graded here");
      console.log("Longcut runs should not be graded here");
    }
  };

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between">
          <CardTitle>Benchmark Runs</CardTitle>
          <div className="flex items-center gap-2">
            <div className="relative">
              <Input
                type="text"
                placeholder={
                  fetchingRun
                    ? "Fetching run..."
                    : "Search by ID or paste full run ID..."
                }
                value={searchFilter}
                onChange={(e) => handleSearchChange(e.target.value)}
                className="w-64"
                disabled={fetchingRun}
              />
              {fetchingRun && (
                <div className="absolute top-1/2 right-2 -translate-y-1/2">
                  <RefreshCw className="h-4 w-4 animate-spin text-gray-500" />
                </div>
              )}
            </div>
            <Button variant="outline" size="sm" asChild>
              <a
                href={`https://modal.com/apps/shortcut/staging/deployed/shortcut-runner`}
                target="_blank"
                rel="noopener noreferrer"
              >
                <ExternalLink className="mr-2 h-4 w-4" />
                Modal App
              </a>
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={onRefresh}
              disabled={loading}
            >
              <RefreshCw
                className={`mr-2 h-4 w-4 ${loading ? "animate-spin" : ""}`}
              />
              Refresh
            </Button>
          </div>
        </div>
        {/* Add error message display */}
        {/* Removed fetchError as it's no longer used */}
      </CardHeader>

      <CardContent>
        {runs.length === 0 && loading ? (
          <div className="py-8 text-center">
            <RefreshCw className="mx-auto mb-3 h-8 w-8 animate-spin text-gray-400" />
            <p className="text-gray-500">Loading benchmark runs...</p>
          </div>
        ) : filteredRuns.length === 0 ? (
          <div className="py-8 text-center text-gray-500">
            {searchFilter
              ? `No benchmark runs matching "${searchFilter}"`
              : "No benchmark runs yet. Start your first run!"}
          </div>
        ) : (
          <div className="space-y-3">
            {filteredRuns.map((run) => {
              // Check if this is a Longcut run
              if (isLongcutRun(run)) {
                return (
                  <LongcutCard
                    run={run}
                    key={run.benchmark_id}
                    availableTests={availableTests}
                    existingGradingData={gradingData}
                    onGradeSubmit={async (taskId, runId, formData) => {
                      // Submit grading data for Longcut runs
                      try {
                        const response = await fetch("/api/benchmark/grading", {
                          method: "POST",
                          headers: { "Content-Type": "application/json" },
                          body: JSON.stringify(formData),
                        });

                        if (response.ok) {
                          alert("Grading saved successfully!");
                          // Optionally refresh grading data
                        } else {
                          const error = await response.json();
                          alert(`Failed to save: ${error.message}`);
                        }
                      } catch (error) {
                        alert("Failed to save grading");
                        console.error(error);
                      }
                    }}
                  />
                );
              }

              // Existing Shortcut run rendering
              const shortcutRun = run as BenchmarkRun;
              // Get the full run data with tasks if we've fetched it
              const fullRun = runDetails.get(shortcutRun.run_id) || shortcutRun;
              const isLoadingDetails = loadingDetails.has(shortcutRun.run_id);

              // Filter tasks for this run if it's expanded
              const filteredTasks =
                selectedRun === shortcutRun.run_id && taskSearchFilter
                  ? (fullRun.tasks?.filter((task) =>
                      task.task_id
                        .toLowerCase()
                        .includes(taskSearchFilter.toLowerCase()),
                    ) ?? [])
                  : (fullRun.tasks ?? []);

              const tasksToDisplay = filteredTasks;

              return (
                <div key={shortcutRun.run_id} className="rounded-lg border">
                  <div className="relative p-4">
                    <div className="flex items-start justify-between">
                      <div className="space-y-2">
                        <div className="flex items-center space-x-3">
                          <div className="flex flex-col">
                            <span className="rounded bg-gray-100 px-2 py-1 font-mono text-sm">
                              {shortcutRun.run_id}
                            </span>
                          </div>
                          {shortcutRun.target_url &&
                            shortcutRun.target_url.trim() && (
                              <a
                                href={shortcutRun.target_url.trim()}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="flex items-center gap-1 text-sm text-gray-600 hover:text-gray-800 hover:underline"
                              >
                                <ExternalLink className="h-3 w-3" />
                                {(() => {
                                  try {
                                    return new URL(
                                      shortcutRun.target_url.trim(),
                                    ).hostname;
                                  } catch {
                                    return shortcutRun.target_url.trim();
                                  }
                                })()}
                              </a>
                            )}
                          {shortcutRun.pr_link && (
                            <a
                              href={shortcutRun.pr_link}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="flex items-center gap-1 text-sm text-blue-600 hover:underline"
                            >
                              <ExternalLink className="h-3 w-3" />
                              PR{" "}
                              {extractPRNumber(shortcutRun.pr_link)
                                ? `#${extractPRNumber(shortcutRun.pr_link)}`
                                : ""}
                            </a>
                          )}
                          <span
                            className={`inline-flex items-center rounded-full px-2 py-1 text-xs font-medium ${
                              shortcutRun.running_tasks > 0
                                ? "bg-blue-100 text-blue-800"
                                : shortcutRun.verifying_tasks &&
                                    shortcutRun.verifying_tasks > 0
                                  ? "bg-purple-100 text-purple-800"
                                  : shortcutRun.failed_tasks === 0
                                    ? "bg-green-100 text-green-800"
                                    : "bg-yellow-100 text-yellow-800"
                            }`}
                          >
                            {shortcutRun.running_tasks > 0 ? (
                              <>
                                <RefreshCw className="mr-1 h-3 w-3 animate-spin" />
                                {shortcutRun.running_tasks} Running
                              </>
                            ) : shortcutRun.verifying_tasks &&
                              shortcutRun.verifying_tasks > 0 ? (
                              <>
                                <RefreshCw className="mr-1 h-3 w-3 animate-spin" />
                                {shortcutRun.verifying_tasks} Verifying
                              </>
                            ) : (
                              `${shortcutRun.completed_tasks}/${shortcutRun.total_tasks} Completed`
                            )}
                          </span>
                        </div>

                        <div className="flex items-center space-x-4 text-sm text-gray-600">
                          <span>Tests: {shortcutRun.total_tasks}</span>
                          <span className="text-green-600">
                            Completed: {shortcutRun.completed_tasks}
                          </span>
                          {shortcutRun.failed_tasks > 0 && (
                            <span className="text-red-600">
                              Failed: {shortcutRun.failed_tasks}
                            </span>
                          )}
                          {shortcutRun.running_tasks > 0 && (
                            <span className="text-blue-600">
                              Running: {shortcutRun.running_tasks}
                            </span>
                          )}
                          {shortcutRun.verifying_tasks !== undefined &&
                            shortcutRun.verifying_tasks > 0 && (
                              <span className="text-purple-600">
                                Verifying: {shortcutRun.verifying_tasks}
                              </span>
                            )}
                        </div>
                      </div>

                      <div className="flex gap-2">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => handleViewDetails(shortcutRun)}
                          disabled={isLoadingDetails}
                        >
                          {isLoadingDetails ? (
                            <>
                              <RefreshCw className="mr-1 h-3 w-3 animate-spin" />
                              Loading...
                            </>
                          ) : selectedRun === shortcutRun.run_id ? (
                            "Hide Details"
                          ) : (
                            "View Details"
                          )}
                        </Button>

                        {/* Download CSV Report button */}
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => handleDownloadCsv(shortcutRun.run_id)}
                          disabled={downloadingCsv.has(shortcutRun.run_id)}
                        >
                          {downloadingCsv.has(shortcutRun.run_id) ? (
                            <>
                              <RefreshCw className="mr-1 h-3 w-3 animate-spin" />
                              Downloading...
                            </>
                          ) : (
                            <>
                              <Download className="mr-1 h-3 w-3" />
                              Download CSV
                            </>
                          )}
                        </Button>

                        {/* Reverify button - only show for completed runs */}
                        {onReverifyRun &&
                          shortcutRun.running_tasks === 0 &&
                          shortcutRun.verifying_tasks === 0 && (
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() =>
                                handleReverifyRun(shortcutRun.run_id)
                              }
                              disabled={reverifyingRuns.has(shortcutRun.run_id)}
                            >
                              {reverifyingRuns.has(shortcutRun.run_id) ? (
                                <>
                                  <RefreshCw className="mr-1 h-3 w-3 animate-spin" />
                                  Reverifying...
                                </>
                              ) : (
                                "Reverify"
                              )}
                            </Button>
                          )}
                      </div>
                    </div>

                    {/* Add timestamp at bottom right */}
                    {formatBenchmarkTimestamp(shortcutRun.run_id) && (
                      <div className="absolute right-4 bottom-4 text-xs text-gray-500">
                        {formatBenchmarkTimestamp(shortcutRun.run_id)}
                      </div>
                    )}
                  </div>

                  {/* Expanded test details */}
                  {selectedRun === shortcutRun.run_id && (
                    <div className="border-t bg-gray-50 p-4">
                      {isLoadingDetails ? (
                        <div className="py-8 text-center">
                          <RefreshCw className="mx-auto mb-2 h-6 w-6 animate-spin text-gray-400" />
                          <p className="text-sm text-gray-500">
                            Loading task details...
                          </p>
                        </div>
                      ) : !fullRun.tasks ? (
                        <div className="py-4 text-center text-gray-500">
                          <p className="text-sm">
                            Failed to load task details. Please try again.
                          </p>
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => fetchRunDetails(shortcutRun.run_id)}
                            className="mt-2"
                          >
                            Retry
                          </Button>
                        </div>
                      ) : (
                        <>
                          <div className="mb-3 flex items-center justify-between">
                            <div className="flex flex-row items-center gap-4">
                              <h4 className="text-sm font-medium">
                                Test Results
                              </h4>
                              {(() => {
                                const scoreData =
                                  calculateAverageScore(fullRun);
                                if (!scoreData) return null;

                                const { avgScore, count } = scoreData;
                                return (
                                  <span
                                    className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                                      avgScore >= 8
                                        ? "bg-green-100 text-green-800"
                                        : avgScore >= 5
                                          ? "bg-yellow-100 text-yellow-800"
                                          : "bg-red-100 text-red-800"
                                    }`}
                                  >
                                    Average: {avgScore.toFixed(2)} ({count}{" "}
                                    vals)
                                  </span>
                                );
                              })()}
                            </div>
                            {/* Add task search input */}
                            <Input
                              type="text"
                              placeholder="Search tasks by ID..."
                              value={taskSearchFilter}
                              onChange={(e) =>
                                setTaskSearchFilter(e.target.value)
                              }
                              className="w-64"
                            />
                          </div>

                          <div className="space-y-2">
                            {tasksToDisplay.length === 0 ? (
                              <div className="py-4 text-center text-gray-500">
                                {taskSearchFilter
                                  ? `No tasks matching "${taskSearchFilter}"`
                                  : "No tasks found"}
                              </div>
                            ) : (
                              tasksToDisplay.map((task) => (
                                <div
                                  key={task.task_id}
                                  className="flex flex-col rounded border bg-white p-3"
                                >
                                  <div className="flex items-center justify-between">
                                    <div className="flex items-center space-x-4">
                                      <span className="font-mono text-sm">
                                        {task.task_id}
                                      </span>
                                      <span
                                        className={`rounded px-2 py-1 text-xs ${
                                          task.status === "running"
                                            ? "flex items-center bg-blue-100 text-blue-800"
                                            : task.status === "verifying"
                                              ? "flex items-center bg-purple-100 text-purple-800"
                                              : task.success
                                                ? "bg-green-100 text-green-800"
                                                : "bg-red-100 text-red-800"
                                        }`}
                                      >
                                        {task.status === "running" ? (
                                          <>
                                            <RefreshCw className="mr-1 h-3 w-3 animate-spin" />
                                            Running
                                          </>
                                        ) : task.status === "verifying" ? (
                                          <>
                                            <RefreshCw className="mr-1 h-3 w-3 animate-spin" />
                                            Verifying
                                          </>
                                        ) : task.success ? (
                                          "Success"
                                        ) : (
                                          "Failed"
                                        )}
                                      </span>
                                      <span className="text-sm text-gray-600">
                                        {task.status === "running"
                                          ? "In progress..."
                                          : `${(task.total_time_ms / 1000).toFixed(1)}s`}
                                      </span>

                                      {/* Programmatic Score indicator (if available) */}
                                      {(() => {
                                        const runScores =
                                          programmaticScores.get(
                                            fullRun.run_id,
                                          );
                                        const taskScores = runScores?.filter(
                                          (s) =>
                                            s.task_id === task.task_id ||
                                            s.original_task_id ===
                                              task.task_id.split("_run_")[0],
                                        );

                                        if (
                                          taskScores &&
                                          taskScores.length > 0
                                        ) {
                                          const avgProgScore =
                                            taskScores.reduce(
                                              (sum, s) => sum + s.score,
                                              0,
                                            ) / taskScores.length;
                                          return (
                                            <button
                                              onClick={() =>
                                                toggleProgrammaticScores(
                                                  task.task_id,
                                                )
                                              }
                                              className={`flex items-center gap-1 rounded px-2 py-1 text-xs font-medium transition-opacity hover:opacity-80 ${
                                                avgProgScore >= 8
                                                  ? "bg-blue-100 text-blue-800"
                                                  : avgProgScore >= 5
                                                    ? "bg-indigo-100 text-indigo-800"
                                                    : "bg-purple-100 text-purple-800"
                                              }`}
                                            >
                                              P: {avgProgScore.toFixed(1)}/10
                                              {expandedProgrammaticScores.has(
                                                task.task_id,
                                              ) ? (
                                                <ChevronUp className="h-3 w-3" />
                                              ) : (
                                                <ChevronDown className="h-3 w-3" />
                                              )}
                                            </button>
                                          );
                                        }
                                        return null;
                                      })()}

                                      {/* Verification results indicator - clickable - hide if task has programmatic scores */}
                                      {(() => {
                                        // Check if this task has programmatic scores
                                        const runScores =
                                          programmaticScores.get(
                                            fullRun.run_id,
                                          );
                                        const taskScores = runScores?.filter(
                                          (s) =>
                                            s.task_id === task.task_id ||
                                            s.original_task_id ===
                                              task.task_id.split("_run_")[0],
                                        );
                                        const hasProgrammaticScores =
                                          taskScores && taskScores.length > 0;

                                        // Only show agent verification if there are verification results and NO programmatic scores
                                        if (
                                          task.verification_results?.some(
                                            (v) => v.success !== null,
                                          ) &&
                                          !hasProgrammaticScores
                                        ) {
                                          return (
                                            <button
                                              onClick={() =>
                                                toggleVerifications(
                                                  task.task_id,
                                                )
                                              }
                                              className={`flex items-center gap-1 rounded px-2 py-1 text-xs font-medium transition-opacity hover:opacity-80 ${(() => {
                                                // Calculate color based on available results
                                                if (
                                                  !task.verification_results ||
                                                  task.verification_results
                                                    .length === 0
                                                ) {
                                                  return "bg-gray-100 text-gray-800"; // No results yet
                                                }
                                                const avgScore =
                                                  task.verification_results.reduce(
                                                    (sum, v) =>
                                                      sum +
                                                      (v.golden_score || 0),
                                                    0,
                                                  ) /
                                                  task.verification_results
                                                    .length;
                                                return avgScore >= 8
                                                  ? "bg-green-100 text-green-800"
                                                  : avgScore >= 5
                                                    ? "bg-yellow-100 text-yellow-800"
                                                    : "bg-red-100 text-red-800";
                                              })()}`}
                                            >
                                              ✓{" "}
                                              {task.verification_results
                                                ?.length || 0}
                                              /{task.num_verification_runs}{" "}
                                              Vals, Average{" "}
                                              {task.verification_results?.reduce(
                                                (sum, v) =>
                                                  sum + (v.golden_score || 0),
                                                0,
                                              ) /
                                                task.verification_results
                                                  ?.length || 0}
                                              {expandedVerifications.has(
                                                task.task_id,
                                              ) ? (
                                                <ChevronUp className="h-3 w-3" />
                                              ) : (
                                                <ChevronDown className="h-3 w-3" />
                                              )}
                                            </button>
                                          );
                                        }
                                        return null;
                                      })()}

                                      {/* Console errors indicator - clickable */}
                                      {task.console_errors &&
                                        task.console_errors.length > 0 && (
                                          <ConsoleErrorButton
                                            errorCount={
                                              task.console_errors.length
                                            }
                                            isExpanded={expandedConsoleErrors.has(
                                              task.task_id,
                                            )}
                                            onToggle={() =>
                                              toggleConsoleErrors(task.task_id)
                                            }
                                          />
                                        )}

                                      {task.error && (
                                        <span
                                          className="max-w-xs truncate text-sm text-red-600"
                                          title={task.error}
                                        >
                                          Error: {task.error}
                                        </span>
                                      )}
                                    </div>

                                    <div className="flex gap-2">
                                      {/* Share Link button - now as main button */}
                                      {task.share_link && (
                                        <Button
                                          variant="outline"
                                          size="sm"
                                          asChild
                                        >
                                          <a
                                            href={task.share_link}
                                            target="_blank"
                                            rel="noopener noreferrer"
                                          >
                                            <Share2 className="mr-1 h-3 w-3" />
                                            Share Link
                                          </a>
                                        </Button>
                                      )}

                                      {/* Grade Task button - updated with grading count */}
                                      {task.status === "completed" &&
                                        (() => {
                                          // Parse the task_id to get base task and run number
                                          const parts =
                                            task.task_id.split("_run_");
                                          const baseTaskId = parts[0];
                                          const runNumber = parts[1]
                                            ? parseInt(parts[1])
                                            : 1;
                                          const gradingKey = `${baseTaskId}_${runNumber}`;
                                          const gradingInfo =
                                            gradingCounts[gradingKey];

                                          const hasGradings =
                                            gradingInfo &&
                                            gradingInfo.count > 0;
                                          const gradingCount =
                                            gradingInfo?.count || 0;

                                          return (
                                            <Button
                                              variant={
                                                hasGradings
                                                  ? "outline"
                                                  : "default"
                                              }
                                              size="sm"
                                              onClick={() =>
                                                handleGradeClick(task, fullRun)
                                              }
                                              disabled={loadingGrading}
                                              className={
                                                hasGradings
                                                  ? "border-gray-400 text-gray-600"
                                                  : ""
                                              }
                                            >
                                              <ClipboardCheck className="mr-1 h-3 w-3" />
                                              {loadingGrading
                                                ? "Loading..."
                                                : hasGradings
                                                  ? `Grade Task (${gradingCount})`
                                                  : "Grade Task"}
                                            </Button>
                                          );
                                        })()}

                                      {/* Dropdown for other actions */}
                                      {(task.modal_url ||
                                        task.output_file ||
                                        task.video_file ||
                                        task.result_json_path) && (
                                        <DropdownMenu>
                                          <DropdownMenuTrigger asChild>
                                            <Button variant="outline" size="sm">
                                              <MoreHorizontal className="h-4 w-4" />
                                            </Button>
                                          </DropdownMenuTrigger>
                                          <DropdownMenuContent align="end">
                                            {/* Modal Logs - moved to dropdown */}
                                            {task.modal_url && (
                                              <DropdownMenuItem asChild>
                                                <a
                                                  href={task.modal_url}
                                                  target="_blank"
                                                  rel="noopener noreferrer"
                                                  className="flex items-center"
                                                >
                                                  <ExternalLink className="mr-2 h-4 w-4" />
                                                  Modal Logs
                                                </a>
                                              </DropdownMenuItem>
                                            )}

                                            {task.output_file && (
                                              <DropdownMenuItem asChild>
                                                <a
                                                  href={`${MODAL_API_BASE_URL}/files${task.output_file.replace("/data/", "/")}`}
                                                  target="_blank"
                                                  rel="noopener noreferrer"
                                                  className="flex items-center"
                                                >
                                                  <FileSpreadsheet className="mr-2 h-4 w-4" />
                                                  Excel File
                                                </a>
                                              </DropdownMenuItem>
                                            )}

                                            {task.video_file && (
                                              <DropdownMenuItem asChild>
                                                <a
                                                  href={`${MODAL_API_BASE_URL}/files${task.video_file.replace("/data/", "/")}`}
                                                  target="_blank"
                                                  rel="noopener noreferrer"
                                                  className="flex items-center"
                                                >
                                                  <Video className="mr-2 h-4 w-4" />
                                                  Video Recording
                                                </a>
                                              </DropdownMenuItem>
                                            )}

                                            {task.result_json_path && (
                                              <DropdownMenuItem asChild>
                                                <a
                                                  href={`${MODAL_API_BASE_URL}/files${task.result_json_path.replace("/data/", "/")}`}
                                                  target="_blank"
                                                  rel="noopener noreferrer"
                                                  className="flex items-center"
                                                >
                                                  <FileJson className="mr-2 h-4 w-4" />
                                                  Result JSON
                                                </a>
                                              </DropdownMenuItem>
                                            )}
                                          </DropdownMenuContent>
                                        </DropdownMenu>
                                      )}
                                    </div>
                                  </div>

                                  {/* Console Errors Section - Now collapsible */}
                                  {task.console_errors &&
                                    task.console_errors.length > 0 &&
                                    expandedConsoleErrors.has(task.task_id) && (
                                      <ConsoleErrorsDisplay
                                        errors={task.console_errors}
                                      />
                                    )}

                                  {/* Verification Results Section - Expandable */}
                                  {task.verification_results?.some(
                                    (v) => v.success !== null,
                                  ) &&
                                    expandedVerifications.has(task.task_id) && (
                                      <div className="mt-3 rounded border border-blue-200 bg-blue-50 p-3">
                                        <div className="mb-2 flex items-center">
                                          <span className="text-xs font-semibold text-blue-800">
                                            Verification Results (
                                            {task.verification_results
                                              ?.length || 0}
                                            /{task.num_verification_runs} runs)
                                          </span>
                                        </div>
                                        <div className="space-y-2">
                                          {task.verification_results &&
                                          task.verification_results.length >
                                            0 ? (
                                            task.verification_results.map(
                                              (verification) => (
                                                <div
                                                  key={
                                                    verification.verification_number
                                                  }
                                                  className="rounded border border-blue-100 bg-white p-2"
                                                >
                                                  <div className="flex items-center justify-between">
                                                    <div className="flex items-center gap-3">
                                                      <span className="font-mono text-xs">
                                                        Run #
                                                        {verification.verification_number +
                                                          1}
                                                      </span>

                                                      {/* Show status based on whether success is null (running) or has a value */}
                                                      {verification.success ===
                                                      null ? (
                                                        <span className="flex items-center rounded bg-blue-100 px-2 py-0.5 text-xs text-blue-800">
                                                          <RefreshCw className="mr-1 h-2 w-2 animate-spin" />
                                                          Running
                                                        </span>
                                                      ) : (
                                                        <>
                                                          {verification.golden_score !==
                                                            null && (
                                                            <span
                                                              className={`rounded px-2 py-0.5 text-xs font-medium ${
                                                                verification.golden_score >=
                                                                8
                                                                  ? "bg-green-100 text-green-800"
                                                                  : verification.golden_score >=
                                                                      5
                                                                    ? "bg-yellow-100 text-yellow-800"
                                                                    : "bg-red-100 text-red-800"
                                                              }`}
                                                            >
                                                              Score:{" "}
                                                              {
                                                                verification.golden_score
                                                              }
                                                              /10
                                                            </span>
                                                          )}
                                                          <span
                                                            className={`rounded px-2 py-0.5 text-xs ${
                                                              verification.success
                                                                ? "bg-green-100 text-green-800"
                                                                : "bg-red-100 text-red-800"
                                                            }`}
                                                          >
                                                            {verification.success
                                                              ? "Success"
                                                              : "Failed"}
                                                          </span>
                                                        </>
                                                      )}

                                                      {/* Console error button RIGHT HERE - next to Success/Failed */}
                                                      {verification.console_errors &&
                                                        verification
                                                          .console_errors
                                                          .length > 0 && (
                                                          <ConsoleErrorButton
                                                            errorCount={
                                                              verification
                                                                .console_errors
                                                                .length
                                                            }
                                                            isExpanded={expandedVerificationConsoleErrors.has(
                                                              `${task.task_id}-${verification.verification_number}`,
                                                            )}
                                                            onToggle={() =>
                                                              toggleVerificationConsoleErrors(
                                                                task.task_id,
                                                                verification.verification_number,
                                                              )
                                                            }
                                                            size="xs"
                                                          />
                                                        )}
                                                    </div>
                                                    <div className="flex gap-2">
                                                      {verification.modal_url && (
                                                        <Button
                                                          variant="outline"
                                                          size="sm"
                                                          className="h-6 text-xs"
                                                          asChild
                                                        >
                                                          <a
                                                            href={
                                                              verification.modal_url
                                                            }
                                                            target="_blank"
                                                            rel="noopener noreferrer"
                                                          >
                                                            <ExternalLink className="mr-1 h-3 w-3" />
                                                            Logs
                                                          </a>
                                                        </Button>
                                                      )}
                                                      {verification.share_link && (
                                                        <Button
                                                          variant="outline"
                                                          size="sm"
                                                          className="h-6 text-xs"
                                                          asChild
                                                        >
                                                          <a
                                                            href={
                                                              verification.share_link
                                                            }
                                                            target="_blank"
                                                            rel="noopener noreferrer"
                                                          >
                                                            <Share2 className="mr-1 h-3 w-3" />
                                                            Share
                                                          </a>
                                                        </Button>
                                                      )}
                                                    </div>
                                                  </div>
                                                  {verification.golden_reason && (
                                                    <div className="mt-1 text-xs text-gray-600">
                                                      {
                                                        verification.golden_reason
                                                      }
                                                    </div>
                                                  )}
                                                  {verification.console_errors &&
                                                    verification.console_errors
                                                      .length > 0 &&
                                                    expandedVerificationConsoleErrors.has(
                                                      `${task.task_id}-${verification.verification_number}`,
                                                    ) && (
                                                      <ConsoleErrorsDisplay
                                                        errors={
                                                          verification.console_errors
                                                        }
                                                      />
                                                    )}
                                                </div>
                                              ),
                                            )
                                          ) : (
                                            <div className="text-xs text-gray-600 italic">
                                              Waiting for verification
                                              results...
                                            </div>
                                          )}
                                        </div>
                                      </div>
                                    )}

                                  {/* Agentic Analysis Section - Show when programmatic scores are expanded */}
                                  {(() => {
                                    const runAnalyses = agenticAnalyses.get(
                                      fullRun.run_id,
                                    );
                                    const runScores = programmaticScores.get(
                                      fullRun.run_id,
                                    );
                                    const taskScores = runScores?.filter(
                                      (s) =>
                                        s.task_id === task.task_id ||
                                        s.original_task_id ===
                                          task.task_id.split("_run_")[0],
                                    );

                                    // Show agentic analysis when programmatic scores are expanded
                                    if (
                                      runAnalyses &&
                                      runAnalyses.length > 0 &&
                                      expandedProgrammaticScores.has(
                                        task.task_id,
                                      )
                                    ) {
                                      return (
                                        <AgenticAnalysisDisplay
                                          analyses={runAnalyses}
                                          taskId={task.task_id}
                                        />
                                      );
                                    }
                                    return null;
                                  })()}

                                  {/* Programmatic Scores Section - Expandable */}
                                  {(() => {
                                    const runScores = programmaticScores.get(
                                      fullRun.run_id,
                                    );
                                    const taskScores = runScores?.filter(
                                      (s) =>
                                        s.task_id === task.task_id ||
                                        s.original_task_id ===
                                          task.task_id.split("_run_")[0],
                                    );

                                    if (
                                      taskScores &&
                                      taskScores.length > 0 &&
                                      expandedProgrammaticScores.has(
                                        task.task_id,
                                      )
                                    ) {
                                      return (
                                        <div className="mt-3 rounded border border-indigo-200 bg-indigo-50 p-3">
                                          <div className="mb-2 flex items-center">
                                            <span className="text-xs font-semibold text-indigo-800">
                                              Programmatic Verification Details
                                              ({taskScores.length} trial
                                              {taskScores.length > 1 ? "s" : ""}
                                              )
                                            </span>
                                          </div>
                                          <div className="space-y-2">
                                            {taskScores.map((score, idx) => (
                                              <div
                                                key={idx}
                                                className="rounded border border-indigo-100 bg-white p-2"
                                              >
                                                <div className="flex items-center justify-between">
                                                  <div className="flex items-center gap-3">
                                                    <span className="font-mono text-xs">
                                                      Trial #
                                                      {score.trial_number}
                                                    </span>
                                                    <span
                                                      className={`rounded px-2 py-0.5 text-xs font-medium ${
                                                        score.score >= 8
                                                          ? "bg-green-100 text-green-800"
                                                          : score.score >= 5
                                                            ? "bg-yellow-100 text-yellow-800"
                                                            : "bg-red-100 text-red-800"
                                                      }`}
                                                    >
                                                      Score: {score.score}/10
                                                    </span>
                                                    {score.verification_type && (
                                                      <span className="text-xs text-gray-600">
                                                        Type:{" "}
                                                        {
                                                          score.verification_type
                                                        }
                                                      </span>
                                                    )}
                                                    {score.execution_time_ms && (
                                                      <span className="text-xs text-gray-500">
                                                        {(
                                                          score.execution_time_ms /
                                                          1000
                                                        ).toFixed(1)}
                                                        s
                                                      </span>
                                                    )}
                                                  </div>
                                                  <span className="text-xs text-gray-500">
                                                    {new Date(
                                                      score.timestamp,
                                                    ).toLocaleString()}
                                                  </span>
                                                </div>
                                                {/* Display metadata information */}
                                                {score.metadata && (
                                                  <div className="mt-2 text-xs">
                                                    <span className="font-semibold text-gray-700">
                                                      Verification Details:
                                                    </span>
                                                    <div className="mt-1 space-y-1 text-gray-600">
                                                      {score.metadata
                                                        .verification_method && (
                                                        <div className="pl-2">
                                                          • Method:{" "}
                                                          <span className="font-mono">
                                                            {
                                                              score.metadata
                                                                .verification_method
                                                            }
                                                          </span>
                                                        </div>
                                                      )}
                                                      {score.metadata
                                                        .test_id && (
                                                        <div className="pl-2">
                                                          • Test ID:{" "}
                                                          <span className="font-mono">
                                                            {
                                                              score.metadata
                                                                .test_id
                                                            }
                                                          </span>
                                                        </div>
                                                      )}
                                                      {score.metadata
                                                        .input_file && (
                                                        <div className="pl-2">
                                                          • Input:{" "}
                                                          <span className="font-mono text-xs">
                                                            {score.metadata.input_file
                                                              .split("/")
                                                              .pop()}
                                                          </span>
                                                        </div>
                                                      )}
                                                      {score.metadata
                                                        .output_file && (
                                                        <div className="pl-2">
                                                          • Output:{" "}
                                                          <span className="font-mono text-xs">
                                                            {score.metadata.output_file
                                                              .split("/")
                                                              .pop()}
                                                          </span>
                                                        </div>
                                                      )}
                                                      {score.metadata
                                                        .programmatic_details && (
                                                        <div className="pl-2">
                                                          • Details:{" "}
                                                          <span className="font-mono text-xs">
                                                            <a
                                                              href={
                                                                score.metadata
                                                                  .details_share_link
                                                              }
                                                              target="_blank"
                                                              rel="noopener noreferrer"
                                                              className="inline-flex items-center gap-1 text-blue-600 hover:text-blue-800 hover:underline"
                                                            >
                                                              {score.metadata.programmatic_details
                                                                .split("/")
                                                                .pop()}
                                                            </a>
                                                          </span>
                                                        </div>
                                                      )}
                                                    </div>
                                                  </div>
                                                )}
                                                {/* Fallback to ranges_compared if metadata is not available */}
                                                {!score.metadata &&
                                                  score.ranges_compared &&
                                                  score.ranges_compared.length >
                                                    0 && (
                                                    <div className="mt-2 text-xs">
                                                      <span className="font-semibold text-gray-700">
                                                        Ranges compared:
                                                      </span>
                                                      <div className="mt-1 space-y-1">
                                                        {score.ranges_compared.map(
                                                          (
                                                            range: any,
                                                            rangeIdx: number,
                                                          ) => (
                                                            <div
                                                              key={rangeIdx}
                                                              className="pl-2 text-gray-600"
                                                            >
                                                              •{" "}
                                                              {range.range ||
                                                                range}
                                                              {range.match !==
                                                                undefined && (
                                                                <span
                                                                  className={`ml-2 font-medium ${
                                                                    range.match
                                                                      ? "text-green-600"
                                                                      : "text-red-600"
                                                                  }`}
                                                                >
                                                                  {range.match
                                                                    ? "✓ Match"
                                                                    : "✗ No match"}
                                                                </span>
                                                              )}
                                                            </div>
                                                          ),
                                                        )}
                                                      </div>
                                                    </div>
                                                  )}
                                              </div>
                                            ))}
                                          </div>
                                        </div>
                                      );
                                    }
                                    return null;
                                  })()}

                                  {selectedGradeTask === task.task_id &&
                                    (() => {
                                      // Add these 3 lines to get testCase
                                      const parts = task.task_id.split("_run_");
                                      const baseTaskId = parts[0];
                                      const testCase = availableTests.find(
                                        (t) => t.task_id === baseTaskId,
                                      );

                                      return (
                                        <SimpleGradingForm
                                          taskId={task.task_id}
                                          onSubmit={(formData) =>
                                            handleGradeSubmit(
                                              task,
                                              fullRun,
                                              formData,
                                            )
                                          }
                                          onCancel={() =>
                                            setSelectedGradeTask(null)
                                          }
                                          existingGrading={
                                            gradingData.get(task.task_id) ||
                                            null
                                          }
                                          outputFileUrl={
                                            task.output_file
                                              ? `${MODAL_API_BASE_URL}/files${task.output_file.replace("/data/", "/")}`
                                              : undefined
                                          }
                                          testCase={testCase}
                                        />
                                      );
                                    })()}
                                </div>
                              ))
                            )}
                          </div>
                          {/* Agentic Analysis Section - Show when programmatic scores are expanded */}
                          {(() => {
                            const runAnalyses = agenticAnalyses.get(
                              fullRun.run_id,
                            );

                            // Show agentic analysis when programmatic scores are expanded
                            if (runAnalyses && runAnalyses.length > 0) {
                              return (
                                <AgenticAnalysisDisplay
                                  analyses={runAnalyses}
                                  taskId={null}
                                />
                              );
                            }
                            return null;
                          })()}
                        </>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </CardContent>

      {/* Reverify Dialog */}
      <Dialog open={showReverifyDialog} onOpenChange={setShowReverifyDialog}>
        <DialogContent className="sm:max-w-[425px]">
          <DialogHeader>
            <DialogTitle>Reverify Benchmark Run</DialogTitle>
            <DialogDescription>
              This will start a new benchmark run using the outputs from run "
              {selectedRunForReverify}" and run verification against the
              specified URL.
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-4 py-4">
            <div className="grid grid-cols-4 items-center gap-4">
              <Label htmlFor="reverify-url" className="text-right">
                Target URL
              </Label>
              <Input
                id="reverify-url"
                value={reverifyUrl}
                onChange={(e) => setReverifyUrl(e.target.value)}
                className="col-span-3"
                placeholder="https://staging.tryshortcut.ai"
              />
            </div>
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setShowReverifyDialog(false)}
            >
              Cancel
            </Button>
            <Button
              onClick={executeReverify}
              disabled={
                !reverifyUrl.trim() ||
                (selectedRunForReverify &&
                  reverifyingRuns.has(selectedRunForReverify))
                  ? true
                  : false
              }
            >
              {selectedRunForReverify &&
              reverifyingRuns.has(selectedRunForReverify) ? (
                <>
                  <RefreshCw className="mr-1 h-3 w-3 animate-spin" />
                  Starting...
                </>
              ) : (
                "Start Reverification"
              )}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
