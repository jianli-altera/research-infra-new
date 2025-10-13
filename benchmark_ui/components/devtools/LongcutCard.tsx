import { Button } from "@/components/ui/button";
import {
  ChevronDown,
  ChevronUp,
  Download,
  ExternalLink,
  FileEdit,
  RefreshCw,
} from "lucide-react";
import { useMemo, useState } from "react";
import { fetchAgenticAnalyses } from "./agenticAnalysesUtils";
import { AgenticAnalysisDisplay } from "./AgenticAnalysisDisplay";
import {
  AgenticAnalysis,
  LongcutBenchmarkRunHttp,
  LongcutRunHttp,
  LongcutTaskGroupHttp,
  MODAL_API_BASE_URL,
  ProgrammaticScore,
  TestCase,
} from "./benchmark-types";
import { LongcutVerifyRunBadge } from "./LongcutVerifyRunBadge";
import { SimpleGradingForm } from "./SimpleGradingForm";

function isoToLocalTimestamp(iso: string): string {
  // ex. Sep 14, 2025, 11:13 AM PDT
  return new Date(iso).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: true,
    timeZoneName: "short",
  });
}

function averageScoreOfTaskGroup(task_groups: LongcutTaskGroupHttp[]): number {
  let totalScore = 0;
  let scoreCount = 0;

  task_groups.forEach((task) => {
    task.runs.forEach((run) => {
      run.vfs.forEach((vf) => {
        if (vf.score !== null && vf.score !== undefined && vf.score !== -1) {
          totalScore += vf.score;
          scoreCount++;
        }
      });
    });
  });

  return scoreCount > 0 ? totalScore / scoreCount : 0;
}

interface LongcutCardProps {
  run: LongcutBenchmarkRunHttp;
  availableTests?: TestCase[];
  onGradeSubmit?: (
    taskId: string,
    runId: string,
    formData: any,
  ) => Promise<void>;
  existingGradingData?: Map<string, any>;
}

export default function LongcutCard({
  run,
  availableTests = [],
  onGradeSubmit,
  existingGradingData = new Map(),
}: LongcutCardProps) {
  const { benchmark_id } = run;
  const [isDetailsOpen, setIsDetailsOpen] = useState(false);
  const [selectedGradeRun, setSelectedGradeRun] = useState<string | null>(null);
  const [taskGroups, setTaskGroups] = useState<
    LongcutTaskGroupHttp[] | undefined
  >(run.task_groups);
  const [isLoadingDetails, setIsLoadingDetails] = useState(false);
  const [programmaticScores, setProgrammaticScores] = useState<
    ProgrammaticScore[]
  >([]);
  const [agenticAnalyses, setAgenticAnalyses] = useState<AgenticAnalysis[]>([]);
  const [expandedProgrammaticScores, setExpandedProgrammaticScores] = useState<
    Set<string>
  >(new Set());
  const [downloadingCsv, setDownloadingCsv] = useState(false);

  // No email tracking needed anymore
  const userEmail = "";

  // Handler for CSV download
  const handleDownloadCsv = async () => {
    setDownloadingCsv(true);

    try {
      const url = `${MODAL_API_BASE_URL}/runs/${benchmark_id}/task-details-csv?api_url=${encodeURIComponent(MODAL_API_BASE_URL)}`;
      const response = await fetch(url);

      if (!response.ok) {
        throw new Error("Failed to download CSV");
      }

      const blob = await response.blob();
      const downloadUrl = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = downloadUrl;
      a.download = `benchmark_${benchmark_id}_details.csv`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      window.URL.revokeObjectURL(downloadUrl);
    } catch (error) {
      console.error("Error downloading CSV:", error);
      alert("Failed to download CSV. Please try again.");
    } finally {
      setDownloadingCsv(false);
    }
  };

  // Fetch task groups details when needed
  const loadTaskGroupsDetails = async () => {
    if (taskGroups || isLoadingDetails) {
      return; // Already loaded or loading
    }

    setIsLoadingDetails(true);
    try {
      const response = await fetch(
        `${MODAL_API_BASE_URL}/runs/${benchmark_id}/longcut-details`,
      );
      if (!response.ok) {
        throw new Error("Failed to load details");
      }
      const data = await response.json();
      setTaskGroups(data.task_groups || []);
    } catch (error) {
      console.error("Failed to load task groups:", error);
    } finally {
      setIsLoadingDetails(false);
    }
  };

  // Fetch programmatic scores for this longcut run
  const fetchProgrammaticScores = async () => {
    try {
      const response = await fetch(
        `${MODAL_API_BASE_URL}/runs/${benchmark_id}/programmatic-scores`,
      );
      if (response.ok) {
        const data = await response.json();
        console.log("Programmatic scores fetched for longcut:", data);
        if (data.programmatic_scores && data.programmatic_scores.length > 0) {
          setProgrammaticScores(data.programmatic_scores);
        }
      }
    } catch (error) {
      console.error("Error fetching programmatic scores:", error);
    }
  };

  // Toggle programmatic scores display for a run
  const toggleProgrammaticScores = (runId: string) => {
    setExpandedProgrammaticScores((prev) => {
      const newSet = new Set(prev);
      if (newSet.has(runId)) {
        newSet.delete(runId);
      } else {
        newSet.add(runId);
      }
      return newSet;
    });
  };

  // Calculate aggregate stats with memoization
  const stats = useMemo(() => {
    let totalRuns = 0;
    let successRuns = 0;
    let failedRuns = 0;
    let runningRuns = 0;
    let totalVfs = 0;
    let successVfs = 0;
    let failedVfs = 0;
    let runningVfs = 0;
    let isProgrammatic = false;

    taskGroups?.forEach((taskGroup) => {
      taskGroup.runs.forEach((r) => {
        totalRuns++;
        if (r.state === "SUCCESS") successRuns++;
        else if (r.state === "FAILED" || r.state === "CRASHED") failedRuns++;
        else runningRuns++;

        if (r.vfs.some((vf) => vf.programmatic)) {
          isProgrammatic = true;
          successVfs++;
          totalVfs++;
        } else {
          r.vfs.forEach((vf) => {
            totalVfs++;
            if (vf.state === "SUCCESS") successVfs++;
            else if (vf.state === "FAILED" || vf.state === "CRASHED")
              failedVfs++;
            else runningVfs++;
          });
        }
      });
    });

    return {
      totalRuns,
      successRuns,
      failedRuns,
      runningRuns,
      totalVfs,
      successVfs,
      failedVfs,
      runningVfs,
      isProgrammatic,
    };
  }, [taskGroups]);

  const avgScore = useMemo(
    () => (taskGroups ? averageScoreOfTaskGroup(taskGroups) : 0),
    [taskGroups],
  );

  const LongcutGradingForm = ({
    taskGroup,
    r,
  }: {
    taskGroup: LongcutTaskGroupHttp;
    r: LongcutRunHttp;
  }) => {
    // Generate a unique key for this verification
    const gradingKey = `${benchmark_id}_${taskGroup.task_id}_${r.run_id}`;

    // Find test case for this task
    const testCase = availableTests.find(
      (t) => t.task_id === taskGroup.task_id,
    );

    return (
      <div className="mb-4">
        <div className="mb-2 flex items-center gap-2 text-xs font-medium">
          Grading for Run: {r.run_id}
        </div>
        <SimpleGradingForm
          taskId={gradingKey}
          onSubmit={async (formData) => {
            // Create grading data similar to shortcut runs
            const gradingData = {
              // From context
              environment: "longcut", // Longcut runs don't have target_url
              tester_name: userEmail,
              benchmark_id: benchmark_id,
              task_id: taskGroup.task_id,
              run_id: r.run_id,
              tags: testCase?.tags || [],

              // From form (convert strings to numbers)
              run_number: r.run_index + 1, // Add 1 because DB expects run_number > 0 (1-indexed) wtf?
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

            try {
              if (onGradeSubmit) {
                await onGradeSubmit(taskGroup.task_id, r.run_id, gradingData);
                setSelectedGradeRun(null);
              } else {
                throw new Error("onGradeSubmit is not defined");
              }
            } catch (error) {
              console.error("Failed to submit grading:", error);
            }
          }}
          onCancel={() => setSelectedGradeRun(null)}
          existingGrading={existingGradingData.get(gradingKey) || null}
          outputFileUrl={`${MODAL_API_BASE_URL}/files${r.output_file}`}
          testCase={testCase}
        />
      </div>
    );
  };

  return (
    <div className="rounded-lg border">
      <div className="p-4">
        <div className="flex items-start justify-between">
          <div className="space-y-2">
            <div className="flex items-center space-x-3">
              <span className="rounded bg-gray-100 px-2 py-1 font-mono text-sm">
                {benchmark_id}
              </span>
              {run.api_url && run.api_url.trim() && (
                <a
                  href={run.api_url.trim()}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-1 text-sm text-gray-600 hover:text-gray-800 hover:underline"
                >
                  <ExternalLink className="h-3 w-3" />
                  {run.api_url.trim()}
                </a>
              )}
              <span className="inline-flex items-center rounded-full bg-gray-100 px-2 py-1 text-xs font-medium">
                {run.total_runs} EC2 run(s)
              </span>
              <span className="inline-flex items-center rounded-full bg-gray-100 px-2 py-1 text-xs font-medium">
                {run.total_vals} val(s)
              </span>
            </div>
            <div className="flex items-center gap-4 text-sm text-gray-600">
              <span>
                Run Status:
                <span className="text-green-600"> {run.completed_runs} ✓</span>
                {run.failed_runs > 0 && (
                  <span className="text-red-600"> | {run.failed_runs} ✗</span>
                )}
                {run.running_runs > 0 && (
                  <span className="text-blue-600"> | {run.running_runs} ⟳</span>
                )}{" "}
                | {run.total_runs} Total
              </span>
              <span>
                Vals Status:
                <span className="text-green-600"> {run.completed_runs} ✓</span>
                {stats.failedVfs > 0 && (
                  <span className="text-red-600"> | {stats.failedVfs} ✗</span>
                )}
                {run.verifying_runs > 0 && (
                  <span className="text-blue-600">
                    {" "}
                    | {run.verifying_runs} ⟳
                  </span>
                )}{" "}
                | {run.total_vals} Total
              </span>
            </div>
          </div>
          <div className="flex flex-col items-end gap-2">
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={async () => {
                  if (!isDetailsOpen) {
                    // Load details and programmatic scores when opening
                    await Promise.all([
                      loadTaskGroupsDetails(),
                      fetchProgrammaticScores(),
                      (async () => {
                        const analyses =
                          await fetchAgenticAnalyses(benchmark_id);
                        if (analyses.length > 0) {
                          setAgenticAnalyses(analyses);
                        }
                      })(),
                    ]);
                  }
                  setIsDetailsOpen(!isDetailsOpen);
                }}
                disabled={isLoadingDetails}
              >
                {isLoadingDetails ? (
                  <>Loading...</>
                ) : isDetailsOpen ? (
                  <>
                    Hide Details <ChevronUp className="ml-1 h-3 w-3" />
                  </>
                ) : (
                  <>
                    View Details <ChevronDown className="ml-1 h-3 w-3" />
                  </>
                )}
              </Button>

              {/* Download CSV Report button */}
              <Button
                variant="outline"
                size="sm"
                onClick={handleDownloadCsv}
                disabled={downloadingCsv}
              >
                {downloadingCsv ? (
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
            </div>
            <div className="text-xs text-gray-500">
              {isoToLocalTimestamp(run.timestamp)}
            </div>
          </div>
        </div>
      </div>
      {/* Expanded details section */}
      {isDetailsOpen && (
        <div className="rounded bg-gray-50 p-3">
          <div className="mb-2 flex items-center gap-2 text-sm font-medium">
            Longcut Benchmark Details:
            {stats.successVfs > 0 && !stats.isProgrammatic && (
              <span
                className={`inline-flex items-center rounded-full px-2 py-1 text-xs font-medium ${
                  avgScore >= 8
                    ? "bg-green-100 text-green-800"
                    : avgScore >= 5
                      ? "bg-yellow-100 text-yellow-800"
                      : "bg-red-100 text-red-800"
                }`}
              >
                Avg Score: {avgScore.toFixed(2)}
              </span>
            )}
            {stats.isProgrammatic && (
              <span className="inline-flex items-center rounded-full bg-purple-100 px-2 py-1 text-xs font-medium">
                Avg. Prog: {avgScore.toFixed(2)}
              </span>
            )}
          </div>
          {isLoadingDetails ? (
            <div className="p-4 text-sm text-gray-600">
              Loading task details...
            </div>
          ) : !taskGroups || taskGroups.length === 0 ? (
            <div className="p-4 text-sm text-gray-600">
              No task groups available
            </div>
          ) : (
            taskGroups.map((taskGroup) => (
              <div
                key={taskGroup.task_id}
                className="border border-purple-200 bg-white p-2"
              >
                <div className="mb-1 flex flex-row items-center gap-2">
                  <span className="font-mono text-sm">{taskGroup.task_id}</span>
                </div>
                <div className="space-y-1">
                  {taskGroup.runs.map((r) => (
                    <div key={r.run_id}>
                      <div className="ml-4 flex flex-row justify-between text-sm">
                        <div className="flex flex-row items-center">
                          <span className="font-mono text-xs">{r.run_id}</span>
                          <span
                            className={`ml-2 rounded px-1 py-0.5 text-xs ${
                              r.state === "SUCCESS"
                                ? "bg-green-100 text-green-800"
                                : r.state === "FAILED" || r.state === "CRASHED"
                                  ? "bg-red-100 text-red-800"
                                  : "bg-blue-100 text-blue-800"
                            }`}
                          >
                            {r.state}
                          </span>
                          {/* avg val of run */}
                          {r.vfs.length > 0 &&
                            !stats.isProgrammatic &&
                            (() => {
                              const scores = r.vfs
                                .map((vf) => vf.score)
                                .filter(
                                  (score): score is number =>
                                    score !== null &&
                                    score !== undefined &&
                                    score !== -1,
                                );
                              const avgScore =
                                scores.length > 0
                                  ? scores.reduce(
                                      (sum, score) => sum + score,
                                      0,
                                    ) / scores.length
                                  : null;

                              return avgScore !== null ? (
                                <span className="ml-2 text-xs text-gray-600">
                                  Avg:{" "}
                                  <span
                                    className={`rounded px-1 py-0.5 text-xs ${
                                      avgScore >= 8
                                        ? "bg-green-100 text-green-800"
                                        : avgScore >= 5
                                          ? "bg-yellow-100 text-yellow-800"
                                          : "bg-red-100 text-red-800"
                                    }`}
                                  >
                                    {avgScore.toFixed(1)}
                                  </span>
                                </span>
                              ) : null;
                            })()}
                          {/* individual vals */}
                          {r.vfs.length > 0 && !stats.isProgrammatic && (
                            <span className="ml-2 text-xs text-gray-600">
                              {r.vfs.length} verification
                              {r.vfs.length > 1 ? "s" : ""}:
                              {r.vfs.map((vf) => (
                                <span key={vf.verify_id} className="ml-1">
                                  <LongcutVerifyRunBadge verification={vf} />
                                </span>
                              ))}
                            </span>
                          )}
                          {stats.isProgrammatic && r.vfs.length > 0 && (
                            <>
                              <span className="ml-2 text-xs text-gray-600">
                                Programmatic:&nbsp;
                                <LongcutVerifyRunBadge
                                  verification={r.vfs[0]}
                                />
                              </span>
                              {/* Show programmatic scores button if available */}
                              {(() => {
                                const runScores = programmaticScores.filter(
                                  (s) => s.task_id === taskGroup.task_id,
                                );
                                if (runScores.length > 0) {
                                  const avgProgScore =
                                    runScores.reduce(
                                      (sum, s) => sum + s.score,
                                      0,
                                    ) / runScores.length;
                                  return (
                                    <button
                                      onClick={() =>
                                        toggleProgrammaticScores(r.run_id)
                                      }
                                      className={`ml-2 flex items-center gap-1 rounded px-2 py-1 text-xs font-medium transition-opacity hover:opacity-80 ${
                                        avgProgScore >= 8
                                          ? "bg-blue-100 text-blue-800"
                                          : avgProgScore >= 5
                                            ? "bg-indigo-100 text-indigo-800"
                                            : "bg-purple-100 text-purple-800"
                                      }`}
                                    >
                                      Details: {avgProgScore.toFixed(1)}/10
                                      {expandedProgrammaticScores.has(
                                        r.run_id,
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
                            </>
                          )}
                        </div>
                        <div className="flex items-center gap-2 text-xs text-gray-600">
                          {onGradeSubmit && r.vfs.length > 0 && (
                            <Button
                              variant="outline"
                              size="sm"
                              className="h-6 px-2 text-xs"
                              onClick={() =>
                                setSelectedGradeRun(
                                  selectedGradeRun === r.run_id
                                    ? null
                                    : r.run_id,
                                )
                              }
                            >
                              <FileEdit className="mr-1 h-3 w-3" />
                              {selectedGradeRun === r.run_id
                                ? "Hide Grade"
                                : "Grade"}
                            </Button>
                          )}
                          {/* get output file button */}
                          <a
                            href={`${MODAL_API_BASE_URL}/files/benchmark_runs/${benchmark_id}/${taskGroup.task_id}/${r.run_id}/run.json`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="flex items-center"
                          >
                            <ExternalLink className="mr-2 h-4 w-4" />
                            Logs
                          </a>
                          <a
                            href={`https://smith.langchain.com/o/41811a76-9a59-4ac5-8510-83250ff90014/projects/p/58287e7b-8026-4886-89df-97f92d61024c?searchModel=%7B%22filter%22%3A%22and%28eq%28is_root%2C+true%29%2C+and%28eq%28metadata_key%2C+%5C%22client_id%5C%22%29%2C+eq%28metadata_value%2C+%5C%22${r.run_id}%5C%22%29%29%29%22%7D&columnVisibilityModel=%7B%22feedback_stats%22%3Afalse%2C%22reference_example%22%3Afalse%2C%22inputs%22%3Atrue%2C%22outputs%22%3Atrue%2C%22error%22%3Atrue%2C%22start_time%22%3Atrue%2C%22latency%22%3Atrue%2C%22in_dataset%22%3Afalse%2C%22last_queued_at%22%3Afalse%2C%22total_tokens%22%3Atrue%2C%22total_cost%22%3Afalse%2C%22first_token_time%22%3Atrue%2C%22tags%22%3Afalse%2C%22metadata%22%3Atrue%2C%22reference_example_id%22%3Afalse%7D&timeModel=%7B%22duration%22%3A%227d%22%7D`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="flex items-center"
                          >
                            <ExternalLink className="mr-2 h-4 w-4" />
                            Trace
                          </a>
                          <a
                            href={`${MODAL_API_BASE_URL}/files/benchmark_runs/${benchmark_id}/${taskGroup.task_id}/${r.run_id}/output.xlsx`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="flex items-center"
                          >
                            <ExternalLink className="mr-2 h-4 w-4" />
                            Output
                          </a>
                          <span>
                            {r.timestamp
                              ? isoToLocalTimestamp(r.timestamp)
                              : ""}
                          </span>
                        </div>
                      </div>

                      {/* Show grading form for this run */}
                      {selectedGradeRun === r.run_id && onGradeSubmit && (
                        <div className="mt-2 ml-8 rounded border border-gray-200 bg-white p-3">
                          <LongcutGradingForm taskGroup={taskGroup} r={r} />
                        </div>
                      )}

                      {/* Programmatic Scores Section - Expandable */}
                      {(() => {
                        const runScores = programmaticScores.filter(
                          (s) => s.task_id === taskGroup.task_id,
                        );
                        if (
                          runScores.length > 0 &&
                          expandedProgrammaticScores.has(r.run_id)
                        ) {
                          return (
                            <div className="mt-3 ml-8 rounded border border-indigo-200 bg-indigo-50 p-3">
                              <div className="mb-2 flex items-center">
                                <span className="text-xs font-semibold text-indigo-800">
                                  Programmatic Verification Details (
                                  {runScores.length} trial
                                  {runScores.length > 1 ? "s" : ""})
                                </span>
                              </div>
                              <div className="space-y-2">
                                {runScores.map((score, idx) => (
                                  <div
                                    key={idx}
                                    className="rounded border border-indigo-100 bg-white p-2"
                                  >
                                    <div className="flex items-center justify-between">
                                      <div className="flex items-center gap-3">
                                        <span className="font-mono text-xs">
                                          Trial #{score.trial_number}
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
                                            Type: {score.verification_type}
                                          </span>
                                        )}
                                        {score.execution_time_ms && (
                                          <span className="text-xs text-gray-500">
                                            {(
                                              score.execution_time_ms / 1000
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
                                          {score.metadata.test_id && (
                                            <div className="pl-2">
                                              • Test ID:{" "}
                                              <span className="font-mono">
                                                {score.metadata.test_id}
                                              </span>
                                            </div>
                                          )}
                                          {score.metadata.input_file && (
                                            <div className="pl-2">
                                              • Input:{" "}
                                              <span className="font-mono text-xs">
                                                {score.metadata.input_file
                                                  .split("/")
                                                  .pop()}
                                              </span>
                                            </div>
                                          )}
                                          {score.metadata.output_file && (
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
                                              <a
                                                href={
                                                  score.metadata
                                                    .details_share_link
                                                }
                                                target="_blank"
                                                rel="noopener noreferrer"
                                                className="inline-flex items-center gap-1 font-mono text-xs text-blue-600 hover:text-blue-800 hover:underline"
                                              >
                                                {score.metadata.programmatic_details
                                                  .split("/")
                                                  .pop()}
                                                <ExternalLink className="h-3 w-3" />
                                              </a>
                                            </div>
                                          )}
                                        </div>
                                      </div>
                                    )}
                                    {/* Fallback to ranges_compared if metadata is not available */}
                                    {!score.metadata &&
                                      score.ranges_compared &&
                                      score.ranges_compared.length > 0 && (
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
                                                  • {range.range || range}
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

                      {/* Agentic Analysis Section - Show when programmatic scores are expanded */}
                      {(() => {
                        const runScores = programmaticScores.filter(
                          (s) => s.task_id === taskGroup.task_id,
                        );
                        if (
                          runScores.length > 0 &&
                          expandedProgrammaticScores.has(r.run_id)
                        ) {
                          return (
                            <AgenticAnalysisDisplay
                              analyses={agenticAnalyses}
                              taskId={taskGroup.task_id}
                            />
                          );
                        }
                        return null;
                      })()}
                    </div>
                  ))}
                </div>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
