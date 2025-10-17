/**
 * Consistent Unified Card Component
 * Provides identical structure and dropdowns for both Shortcut and Longcut runs
 */

'use client';

import { AgenticAnalysisDisplay } from '@/components/devtools/AgenticAnalysisDisplay';
import { SimpleGradingForm } from '@/components/devtools/SimpleGradingForm';
import { fetchAgenticAnalyses } from '@/components/devtools/agenticAnalysesUtils';
import type { AgenticAnalysis, TestCase } from '@/components/devtools/benchmark-types';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger
} from '@/components/ui/dropdown-menu';
import type { UnifiedItem, UnifiedRun, UnifiedVerification } from '@/lib/types/unified-types';
import {
  ChevronDown,
  ChevronUp,
  Download,
  ExternalLink,
  FileEdit,
  FileJson,
  FileSpreadsheet,
  MoreHorizontal,
  RefreshCw,
  Share2,
  Video
} from 'lucide-react';
import React, { memo, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

// Modal API base URL
import { MODAL_API_BASE_URL } from './benchmark-types';

// Helper function to format timestamp
function isoToLocalTimestamp(iso?: string): string {
  if (!iso) return 'N/A';
  const date = new Date(iso);
  return date.toLocaleString('en-US', {
    month: '2-digit',
    day: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    timeZoneName: 'short'
  });
}

// Helper function to check if an item has valid verifications
function hasValidItemVerifications(
  item: UnifiedItem,
  agenticAnalyses: AgenticAnalysis[] = [],
  runKind?: string,
  externalProgrammaticScores: any[] = [],
  taskGroupId?: string
): boolean {
  // Only check for valid verifications if the run was successful
  if (item.success !== true) {
    return false;
  }

  // Check for programmatic verification from the endpoint (exclude -1 scores)
  // Handle task ID matching - programmatic-scores endpoint uses base task ID without _run_N suffix
  const baseTaskId = taskGroupId?.replace(/_run_\d+$/, '') || taskGroupId;
  const hasProgrammatic = externalProgrammaticScores.some(
    (ps) =>
      ps.score !== null &&
      ps.score !== undefined &&
      ps.score !== -1 &&
      ps.score >= 0 &&
      ps.task_id === baseTaskId
  );

  // Check for programmatic-details scores (from item.programmatic_score)
  const hasProgrammaticDetails =
    item.programmatic_score &&
    item.programmatic_score.score !== null &&
    item.programmatic_score.score !== undefined &&
    item.programmatic_score.score !== -1 &&
    item.programmatic_score.score >= 0;

  // Check for agentic verification (agentic analyses available for this specific task)
  const hasAgentic = agenticAnalyses.some(
    (analysis) =>
      analysis.task_id === taskGroupId || analysis.task_id === taskGroupId?.split('_run_')[0]
  );

  // Check for regular verifications (VFS data) - only for shortcut runs
  const hasRegularVerifications =
    (runKind === 'shortcut' &&
      item.verifications?.some(
        (v) =>
          (v.golden_score !== null && v.golden_score !== undefined && v.golden_score !== -1) ||
          (v.score !== null && v.score !== undefined && v.score !== -1)
      )) ||
    false;

  // Check for verification_results - only for shortcut runs
  const hasVerificationResults =
    (runKind === 'shortcut' &&
      item.verification_results?.some(
        (vr: any) =>
          vr.golden_score !== null &&
          vr.golden_score !== undefined &&
          vr.golden_score !== -1 &&
          vr.golden_score >= 0 &&
          vr.golden_reason !== null &&
          vr.golden_reason !== undefined
      )) ||
    false;

  // Must have at least one programmatic score source (endpoint or programmatic-details)
  // Agentic analysis alone is not sufficient for validation
  const hasAnyProgrammaticScore = hasProgrammatic || hasProgrammaticDetails;

  // Return true only if there's a programmatic score (other verification types are optional)
  return Boolean(hasAnyProgrammaticScore);
}

// Consistent verification badge component
function VerificationBadge({
  verification,
  isLongcut = false
}: {
  verification: UnifiedVerification;
  isLongcut?: boolean;
}) {
  const score = verification.score ?? verification.golden_score;

  // Determine badge color based on score or state
  const getBadgeColor = () => {
    if (score !== null && score !== undefined) {
      if (verification.programmatic && verification.state === 'FAILED') {
        return 'bg-red-100 text-red-800';
      }
      if (verification.programmatic) {
        return 'bg-purple-100 text-purple-800';
      }

      // For non-programmatic, use score-based colors
      if (isLongcut) {
        // Longcut scores are 0-10
        if (score >= 8) return 'bg-green-100 text-green-800';
        if (score >= 5) return 'bg-yellow-100 text-yellow-800';
        return 'bg-red-100 text-red-800';
      } else {
        // Shortcut scores are 0-1, normalize to 0-1 range
        const normalizedScore = score;
        if (normalizedScore >= 0.8) return 'bg-green-100 text-green-800';
        if (normalizedScore >= 0.5) return 'bg-yellow-100 text-yellow-800';
        return 'bg-red-100 text-red-800';
      }
    }

    // Fallback to state-based coloring (when no score)
    if (verification.state === 'SUCCESS') return 'bg-green-100 text-green-800';
    if (verification.state === 'FAILED') return 'bg-red-100 text-red-800';
    return 'bg-orange-100 text-orange-800'; // RUNNING
  };

  // Determine badge display text
  const getBadgeText = () => {
    if (verification.state === 'SUCCESS' && score !== null && score !== undefined) {
      if (isLongcut) {
        return score.toFixed(1);
      } else {
        return (score * 10).toFixed(1);
      }
    }
    if (verification.state === 'SUCCESS') return 'SUCCESS';
    if (verification.state === 'FAILED') return 'FAILED';
    return 'RUNNING';
  };

  const badgeColor = getBadgeColor();
  const badgeText = getBadgeText();

  return <span className={`rounded px-1 py-0.5 text-xs ${badgeColor}`}>{badgeText}</span>;
}

// Consistent score display component
function ScoreDisplay({
  score,
  isLongcut = false,
  label = 'Score'
}: {
  score: number;
  isLongcut?: boolean;
  label?: string;
}) {
  // Both shortcut and longcut programmatic scores are on 0-10 scale
  const displayScore = score;
  const colorClass =
    displayScore >= 8
      ? 'bg-green-100 text-green-800'
      : displayScore >= 5
        ? 'bg-yellow-100 text-yellow-800'
        : 'bg-red-100 text-red-800';

  return (
    <span className={`rounded px-2 py-0.5 text-xs font-medium ${colorClass}`}>
      {label}: {displayScore.toFixed(2)}/10
    </span>
  );
}

// Consistent status badge component
function StatusBadge({
  state,
  isRunning = false,
  isVerifying = false
}: {
  state: string;
  isRunning?: boolean;
  isVerifying?: boolean;
}) {
  const getColorClass = () => {
    if (state === 'SUCCESS') return 'bg-green-100 text-green-800';
    if (state === 'FAILED' || state === 'CRASHED') return 'bg-red-100 text-red-800';
    if (state === 'running' || isRunning) return 'bg-orange-100 text-orange-800';
    if (state === 'verifying' || isVerifying) return 'bg-purple-100 text-purple-800';
    if (state === 'cancelled') return 'bg-gray-100 text-gray-500';
    return 'bg-gray-100 text-gray-800';
  };

  const getDisplayText = () => {
    if (state === 'running' || isRunning) return 'Running';
    if (state === 'verifying' || isVerifying) return 'Verifying';
    if (state === 'SUCCESS') return 'Success';
    if (state === 'FAILED' || state === 'CRASHED') return 'Failed';
    if (state === 'cancelled') return 'Cancelled';
    return state;
  };

  return (
    <span
      className={`flex items-center rounded px-2 py-0.5 text-xs font-medium ${getColorClass()}`}
    >
      {(state === 'running' || isRunning) && <RefreshCw className="mr-1 h-3 w-3 animate-spin" />}
      {(state === 'verifying' || isVerifying) && (
        <RefreshCw className="mr-1 h-3 w-3 animate-spin" />
      )}
      {getDisplayText()}
    </span>
  );
}

// Grading form wrapper to handle async test case fetching
function GradingFormWrapper({
  item,
  run,
  taskGroup,
  availableTests,
  fetchTestCase,
  handleGradeSubmit,
  setSelectedGradeRun,
  gradingData
}: {
  item: UnifiedItem;
  run: UnifiedRun;
  taskGroup: any;
  availableTests: TestCase[];
  fetchTestCase: (taskId: string) => Promise<TestCase | null>;
  handleGradeSubmit: (item: UnifiedItem, run: UnifiedRun, formData: any) => Promise<void>;
  setSelectedGradeRun: (id: string | null) => void;
  gradingData: Map<string, any>;
}) {
  const [testCase, setTestCase] = useState<TestCase | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  React.useEffect(() => {
    (async () => {
      setIsLoading(true);
      // First try to find in availableTests
      let tc = availableTests.find((t) => t.task_id === taskGroup.id);

      // If not found, try to fetch it
      if (!tc && taskGroup.id) {
        const fetched = await fetchTestCase(taskGroup.id);
        tc = fetched || undefined;
      }

      setTestCase(tc || null);
      setIsLoading(false);
    })();
  }, [taskGroup.id, availableTests, fetchTestCase]);

  if (isLoading) {
    return (
      <div className="mt-3 ml-6 rounded border border-gray-200 bg-white p-3">
        <div className="flex items-center justify-center py-4">
          <RefreshCw className="h-5 w-5 animate-spin text-blue-600" />
          <span className="ml-2 text-sm text-gray-600">Loading test case...</span>
        </div>
      </div>
    );
  }

  return (
    <div className="mt-3 ml-6 rounded border border-gray-200 bg-white p-3">
      <SimpleGradingForm
        taskId={item.id}
        onSubmit={(formData) => handleGradeSubmit(item, run, formData)}
        onCancel={() => setSelectedGradeRun(null)}
        existingGrading={gradingData.get(item.id) || null}
        outputFileUrl={
          run.kind === 'shortcut' && item.output_file
            ? `${MODAL_API_BASE_URL}/files${item.output_file.replace('/data/', '/')}`
            : run.kind === 'longcut' && item.output_file
              ? `${MODAL_API_BASE_URL}/files${item.output_file}`
              : undefined
        }
        testCase={testCase || undefined}
      />
    </div>
  );
}

// Main consistent unified card component
const ConsistentUnifiedCard = memo(function ConsistentUnifiedCard({
  run,
  availableTests,
  gradingData,
  setGradingData,
  onLoadFullData,
  onLoadProgrammaticScores,
  loadingProgrammaticScores,
  userEmail,
  onReverifyRun
}: {
  run: UnifiedRun;
  availableTests: TestCase[];
  gradingData: Map<string, any>;
  setGradingData: React.Dispatch<React.SetStateAction<Map<string, any>>>;
  onLoadFullData?: (runId: string) => Promise<void>;
  onLoadProgrammaticScores?: (runId: string) => Promise<void>;
  loadingProgrammaticScores?: Set<string>;
  userEmail?: string;
  onReverifyRun?: (runId: string) => void;
}) {
  const [isDetailsOpen, setIsDetailsOpen] = useState(false);
  const [selectedGradeRun, setSelectedGradeRun] = useState<string | null>(null);
  const [expandedProgrammaticScores, setExpandedProgrammaticScores] = useState<Set<string>>(
    new Set()
  );
  const [expandedVerifications, setExpandedVerifications] = useState<Set<string>>(new Set());
  const [expandedErrors, setExpandedErrors] = useState<Set<string>>(new Set());
  const [isLoadingFullData, setIsLoadingFullData] = useState(false);
  const [agenticAnalyses, setAgenticAnalyses] = useState<AgenticAnalysis[]>([]);
  const [isLoadingAgenticAnalyses, setIsLoadingAgenticAnalyses] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Add state for grading functionality
  const [loadingGrading, setLoadingGrading] = useState(false);
  const [gradingCounts, setGradingCounts] = useState<
    Record<string, { count: number; testers: string[] }>
  >({});
  const [fetchedTestCases, setFetchedTestCases] = useState<Map<string, TestCase>>(new Map());

  // Add state for cancellation functionality
  const [isCancelling, setIsCancelling] = useState(false);

  // Function to fetch agentic analyses for this run
  const fetchAgenticAnalysesForRun = async () => {
    if (isLoadingAgenticAnalyses || agenticAnalyses.length > 0) return;

    setIsLoadingAgenticAnalyses(true);
    try {
      const analyses = await fetchAgenticAnalyses(run.id);
      setAgenticAnalyses(analyses);
    } catch (error) {
      console.error('Failed to fetch agentic analyses:', error);
    } finally {
      setIsLoadingAgenticAnalyses(false);
    }
  };

  // Extract programmatic scores from verification metadata (loaded from programmatic-scores endpoint)
  const programmaticScores = React.useMemo(() => {
    const scores: any[] = [];
    const seenKeys = new Set<string>(); // For deduplication

    run.groups.forEach((group) => {
      group.items.forEach((item) => {
        // For shortcut runs, programmatic scores are stored directly in item.programmatic_score
        if (item.programmatic_score) {
          const key = `${group.id}_${item.programmatic_score.trial_number}_${item.programmatic_score.timestamp}`;
          if (!seenKeys.has(key)) {
            seenKeys.add(key);
            scores.push({
              task_id: group.id,
              run_id: item.programmatic_score.run_id || run.id,
              original_task_id: item.programmatic_score.original_item_id,
              trial_number: item.programmatic_score.trial_number,
              score: item.programmatic_score.score,
              timestamp: item.programmatic_score.timestamp,
              execution_time_ms: item.programmatic_score.execution_time_ms,
              verification_type: item.programmatic_score.verification_type,
              ranges_compared: item.programmatic_score.ranges_compared,
              metadata: item.programmatic_score.metadata
            });
          }
        }

        // Also check for programmatic_scores array (from API)
        if (item.programmatic_scores && item.programmatic_scores.length > 0) {
          item.programmatic_scores.forEach((ps: any) => {
            const key = `${group.id}_${ps.trial_number}_${ps.timestamp}`;
            if (!seenKeys.has(key)) {
              seenKeys.add(key);
              scores.push({
                task_id: group.id,
                run_id: ps.run_id || run.id,
                original_task_id: ps.original_task_id,
                trial_number: ps.trial_number,
                score: ps.score,
                timestamp: ps.timestamp,
                execution_time_ms: ps.execution_time_ms,
                verification_type: ps.verification_type,
                ranges_compared: ps.ranges_compared,
                metadata: ps.metadata
              });
            }
          });
        }

        // For longcut runs, programmatic scores are stored in verification metadata
        if (item.verifications) {
          item.verifications.forEach((verification) => {
            if (verification.metadata?.programmaticScores) {
              verification.metadata.programmaticScores.forEach((ps: any) => {
                const key = `${ps.task_id}_${ps.trial_number}_${ps.timestamp}`;
                if (!seenKeys.has(key)) {
                  seenKeys.add(key);
                  scores.push(ps);
                }
              });
            }
          });
        }
      });
    });

    return scores;
  }, [run]);

  const toggleProgrammaticScores = (itemId: string) => {
    setExpandedProgrammaticScores((prev) => {
      const next = new Set(prev);
      if (next.has(itemId)) {
        next.delete(itemId);
      } else {
        next.add(itemId);
      }
      return next;
    });
  };

  // Add grading-related functions
  const fetchBenchmarkGradings = async (benchmarkId: string) => {
    try {
      const response = await fetch(`/api/benchmark/grading?benchmark_id=${benchmarkId}`);
      if (response.ok) {
        const data = await response.json();
        setGradingCounts(data.gradings || {});
      }
    } catch (error) {
      console.error('Error fetching benchmark gradings:', error);
    }
  };

  // Fetch a single test case by task_id
  const fetchTestCase = async (taskId: string): Promise<TestCase | null> => {
    try {
      // Check if we already fetched this test case
      if (fetchedTestCases.has(taskId)) {
        return fetchedTestCases.get(taskId) || null;
      }

      // Use /tests/{task_id} endpoint (see test_handler_routes.py line 590)
      const response = await fetch(`${MODAL_API_BASE_URL}/tests/${taskId}`);
      if (response.ok) {
        const testCase = await response.json();
        setFetchedTestCases((prev) => new Map(prev).set(taskId, testCase));
        return testCase;
      }
      return null;
    } catch (error) {
      console.error('Error fetching test case:', error);
      return null;
    }
  };

  const checkExistingGrading = async (item: UnifiedItem, run: UnifiedRun) => {
    try {
      // For unified items, we need to extract task_id and run_number
      // The item.id should be in format: "taskId_run_N" (e.g., "LBO_120min_run_1")
      const parts = item.id.split('_run_');
      const baseTaskId = parts[0]; // Everything before "_run_"
      const runNumber = parts[1] ? parseInt(parts[1]) : 1;

      const params = new URLSearchParams({
        benchmark_id: run.id,
        task_id: baseTaskId,
        run_number: runNumber.toString(),
        tester_name: userEmail || ''
      });

      const response = await fetch(`/api/benchmark/grading?${params}`);
      const data = await response.json();

      if (data.exists && data.grading) {
        return data.grading;
      }
      return null;
    } catch (error) {
      console.error('Error checking existing grading:', error);
      return null;
    }
  };

  const handleGradeClick = async (item: UnifiedItem, run: UnifiedRun) => {
    // Toggle: if already selected, close it
    if (selectedGradeRun === item.id) {
      setSelectedGradeRun(null);
      return;
    }

    // Set the selected run immediately to avoid blinking
    setSelectedGradeRun(item.id);
    setLoadingGrading(true);

    try {
      // Refresh grading counts to get latest data
      await fetchBenchmarkGradings(run.id);

      const existingGrading = await checkExistingGrading(item, run);

      // Store the actual grading data
      if (existingGrading) {
        setGradingData((prev) => new Map(prev).set(item.id, existingGrading));
      }
    } catch (error) {
      console.error('Error loading grading data:', error);
      console.error('Error loading grading data:', error);
    } finally {
      setLoadingGrading(false);
    }
  };

  const handleGradeSubmit = async (item: UnifiedItem, run: UnifiedRun, formData: any) => {
    try {
      // Extract task information from item.id
      // Format: "taskId_run_N" (e.g., "LBO_120min_run_1")
      const parts = item.id.split('_run_');
      const baseTaskId = parts[0];
      const runNumber = parts[1] ? parseInt(parts[1]) : 1;

      // Find the test case using the BASE task_id to get tags
      const testCase = availableTests.find((t) => t.task_id === baseTaskId);

      // Combine all data
      const gradingData = {
        // From context
        environment:
          run.kind === 'shortcut'
            ? (run as any).target_url || 'unknown'
            : run.kind === 'longcut'
              ? 'longcut'
              : 'unknown',
        tester_name: userEmail || '',
        benchmark_id: run.id,
        task_id: testCase?.task_id || baseTaskId,
        run_number: runNumber,
        tags: testCase?.tags || [],

        // From form (convert strings to numbers)
        tabs_graded: parseInt(formData.tabs_graded),
        accuracy_completeness_score: parseInt(formData.accuracy_completeness_score),
        accuracy_cell_contents_score: parseInt(formData.accuracy_cell_contents_score),
        accuracy_cell_placement_score: parseInt(formData.accuracy_cell_placement_score),
        accuracy_comments: formData.accuracy_comments || '',
        format_column_widths_score: parseInt(formData.format_column_widths_score),
        format_alignment_score: parseInt(formData.format_alignment_score),
        format_decimal_places_score: parseInt(formData.format_decimal_places_score),
        format_colors_score: parseInt(formData.format_colors_score),
        format_negative_numbers_score: parseInt(formData.format_negative_numbers_score),
        format_thousands_separator_score: parseInt(formData.format_thousands_separator_score),
        format_comments: formData.format_comments || ''
      };

      const response = await fetch('/api/benchmark/grading', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(gradingData)
      });

      if (response.ok) {
        alert('Grading saved successfully!');
        setSelectedGradeRun(null);

        // Refresh grading counts to show updated UI
        await fetchBenchmarkGradings(run.id);
      } else {
        const error = await response.json();
        alert(`Failed to save: ${error.message}`);
      }
    } catch (error) {
      alert('Failed to save grading');
      console.error(error);
    }
  };

  const toggleVerificationExpansion = (itemId: string) => {
    setExpandedVerifications((prev) => {
      const next = new Set(prev);
      if (next.has(itemId)) {
        next.delete(itemId);
      } else {
        next.add(itemId);
      }
      return next;
    });
  };

  const toggleErrorExpansion = (itemId: string) => {
    setExpandedErrors((prev) => {
      const next = new Set(prev);
      if (next.has(itemId)) {
        next.delete(itemId);
      } else {
        next.add(itemId);
      }
      return next;
    });
  };

  // Cancel handler function
  const handleCancelRun = async () => {
    if (isCancelling) return;

    setIsCancelling(true);
    try {
      const response = await fetch(`${MODAL_API_BASE_URL}/cancel_benchmark/${run.id}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        }
      });

      if (response.ok) {
        const result = await response.json();
        console.log('Benchmark cancelled successfully:', result);

        // Refresh the run data by triggering a parent refresh
        // This will cause the component to re-render with updated data
        window.location.reload(); // Simple refresh for now
      } else {
        const error = await response.text();
        console.error('Failed to cancel benchmark:', error);
        alert(`Failed to cancel benchmark: ${error}`);
      }
    } catch (error) {
      console.error('Error cancelling benchmark:', error);
      alert('Failed to cancel benchmark. Please try again.');
    } finally {
      setIsCancelling(false);
    }
  };

  // Calculate metrics - use run-level counts if available (light data), otherwise calculate from groups (full data)
  const hasFullData =
    run.groups.length > 0 && run.groups.some((g) => g.items && g.items.length > 0);

  // For runs/tasks counts
  const totalRuns = hasFullData
    ? run.groups.reduce((sum, group) => sum + group.items.length, 0)
    : run.total_items || 0;
  const completedRuns = hasFullData
    ? run.groups.reduce(
        (sum, group) => sum + group.items.filter((item) => item.state === 'SUCCESS').length,
        0
      )
    : run.completed_items || 0;
  const failedRuns = hasFullData
    ? run.groups.reduce(
        (sum, group) =>
          sum +
          group.items.filter((item) => item.state === 'FAILED' || item.state === 'CRASHED').length,
        0
      )
    : run.failed_items || 0;
  const runningRuns = hasFullData
    ? run.groups.reduce(
        (sum, group) => sum + group.items.filter((item) => item.state === 'running').length,
        0
      )
    : run.running_items || 0;

  const verifyingRuns = hasFullData
    ? run.groups.reduce(
        (sum, group) => sum + group.items.filter((item) => item.state === 'verifying').length,
        0
      )
    : run.verifying_items || 0;

  const cancelledRuns = hasFullData
    ? run.groups.reduce(
        (sum, group) => sum + group.items.filter((item) => item.state === 'cancelled').length,
        0
      )
    : run.cancelled_items || 0;

  // For validation counts - count successful runs that have any validation data
  const totalVals = hasFullData
    ? run.groups.reduce(
        (sum, group) =>
          sum +
          group.items.filter((item) => {
            // Only count completed runs
            if (item.state !== 'SUCCESS') return false;

            // Check if this run has any validation data at all
            const hasVerificationResults =
              item.verification_results && item.verification_results.length > 0;
            const hasRegularVerifications = item.verifications && item.verifications.length > 0;

            return hasVerificationResults || hasRegularVerifications;
          }).length,
        0
      )
    : run.total_validations || 0;

  // Calculate validation-specific metrics - count successful runs that have any validation data
  const completedValidations = hasFullData
    ? run.groups.reduce(
        (sum, group) =>
          sum +
          group.items.filter((item) => {
            // Only count completed runs
            if (item.state !== 'SUCCESS') return false;

            // Check if this run has any validation data at all
            const hasVerificationResults =
              item.verification_results && item.verification_results.length > 0;
            const hasRegularVerifications = item.verifications && item.verifications.length > 0;

            return hasVerificationResults || hasRegularVerifications;
          }).length,
        0
      )
    : run.completed_items || 0; // Use completed items as a proxy for light data

  // Check if there are any valid verifications (programmatic, agentic, or hybrid)
  const hasValidVerifications = hasFullData
    ? run.groups.some((group) =>
        group.items.some((item) => {
          // Check for programmatic verification
          const hasProgrammatic = item.programmatic_score && item.programmatic_score.score !== null;

          // Check for regular verifications with valid scores
          const hasRegularVerifications = item.verifications?.some(
            (v) => v.golden_score !== null || v.score !== null
          );

          // Check for verification results with valid data
          const hasVerificationResults = item.verification_results?.some(
            (vr: any) =>
              vr.golden_score !== null &&
              vr.golden_score !== undefined &&
              vr.golden_reason !== null &&
              vr.golden_reason !== undefined
          );

          return hasProgrammatic || hasRegularVerifications || hasVerificationResults;
        })
      )
    : (run.total_validations && run.total_validations > 0) || agenticAnalyses.length > 0;
  const failedValidations = hasFullData
    ? run.groups.reduce(
        (sum, group) =>
          sum +
          group.items.filter((item) => {
            // Only count completed runs
            if (item.state !== 'SUCCESS') return false;

            // Check if this run has valid validations but they all failed
            const hasValidVerificationResults = item.verification_results?.some(
              (vr: any) =>
                vr.golden_score !== null &&
                vr.golden_score !== undefined &&
                vr.golden_reason !== null &&
                vr.golden_reason !== undefined
            );

            const hasValidRegularVerifications = item.verifications?.some(
              (v) => v.golden_score !== null || v.score !== null
            );

            const hasValidValidations = hasValidVerificationResults || hasValidRegularVerifications;

            // If there are valid validations, check if they all failed
            if (hasValidValidations) {
              const allValidationsFailed =
                item.verifications?.every(
                  (v) => (v.golden_score === null && v.score === null) || v.success === false
                ) && !hasValidVerificationResults;

              return allValidationsFailed;
            }

            return false;
          }).length,
        0
      )
    : 0; // We don't have failed validation count in light data
  const pendingValidations = hasFullData
    ? run.groups.reduce(
        (sum, group) =>
          sum +
          group.items.filter((item) => {
            // Only count completed runs
            if (item.state !== 'SUCCESS') return false;

            // Check if this run has valid validations but they are all pending
            const hasValidVerificationResults = item.verification_results?.some(
              (vr: any) =>
                vr.golden_score !== null &&
                vr.golden_score !== undefined &&
                vr.golden_reason !== null &&
                vr.golden_reason !== undefined
            );

            const hasValidRegularVerifications = item.verifications?.some(
              (v) => v.golden_score !== null || v.score !== null
            );

            const hasValidValidations = hasValidVerificationResults || hasValidRegularVerifications;

            // If there are valid validations, check if they are all pending
            if (hasValidValidations) {
              const allValidationsPending =
                item.verifications?.every(
                  (v) => (v.golden_score === null && v.score === null) || v.success === null
                ) && !hasValidVerificationResults;

              return allValidationsPending;
            }

            return false;
          }).length,
        0
      )
    : run.verifying_items || 0; // Use verifying items as a proxy for light data

  // Calculate overall average score consistently - only from successful runs
  const allScores: number[] = [];
  let isProgrammatic = false;

  // Add programmatic scores from fetched data (only valid scores from successful items)
  programmaticScores.forEach((ps) => {
    // Find the corresponding item to check if it's successful
    // Handle task ID matching - programmatic-scores endpoint uses base task ID without _run_N suffix
    const correspondingItem = run.groups
      .flatMap((group) => group.items)
      .find((item) => {
        const baseTaskId = item.id.replace(/_run_\d+$/, '');
        return item.id === ps.run_id || item.id.includes(ps.task_id) || baseTaskId === ps.task_id;
      });

    // Only include scores from successful items
    if (correspondingItem?.success === true) {
      isProgrammatic = true;
      // Only include valid scores (not null, undefined, or -1)
      if (ps.score !== null && ps.score !== undefined && ps.score !== -1 && ps.score >= 0) {
        allScores.push(ps.score);
      }
    }
  });

  // Add programmatic-details scores from items (only successful runs)
  run.groups.forEach((group) => {
    group.items.forEach((item) => {
      if (
        item.success === true &&
        item.programmatic_score &&
        item.programmatic_score.score !== null &&
        item.programmatic_score.score !== undefined &&
        item.programmatic_score.score !== -1 &&
        item.programmatic_score.score >= 0
      ) {
        isProgrammatic = true;
        allScores.push(item.programmatic_score.score);
      }
    });
  });

  const avgScore =
    allScores.length > 0 ? allScores.reduce((sum, s) => sum + s, 0) / allScores.length : 0;

  return (
    <div className="rounded-lg border">
      <div className="p-4">
        <div className="flex items-start justify-between">
          <div className="space-y-2">
            <div className="flex items-center space-x-3">
              <span className="rounded bg-gray-100 px-2 py-1 font-mono text-sm">{run.id}</span>

              {/* Username display */}
              {run.meta?.username && (
                <span className="rounded bg-green-100 px-2 py-1 text-xs font-medium text-green-800">
                  {run.meta.username}
                </span>
              )}

              {/* Running indicator */}
              {runningRuns > 0 && (
                <span className="flex items-center rounded bg-orange-100 px-2 py-0.5 text-xs font-medium text-orange-800">
                  <RefreshCw className="mr-1 h-3 w-3 animate-spin" />
                  {runningRuns} Running
                </span>
              )}

              {/* Verifying indicator */}
              {verifyingRuns > 0 && (
                <span className="flex items-center rounded bg-purple-100 px-2 py-0.5 text-xs font-medium text-purple-800">
                  <RefreshCw className="mr-1 h-3 w-3 animate-spin" />
                  {verifyingRuns} Verifying
                </span>
              )}

              {/* Consistent type indicator badge */}
              <span
                className={`rounded-full px-2 py-1 text-xs font-medium ${
                  run.kind === 'shortcut'
                    ? 'bg-blue-100 text-blue-800'
                    : 'bg-purple-100 text-purple-800'
                }`}
              >
                {run.kind === 'shortcut' ? 'Shortcut' : 'Longcut'}
              </span>

              {/* Consistent URL display */}
              {run.kind === 'shortcut' && run.target_url && (
                <a
                  href={run.target_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-1 text-sm text-gray-600 hover:text-gray-800 hover:underline"
                >
                  <ExternalLink className="h-3 w-3" />
                  {run.target_url}
                </a>
              )}
              {run.kind === 'longcut' && run.api_url && (
                <a
                  href={run.api_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-1 text-sm text-gray-600 hover:text-gray-800 hover:underline"
                >
                  <ExternalLink className="h-3 w-3" />
                  {run.api_url}
                </a>
              )}

              {/* Consistent PR Link display */}
              {run.kind === 'shortcut' && run.pr_link && (
                <a
                  href={run.pr_link}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-1 text-sm text-blue-600 hover:underline"
                >
                  <ExternalLink className="h-3 w-3" />
                  PR #{run.pr_link.match(/\/pull\/(\d+)/)?.[1] || ''}
                </a>
              )}
            </div>

            {/* Consistent status display */}
            <div className="flex items-center gap-4 text-sm text-gray-600">
              <span>
                Run Status:
                <span className="text-green-600"> {completedRuns} ✓</span>
                {failedRuns > 0 && <span className="text-red-600"> | {failedRuns} ×</span>}
                {runningRuns > 0 && <span className="text-blue-600"> | {runningRuns} ↻</span>}
                {cancelledRuns > 0 && (
                  <span className="text-gray-400"> | {cancelledRuns} –</span>
                )} | {totalRuns} Total
              </span>
            </div>
          </div>

          <div className="flex flex-col items-end gap-2">
            <div className="flex gap-2">
              <button
                className="flex items-center rounded border px-3 py-1 text-sm hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-50"
                disabled={isLoadingFullData || (loadingProgrammaticScores?.has(run.id) ?? false)}
                onClick={async () => {
                  if (!isDetailsOpen) {
                    // Clear any previous errors
                    setLoadError(null);
                    // Load additional details and programmatic scores when opening details
                    setIsLoadingFullData(true);
                    try {
                      // Load full data if needed
                      if (onLoadFullData) {
                        await onLoadFullData(run.id);
                      }

                      // Load programmatic scores on demand
                      if (onLoadProgrammaticScores) {
                        await onLoadProgrammaticScores(run.id);
                      }

                      // Load agentic analyses on demand
                      await fetchAgenticAnalysesForRun();

                      // Load grading data on demand
                      await fetchBenchmarkGradings(run.id);
                    } catch (error) {
                      console.error('Failed to load additional details:', error);
                      // Set error state for user feedback
                      setLoadError(
                        `Failed to load details for run ${run.id}. This may be because the run has no successful items or the run data is not available.`
                      );
                    } finally {
                      setIsLoadingFullData(false);
                    }
                  }
                  setIsDetailsOpen(!isDetailsOpen);
                }}
              >
                {isLoadingFullData || (loadingProgrammaticScores?.has(run.id) ?? false) ? (
                  <>
                    Loading... <RefreshCw className="ml-1 h-3 w-3 animate-spin" />
                  </>
                ) : isDetailsOpen ? (
                  <>
                    Hide Details <ChevronUp className="ml-1 h-3 w-3" />
                  </>
                ) : (
                  <>
                    View Details <ChevronDown className="ml-1 h-3 w-3" />
                  </>
                )}
              </button>
              <button
                className="flex items-center rounded border px-3 py-1 text-sm hover:bg-gray-50"
                onClick={async () => {
                  try {
                    // Download CSV for this run
                    const csvUrl = `${MODAL_API_BASE_URL}/runs/${run.id}/task-details-csv?api_url=${encodeURIComponent(MODAL_API_BASE_URL)}`;

                    // Test if the endpoint is accessible first
                    const response = await fetch(csvUrl, { method: 'HEAD' });
                    if (response.ok) {
                      window.open(csvUrl, '_blank');
                    } else {
                      alert(
                        `Failed to download CSV: ${response.status} ${response.statusText}. Please try again.`
                      );
                    }
                  } catch (error) {
                    console.error('Error downloading CSV:', error);
                    alert('Failed to download CSV. Please check your connection and try again.');
                  }
                }}
              >
                <Download className="mr-1 h-3 w-3" />
                Download CSV
              </button>
              {/* Cancel button - only show when there are running tasks */}
              {runningRuns > 0 && (
                <button
                  className="flex items-center rounded border border-red-500 bg-red-50 px-3 py-1 text-sm text-red-600 hover:bg-red-100 disabled:cursor-not-allowed disabled:opacity-50"
                  onClick={handleCancelRun}
                  disabled={isCancelling}
                >
                  {isCancelling ? (
                    <>
                      <RefreshCw className="mr-1 h-3 w-3 animate-spin" />
                      Cancelling...
                    </>
                  ) : (
                    'Cancel'
                  )}
                </button>
              )}
              {/* Consistent reverify button - only for shortcut when no tasks are running */}
              {run.kind === 'shortcut' && runningRuns === 0 && onReverifyRun && (
                <button
                  className="rounded border px-3 py-1 text-sm hover:bg-gray-50"
                  onClick={() => onReverifyRun(run.id)}
                >
                  Reverify
                </button>
              )}
            </div>
            <div className="text-xs text-gray-500">{isoToLocalTimestamp(run.timestamp)}</div>
          </div>
        </div>
      </div>

      {/* Consistent expanded details section */}
      {isDetailsOpen && (
        <div className="rounded bg-gray-50 p-1.5">
          <div className="mb-0.5 flex items-center gap-1 text-xs font-medium">
            {run.kind === 'longcut' ? 'Longcut' : 'Shortcut'} Benchmark Details:
            {avgScore > 0 && !isProgrammatic && (
              <ScoreDisplay
                score={avgScore / 10}
                isLongcut={run.kind === 'longcut'}
                label="Avg Score"
              />
            )}
            {isProgrammatic && (
              <span className="inline-flex items-center rounded-full bg-purple-100 px-2 py-1 text-xs font-medium">
                Avg. Prog: {avgScore.toFixed(2)}
              </span>
            )}
          </div>

          {/* Error display */}
          {loadError && (
            <div className="mb-2 rounded border border-red-200 bg-red-50 p-3">
              <div className="flex items-center gap-2">
                <span className="text-sm font-medium text-red-600">⚠️ Error Loading Details</span>
                <span className="text-sm font-medium text-red-600">⚠️ Error Loading Details</span>
              </div>
              <div className="mt-1 text-xs text-red-700">{loadError}</div>
              <button
                onClick={() => setLoadError(null)}
                className="mt-1 text-xs text-red-600 underline hover:text-red-800"
              >
                Dismiss
              </button>
            </div>
          )}

          {/* Consistent task groups display */}
          {run.groups.length === 0 ? (
            <div className="p-1 text-xs text-gray-500 italic">
              No task data available yet. The benchmark may still be initializing.
            </div>
          ) : null}
          {run.groups.map((taskGroup) => {
            return (
              <div key={taskGroup.id} className="mb-1 border border-gray-200 bg-white p-1">
                <div className="mb-0 flex flex-row items-center gap-1">
                  <span className="font-mono text-xs">
                    {taskGroup.id === 'summary' ? 'Tasks Summary' : taskGroup.id}
                  </span>
                  {taskGroup.items.length > 1 && (
                    <span className="text-xs text-gray-500">({taskGroup.items.length} runs)</span>
                  )}
                  {taskGroup.id === 'summary' && taskGroup.items.length === 0 && (
                    <span className="text-xs text-gray-500 italic">
                      ({taskGroup.total_items} tasks total - click "View Details" to load)
                    </span>
                  )}
                </div>
                <div className="space-y-0">
                  {taskGroup.items.length === 0 && taskGroup.id === 'summary' ? (
                    <div className="text-xs text-gray-500 italic">
                      Task details will be loaded when you click "View Details"
                    </div>
                  ) : (
                    taskGroup.items.map((item) => {
                      // Calculate average score for this item consistently (only valid scores)
                      const itemScores: number[] = [];
                      if (item.verifications) {
                        item.verifications.forEach((v) => {
                          const score = v.score ?? v.golden_score;
                          // Only include valid scores (not null, undefined, or -1)
                          if (score !== undefined && score !== null && score !== -1) {
                            itemScores.push(score);
                          }
                        });
                      }
                      if (item.programmatic_score) {
                        // Only include valid programmatic scores (not null, undefined, or -1)
                        if (
                          item.programmatic_score.score !== undefined &&
                          item.programmatic_score.score !== null &&
                          item.programmatic_score.score !== -1
                        ) {
                          itemScores.push(item.programmatic_score.score);
                        }
                      }
                      const itemAvgScore =
                        itemScores.length > 0
                          ? itemScores.reduce((sum, s) => sum + s, 0) / itemScores.length
                          : null;

                      return (
                        <div
                          key={item.id}
                          className="mb-0.5 ml-3 rounded border border-gray-100 bg-gray-50 p-1.5"
                        >
                          <div className="flex flex-row items-center justify-between text-xs">
                            <div className="flex flex-row items-center gap-1">
                              <span className="font-mono text-xs">{item.id}</span>

                              {/* Consistent status badge */}
                              <StatusBadge
                                state={item.state || 'UNKNOWN'}
                                isRunning={item.state === 'running'}
                                isVerifying={item.state === 'verifying'}
                              />

                              {/* Consistent time display */}
                              {item.total_time_ms != null && item.total_time_ms > 0 && (
                                <span className="text-xs text-gray-600">
                                  {(item.total_time_ms / 1000).toFixed(1)}s
                                </span>
                              )}

                              {/* Consistent programmatic score display - only from programmatic-scores endpoint */}
                              {(() => {
                                // Only show programmatic scores for successful tasks from the programmatic-scores endpoint
                                if (
                                  item.state === 'SUCCESS' &&
                                  hasValidItemVerifications(
                                    item,
                                    agenticAnalyses,
                                    run.kind,
                                    programmaticScores,
                                    taskGroup.id
                                  )
                                ) {
                                  // For longcut runs, get programmatic scores from the endpoint
                                  let displayScore = 0;
                                  if (run.kind === 'longcut') {
                                    // Get programmatic scores for this specific run from the endpoint
                                    const runProgrammaticScores = programmaticScores.filter(
                                      (ps) =>
                                        ps.task_id === taskGroup.id &&
                                        ps.annotated_output_file &&
                                        ps.annotated_output_file.includes(item.id)
                                    );
                                    if (runProgrammaticScores.length > 0) {
                                      // Use the score from the fetched programmatic scores
                                      displayScore = runProgrammaticScores[0].score;
                                    }
                                  } else {
                                    // For shortcut runs, get programmatic scores from the endpoint
                                    const runProgrammaticScores = programmaticScores.filter(
                                      (ps) => ps.task_id === taskGroup.id
                                    );
                                    if (runProgrammaticScores.length > 0) {
                                      // Use the score from the fetched programmatic scores
                                      displayScore = runProgrammaticScores[0].score;
                                    }
                                  }

                                  // Only show if we have a valid score from the endpoint
                                  if (displayScore >= 0) {
                                    return (
                                      <>
                                        <ScoreDisplay
                                          score={displayScore}
                                          isLongcut={run.kind === 'longcut'}
                                          label="Programmatic"
                                        />
                                        <button
                                          onClick={() => toggleProgrammaticScores(item.id)}
                                          className="ml-2 flex items-center gap-1 rounded bg-blue-100 px-2 py-1 text-xs font-medium text-blue-800 transition-opacity hover:opacity-80"
                                        >
                                          Details
                                          {expandedProgrammaticScores.has(item.id) ? (
                                            <ChevronUp className="h-3 w-3" />
                                          ) : (
                                            <ChevronDown className="h-3 w-3" />
                                          )}
                                        </button>
                                      </>
                                    );
                                  }
                                }

                                // Show "No Scores Found" if there's no valid verification data to display
                                if (
                                  item.state === 'SUCCESS' &&
                                  !hasValidItemVerifications(
                                    item,
                                    agenticAnalyses,
                                    run.kind,
                                    programmaticScores,
                                    taskGroup.id
                                  )
                                ) {
                                  return (
                                    <span className="rounded bg-red-100 px-2 py-0.5 text-xs font-medium text-red-800">
                                      No Scores Found
                                    </span>
                                  );
                                }

                                return null;
                              })()}
                            </div>

                            <div className="flex items-center gap-2 text-xs text-gray-600">
                              {/* For Shortcut: Modal Logs button (outside dropdown) */}
                              {run.kind === 'shortcut' && item.modal_url && (
                                <a
                                  href={item.modal_url}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="flex items-center rounded border px-2 py-1 text-xs hover:bg-gray-50"
                                >
                                  <ExternalLink className="mr-1 h-3 w-3" />
                                  Modal Logs
                                </a>
                              )}

                              {/* Consistent share button */}
                              {item.share_link && (
                                <a
                                  href={item.share_link}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="flex items-center rounded border px-2 py-1 text-xs hover:bg-gray-50"
                                >
                                  <Share2 className="mr-1 h-3 w-3" />
                                  Output
                                </a>
                              )}

                              {/* For Longcut: Direct links */}
                              {run.kind === 'longcut' && (
                                <>
                                  <a
                                    href={`${MODAL_API_BASE_URL}/files/benchmark_runs/${run.id}/${taskGroup.id}/${item.id}/run.json`}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="flex items-center hover:text-blue-600"
                                  >
                                    <ExternalLink className="mr-2 h-4 w-4" />
                                    Logs
                                  </a>
                                  <a
                                    href={`https://smith.langchain.com/o/41811a76-9a59-4ac5-8510-83250ff90014/projects/p/58287e7b-8026-4886-89df-97f92d61024c?searchModel=%7B%22filter%22%3A%22and%28eq%28is_root%2C+true%29%2C+and%28eq%28metadata_key%2C+%5C%22client_id%5C%22%29%2C+eq%28metadata_value%2C+%5C%22${item.id}%5C%22%29%29%29%22%7D&columnVisibilityModel=%7B%22feedback_stats%22%3Afalse%2C%22reference_example%22%3Afalse%2C%22inputs%22%3Atrue%2C%22outputs%22%3Atrue%2C%22error%22%3Atrue%2C%22start_time%22%3Atrue%2C%22latency%22%3Atrue%2C%22in_dataset%22%3Afalse%2C%22last_queued_at%22%3Afalse%2C%22total_tokens%22%3Atrue%2C%22total_cost%22%3Afalse%2C%22first_token_time%22%3Atrue%2C%22tags%22%3Afalse%2C%22metadata%22%3Atrue%2C%22reference_example_id%22%3Afalse%7D&timeModel=%7B%22duration%22%3A%227d%22%7D`}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="flex items-center hover:text-blue-600"
                                  >
                                    <ExternalLink className="mr-2 h-4 w-4" />
                                    Trace
                                  </a>
                                  {item.output_file && (
                                    <a
                                      href={`${MODAL_API_BASE_URL}/files${item.output_file}`}
                                      target="_blank"
                                      rel="noopener noreferrer"
                                      className="flex items-center hover:text-blue-600"
                                    >
                                      <ExternalLink className="mr-2 h-4 w-4" />
                                      Output
                                    </a>
                                  )}
                                </>
                              )}

                              {/* Grade button - show for completed shortcut tasks or longcut with verifications */}
                              {((run.kind === 'shortcut' &&
                                item.state !== 'running' &&
                                item.state !== 'verifying') ||
                                (run.kind === 'longcut' &&
                                  item.verifications &&
                                  item.verifications.length > 0)) &&
                                (() => {
                                  // Parse the item.id to get base task and run number for grading counts
                                  const parts = item.id.split('_');
                                  const baseTaskId = parts.slice(0, -2).join('_');
                                  const runNumber = parseInt(parts[parts.length - 1]) || 1;
                                  const gradingKey = `${baseTaskId}_${runNumber}`;
                                  const gradingInfo = gradingCounts[gradingKey];

                                  const hasGradings = gradingInfo && gradingInfo.count > 0;
                                  const gradingCount = gradingInfo?.count || 0;

                                  return (
                                    <button
                                      className={`flex items-center rounded border px-2 py-1 text-xs hover:bg-gray-50 ${
                                        hasGradings ? 'border-gray-400 text-gray-600' : ''
                                      }`}
                                      onClick={() => handleGradeClick(item, run)}
                                      disabled={loadingGrading}
                                    >
                                      <FileEdit className="mr-1 h-3 w-3" />
                                      {hasGradings ? `Grade Task (${gradingCount})` : 'Grade Task'}
                                      {loadingGrading && (
                                        <RefreshCw className="ml-1 h-3 w-3 animate-spin" />
                                      )}
                                    </button>
                                  );
                                })()}

                              {/* For Shortcut: Dropdown menu with other links (excluding Modal Logs which is now a separate button) */}
                              {run.kind === 'shortcut' && (item.output_file || item.video_file) && (
                                <DropdownMenu>
                                  <DropdownMenuTrigger asChild>
                                    <button className="rounded border px-2 py-1 text-xs hover:bg-gray-50">
                                      <MoreHorizontal className="h-4 w-4" />
                                    </button>
                                  </DropdownMenuTrigger>
                                  <DropdownMenuContent align="end">
                                    {item.output_file && (
                                      <>
                                        <DropdownMenuItem asChild>
                                          <a
                                            href={`${MODAL_API_BASE_URL}/files${item.output_file.replace('/data/', '/')}`}
                                            target="_blank"
                                            rel="noopener noreferrer"
                                          >
                                            <FileJson className="mr-2 h-4 w-4" />
                                            result.json
                                          </a>
                                        </DropdownMenuItem>
                                        <DropdownMenuItem asChild>
                                          <a
                                            href={`${MODAL_API_BASE_URL}/files${item.output_file.replace('/data/', '/')}`}
                                            target="_blank"
                                            rel="noopener noreferrer"
                                          >
                                            <FileSpreadsheet className="mr-2 h-4 w-4" />
                                            Excel Output
                                          </a>
                                        </DropdownMenuItem>
                                      </>
                                    )}
                                    {item.video_file && (
                                      <DropdownMenuItem asChild>
                                        <a
                                          href={`${MODAL_API_BASE_URL}/files${item.video_file.replace('/data/', '/')}`}
                                          target="_blank"
                                          rel="noopener noreferrer"
                                        >
                                          <Video className="mr-2 h-4 w-4" />
                                          Video
                                        </a>
                                      </DropdownMenuItem>
                                    )}
                                  </DropdownMenuContent>
                                </DropdownMenu>
                              )}
                            </div>
                          </div>

                          {/* Consistent expanded sections - Console Errors */}
                          {item.console_errors &&
                            item.console_errors.length > 0 &&
                            expandedErrors.has(item.id) && (
                              <div className="mt-2 ml-6 rounded border border-orange-200 bg-orange-50 p-2">
                                <div className="mb-1 flex items-center">
                                  <span className="text-xs font-semibold text-orange-800">
                                    Console Errors ({item.console_errors.length})
                                  </span>
                                </div>
                                <div className="max-h-32 space-y-0.5 overflow-y-auto">
                                  {item.console_errors.map((error, idx) => (
                                    <div
                                      key={`${item.id}-console-error-${idx}`}
                                      className="rounded border border-orange-100 bg-white p-0.5 font-mono text-xs text-orange-700"
                                    >
                                      [{idx + 1}] {error}
                                    </div>
                                  ))}
                                </div>
                              </div>
                            )}

                          {/* Agentic Analysis Section - Show when programmatic scores are expanded */}
                          {agenticAnalyses.length > 0 &&
                            expandedProgrammaticScores.has(item.id) &&
                            hasValidItemVerifications(
                              item,
                              agenticAnalyses,
                              run.kind,
                              programmaticScores,
                              taskGroup.id
                            ) && (
                              <AgenticAnalysisDisplay
                                analyses={agenticAnalyses}
                                taskId={taskGroup.id}
                              />
                            )}

                          {/* Consistent expanded sections - All Verification Details (only for Shortcut runs) */}
                          {run.kind === 'shortcut' &&
                            item.state === 'SUCCESS' &&
                            expandedProgrammaticScores.has(item.id) &&
                            hasValidItemVerifications(
                              item,
                              agenticAnalyses,
                              run.kind,
                              programmaticScores,
                              taskGroup.id
                            ) && (
                              <div className="mt-3 ml-6 rounded border border-indigo-200 bg-indigo-50 p-3">
                                <div className="mb-2 flex items-center">
                                  <span className="text-xs font-semibold text-indigo-800">
                                    Programmatic Verification Details
                                    <span className="ml-2">
                                      (
                                      {(() => {
                                        // Extract run/trial number from item - try multiple methods
                                        let runNumber: number | null = null;
                                        if (item.index !== undefined && item.index !== null) {
                                          runNumber = item.index;
                                        }
                                        if (runNumber === null) {
                                          const parts = item.id.split('_run_');
                                          if (parts.length === 2 && parts[1]) {
                                            runNumber = parseInt(parts[1]);
                                          }
                                        }

                                        // Filter by task_id AND trial_number
                                        // Handle task ID matching - programmatic-scores endpoint uses base task ID without _run_N suffix
                                        const baseTaskId = taskGroup.id.replace(/_run_\d+$/, '');
                                        const itemScores = programmaticScores.filter((ps) => {
                                          const taskMatches = ps.task_id === baseTaskId;
                                          const trialMatches =
                                            runNumber !== null
                                              ? ps.trial_number === runNumber
                                              : false;
                                          return taskMatches && trialMatches;
                                        });
                                        return itemScores.length;
                                      })()}{' '}
                                      trial
                                      {(() => {
                                        // Extract run/trial number from item - try multiple methods
                                        let runNumber: number | null = null;
                                        if (item.index !== undefined && item.index !== null) {
                                          runNumber = item.index;
                                        }
                                        if (runNumber === null) {
                                          const parts = item.id.split('_run_');
                                          if (parts.length === 2 && parts[1]) {
                                            runNumber = parseInt(parts[1]);
                                          }
                                        }

                                        // Filter by task_id AND trial_number
                                        // Handle task ID matching - programmatic-scores endpoint uses base task ID without _run_N suffix
                                        const baseTaskId = taskGroup.id.replace(/_run_\d+$/, '');
                                        const itemScores = programmaticScores.filter((ps) => {
                                          const taskMatches = ps.task_id === baseTaskId;
                                          const trialMatches =
                                            runNumber !== null
                                              ? ps.trial_number === runNumber
                                              : false;
                                          return taskMatches && trialMatches;
                                        });
                                        return itemScores.length > 1 ? 's' : '';
                                      })()}
                                      )
                                    </span>
                                  </span>
                                </div>
                                <div className="space-y-2">
                                  {/* Show programmatic scores from endpoint */}
                                  {(() => {
                                    // Extract run/trial number from item - try multiple methods
                                    let runNumber: number | null = null;
                                    if (item.index !== undefined && item.index !== null) {
                                      runNumber = item.index;
                                    }
                                    if (runNumber === null) {
                                      const parts = item.id.split('_run_');
                                      if (parts.length === 2 && parts[1]) {
                                        runNumber = parseInt(parts[1]);
                                      }
                                    }

                                    // Handle task ID matching - programmatic-scores endpoint uses base task ID without _run_N suffix
                                    const baseTaskId = taskGroup.id.replace(/_run_\d+$/, '');
                                    const itemScores = programmaticScores.filter((ps) => {
                                      const taskMatches = ps.task_id === baseTaskId;
                                      const trialMatches =
                                        runNumber !== null ? ps.trial_number === runNumber : false;
                                      return taskMatches && trialMatches;
                                    });

                                    if (itemScores.length > 0) {
                                      return (
                                        <div className="mb-3">
                                          <div className="space-y-1">
                                            {itemScores.map((ps: any, idx: number) => (
                                              <div
                                                key={ps.trial_number || idx}
                                                className="rounded border border-indigo-100 bg-white p-2"
                                              >
                                                <div className="mb-2 flex items-center justify-between">
                                                  <div className="flex items-center gap-3">
                                                    <span className="font-mono text-xs">
                                                      Trial #{ps.trial_number || idx + 1}
                                                    </span>
                                                    <span
                                                      className={`text-xs font-medium ${
                                                        ps.score && ps.score >= 8
                                                          ? 'text-green-600'
                                                          : ps.score && ps.score >= 5
                                                            ? 'text-yellow-600'
                                                            : 'text-red-600'
                                                      }`}
                                                    >
                                                      Score:{' '}
                                                      {ps.score ? ps.score.toFixed(2) : '0.00'}/10
                                                    </span>
                                                    <span className="text-xs text-gray-600">
                                                      Type: {ps.verification_type || 'programmatic'}
                                                    </span>
                                                    {ps.execution_time_ms && (
                                                      <span className="text-xs text-gray-500">
                                                        {(ps.execution_time_ms / 1000).toFixed(1)}s
                                                      </span>
                                                    )}
                                                  </div>
                                                  <span className="text-xs text-gray-500">
                                                    {isoToLocalTimestamp(
                                                      ps.timestamp || item.timestamp
                                                    )}
                                                  </span>
                                                </div>
                                                <div className="text-xs">
                                                  <div className="mb-1 font-semibold text-gray-700">
                                                    Verification Details:
                                                  </div>
                                                  <div className="space-y-0.5 text-gray-600">
                                                    <div>
                                                      • Method:{' '}
                                                      {ps.metadata?.verification_method ||
                                                        'programmatic_validation'}
                                                    </div>
                                                    <div>
                                                      • Test ID:{' '}
                                                      {ps.metadata?.test_id || taskGroup.id}
                                                    </div>
                                                    <div>• Run ID: {ps.run_id || run.id}</div>
                                                    {ps.metadata?.input_file && (
                                                      <div>
                                                        • Input:{' '}
                                                        <span className="font-mono">
                                                          {ps.metadata.input_file.split('/').pop()}
                                                        </span>
                                                      </div>
                                                    )}
                                                    {ps.metadata?.output_file && (
                                                      <div>
                                                        • Output:{' '}
                                                        <span className="font-mono">
                                                          {ps.metadata.output_file.split('/').pop()}
                                                        </span>
                                                      </div>
                                                    )}
                                                    {ps.metadata?.programmatic_details && (
                                                      <div>
                                                        • Details:{' '}
                                                        <a
                                                          href={
                                                            ps.metadata.details_share_link || '#'
                                                          }
                                                          target="_blank"
                                                          rel="noopener noreferrer"
                                                          className="inline-flex items-center gap-1 font-mono text-xs text-blue-600 hover:text-blue-800 hover:underline"
                                                        >
                                                          {ps.metadata.programmatic_details
                                                            .split('/')
                                                            .pop()}
                                                          <ExternalLink className="h-3 w-3" />
                                                        </a>
                                                      </div>
                                                    )}
                                                    {!ps.metadata?.programmatic_details &&
                                                      (ps.metadata?.details ||
                                                        ps.metadata?.reason) && (
                                                        <>
                                                          <div>• Details:</div>
                                                          <div className="ml-2 rounded bg-blue-50 p-2 text-xs leading-relaxed whitespace-pre-wrap">
                                                            <ReactMarkdown
                                                              remarkPlugins={[remarkGfm]}
                                                            >
                                                              {ps.metadata.details ||
                                                                ps.metadata.reason}
                                                            </ReactMarkdown>
                                                          </div>
                                                        </>
                                                      )}
                                                  </div>
                                                </div>
                                              </div>
                                            ))}
                                          </div>
                                        </div>
                                      );
                                    }
                                    return null;
                                  })()}

                                  {/* Show regular verifications */}
                                  {item.verifications
                                    ?.filter((v) => v.golden_score !== null || v.score !== null)
                                    .map((verification, idx) => (
                                      <div
                                        key={verification.id}
                                        className="rounded border border-indigo-100 bg-white p-2"
                                      >
                                        <div className="flex items-center justify-between">
                                          <div className="flex items-center gap-3">
                                            <span className="font-mono text-xs">
                                              Run #{idx + 1}
                                            </span>
                                            {verification.golden_score !== null &&
                                              verification.golden_score !== undefined && (
                                                <ScoreDisplay
                                                  score={verification.golden_score}
                                                  isLongcut={run.kind === 'longcut'}
                                                  label="Score"
                                                />
                                              )}
                                            <span
                                              className={`rounded px-2 py-0.5 text-xs ${
                                                verification.success
                                                  ? 'bg-green-100 text-green-800'
                                                  : 'bg-red-100 text-red-800'
                                              }`}
                                            >
                                              {verification.success ? 'Success' : 'Failed'}
                                            </span>
                                          </div>
                                          <div className="flex gap-2">
                                            {verification.share_link && (
                                              <a
                                                href={verification.share_link}
                                                target="_blank"
                                                rel="noopener noreferrer"
                                                className="flex items-center rounded border px-2 py-0.5 text-xs hover:bg-gray-50"
                                              >
                                                <Share2 className="mr-1 h-3 w-3" />
                                                Share
                                              </a>
                                            )}
                                          </div>
                                        </div>
                                        {/* Verification Reason */}
                                        {verification.golden_reason && (
                                          <div className="mt-2 text-xs">
                                            <span className="font-semibold text-gray-700">
                                              Reason:
                                            </span>
                                            <div className="mt-1 leading-relaxed text-gray-600">
                                              <p>{verification.golden_reason}</p>
                                            </div>
                                          </div>
                                        )}
                                      </div>
                                    ))}

                                  {/* Show "No verifications found" if no valid verifications exist */}
                                  {!programmaticScores.some((ps) => {
                                    const baseTaskId = taskGroup.id.replace(/_run_\d+$/, '');
                                    return ps.task_id === baseTaskId;
                                  }) &&
                                    (!item.verifications ||
                                      !item.verifications.some(
                                        (v) => v.golden_score !== null || v.score !== null
                                      )) && (
                                      <div className="rounded border border-gray-200 bg-gray-50 p-4 text-center">
                                        <div className="text-sm text-gray-500">
                                          No verifications found
                                        </div>
                                      </div>
                                    )}
                                </div>
                              </div>
                            )}

                          {/* Expanded programmatic scores - using fetched data (only for Longcut runs) */}
                          {run.kind !== 'shortcut' &&
                            expandedProgrammaticScores.has(item.id) &&
                            hasValidItemVerifications(
                              item,
                              agenticAnalyses,
                              run.kind,
                              programmaticScores,
                              taskGroup.id
                            ) && (
                              <div className="mt-2 ml-6 rounded border border-indigo-200 bg-indigo-50 p-3">
                                <div className="mb-2 text-xs font-semibold text-indigo-800">
                                  Programmatic Verification Details
                                  <span className="ml-2">
                                    (
                                    {(() => {
                                      // Extract run/trial number from item - try multiple methods
                                      let runNumber: number | null = null;
                                      if (item.index !== undefined && item.index !== null) {
                                        runNumber = item.index;
                                      }
                                      if (runNumber === null) {
                                        const parts = item.id.split('_run_');
                                        if (parts.length === 2 && parts[1]) {
                                          runNumber = parseInt(parts[1]);
                                        }
                                      }

                                      // Filter by task_id AND trial_number
                                      // Handle task ID matching - programmatic-scores endpoint uses base task ID without _run_N suffix
                                      const baseTaskId = taskGroup.id.replace(/_run_\d+$/, '');
                                      const itemScores = programmaticScores.filter((ps) => {
                                        const taskMatches = ps.task_id === baseTaskId;
                                        const trialMatches =
                                          runNumber !== null
                                            ? ps.trial_number === runNumber
                                            : false;
                                        return taskMatches && trialMatches;
                                      });
                                      return itemScores.length;
                                    })()}{' '}
                                    trial
                                    {(() => {
                                      // Extract run/trial number from item - try multiple methods
                                      let runNumber: number | null = null;
                                      if (item.index !== undefined && item.index !== null) {
                                        runNumber = item.index;
                                      }
                                      if (runNumber === null) {
                                        const parts = item.id.split('_run_');
                                        if (parts.length === 2 && parts[1]) {
                                          runNumber = parseInt(parts[1]);
                                        }
                                      }

                                      // Filter by task_id AND trial_number
                                      // Handle task ID matching - programmatic-scores endpoint uses base task ID without _run_N suffix
                                      const baseTaskId = taskGroup.id.replace(/_run_\d+$/, '');
                                      const itemScores = programmaticScores.filter((ps) => {
                                        const taskMatches = ps.task_id === baseTaskId;
                                        const trialMatches =
                                          runNumber !== null
                                            ? ps.trial_number === runNumber
                                            : false;
                                        return taskMatches && trialMatches;
                                      });
                                      return itemScores.length > 1 ? 's' : '';
                                    })()}
                                    )
                                  </span>
                                </div>
                                <div className="space-y-2">
                                  {(() => {
                                    // Extract run/trial number from item - try multiple methods
                                    let runNumber: number | null = null;
                                    if (item.index !== undefined && item.index !== null) {
                                      runNumber = item.index;
                                    }
                                    if (runNumber === null) {
                                      const parts = item.id.split('_run_');
                                      if (parts.length === 2 && parts[1]) {
                                        runNumber = parseInt(parts[1]);
                                      }
                                    }

                                    // Debug logging
                                    console.log('=== DEBUG INFO ===');
                                    console.log('Item ID:', item.id);
                                    console.log('Item index:', item.index);
                                    console.log('Extracted runNumber:', runNumber);
                                    console.log('TaskGroup ID:', taskGroup.id);
                                    console.log(
                                      'Total programmatic scores:',
                                      programmaticScores.length
                                    );
                                    console.log(
                                      'Programmatic scores task_ids:',
                                      programmaticScores.map((ps) => ps.task_id)
                                    );
                                    console.log(
                                      'Programmatic scores trial_numbers:',
                                      programmaticScores.map((ps) => ps.trial_number)
                                    );

                                    // Handle task ID matching - programmatic-scores endpoint uses base task ID without _run_N suffix
                                    const baseTaskId = taskGroup.id.replace(/_run_\d+$/, '');
                                    const filtered = programmaticScores.filter((ps) => {
                                      const taskMatches = ps.task_id === baseTaskId;
                                      const trialMatches =
                                        runNumber !== null ? ps.trial_number === runNumber : false;
                                      console.log(
                                        `Checking score: task_id="${ps.task_id}" vs baseTaskId="${baseTaskId}" | trial=${ps.trial_number} vs runNumber=${runNumber} | taskMatches=${taskMatches}, trialMatches=${trialMatches}`
                                      );
                                      return taskMatches && trialMatches;
                                    });

                                    console.log('Filtered scores:', filtered.length, filtered);
                                    return filtered;
                                  })().map((ps: any, idx: number) => (
                                    <div
                                      key={ps.trial_number || idx}
                                      className="rounded border border-indigo-100 bg-white p-2"
                                    >
                                      <div className="mb-2 flex items-center justify-between">
                                        <div className="flex items-center gap-3">
                                          <span className="font-mono text-xs">
                                            Trial #{ps.trial_number || idx + 1}
                                          </span>
                                          <span
                                            className={`text-xs font-medium ${
                                              ps.score && ps.score >= 8
                                                ? 'text-green-600'
                                                : ps.score && ps.score >= 5
                                                  ? 'text-yellow-600'
                                                  : 'text-red-600'
                                            }`}
                                          >
                                            Score: {ps.score ? ps.score.toFixed(2) : '0.00'}/10
                                          </span>
                                          <span className="text-xs text-gray-600">
                                            Type: {ps.verification_type || 'programmatic'}
                                          </span>
                                          {ps.execution_time_ms && (
                                            <span className="text-xs text-gray-500">
                                              {(ps.execution_time_ms / 1000).toFixed(1)}s
                                            </span>
                                          )}
                                        </div>
                                        <span className="text-xs text-gray-500">
                                          {isoToLocalTimestamp(ps.timestamp || item.timestamp)}
                                        </span>
                                      </div>
                                      <div className="text-xs">
                                        <div className="mb-1 font-semibold text-gray-700">
                                          Verification Details:
                                        </div>
                                        <div className="space-y-0.5 text-gray-600">
                                          <div>
                                            • Method:{' '}
                                            {ps.metadata?.verification_method ||
                                              'programmatic_validation'}
                                          </div>
                                          <div>• Test ID: {ps.task_id || taskGroup.id}</div>
                                          <div>• Run ID: {ps.run_id || item.id}</div>
                                          {ps.metadata?.input_file && (
                                            <div>
                                              • Input:{' '}
                                              <span className="font-mono">
                                                {ps.metadata.input_file.split('/').pop()}
                                              </span>
                                            </div>
                                          )}
                                          {ps.metadata?.output_file && (
                                            <div>
                                              • Output:{' '}
                                              <span className="font-mono">
                                                {ps.metadata.output_file.split('/').pop()}
                                              </span>
                                            </div>
                                          )}
                                          {ps.metadata?.programmatic_details && (
                                            <div>
                                              • Details:{' '}
                                              <a
                                                href={ps.metadata?.details_share_link || '#'}
                                                target="_blank"
                                                rel="noopener noreferrer"
                                                className="inline-flex items-center gap-1 font-mono text-xs text-blue-600 hover:text-blue-800 hover:underline"
                                              >
                                                {ps.metadata.programmatic_details.split('/').pop()}
                                                <ExternalLink className="h-3 w-3" />
                                              </a>
                                            </div>
                                          )}
                                          {!ps.metadata?.programmatic_details &&
                                            (ps.metadata?.details || ps.reason) && (
                                              <>
                                                <div>• Details:</div>
                                                <div className="ml-2 rounded bg-blue-50 p-2 text-xs leading-relaxed whitespace-pre-wrap">
                                                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                                                    {ps.metadata?.details || ps.reason}
                                                  </ReactMarkdown>
                                                </div>
                                              </>
                                            )}
                                        </div>
                                      </div>
                                    </div>
                                  ))}
                                  {programmaticScores.filter((ps) => {
                                    // Extract run/trial number from item - try multiple methods
                                    let runNumber: number | null = null;
                                    if (item.index !== undefined && item.index !== null) {
                                      runNumber = item.index;
                                    }
                                    if (runNumber === null) {
                                      const parts = item.id.split('_run_');
                                      if (parts.length === 2 && parts[1]) {
                                        runNumber = parseInt(parts[1]);
                                      }
                                    }

                                    // Filter by task_id AND trial_number
                                    const taskMatches = ps.task_id === taskGroup.id;
                                    const trialMatches =
                                      runNumber !== null ? ps.trial_number === runNumber : false;
                                    return taskMatches && trialMatches;
                                  }).length === 0 && (
                                    <div className="text-xs text-gray-500">
                                      No programmatic scores available for this{' '}
                                      {run.kind === 'longcut' ? 'run' : 'task'}.
                                    </div>
                                  )}
                                </div>
                              </div>
                            )}

                          {/* Consistent Grading Form */}
                          {selectedGradeRun === item.id && (
                            <GradingFormWrapper
                              item={item}
                              run={run}
                              taskGroup={taskGroup}
                              availableTests={availableTests}
                              fetchTestCase={fetchTestCase}
                              handleGradeSubmit={handleGradeSubmit}
                              setSelectedGradeRun={setSelectedGradeRun}
                              gradingData={gradingData}
                            />
                          )}
                        </div>
                      );
                    })
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
});

export { ConsistentUnifiedCard };
