'use client';

import { ConsistentUnifiedCard } from '@/components/devtools/ConsistentUnifiedCard';
import { SimpleGradingForm } from '@/components/devtools/SimpleGradingForm';
import type { TestCase } from '@/components/devtools/benchmark-types';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle
} from '@/components/ui/dialog';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger
} from '@/components/ui/dropdown-menu';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import type { UnifiedRun, UnifiedVerification } from '@/lib/types/unified-types';
import { computeAverageProgrammaticScore } from '@/lib/utils';
import {
  ChevronDown,
  ChevronUp,
  Download,
  ExternalLink,
  FileEdit,
  FileSpreadsheet,
  MoreHorizontal,
  RefreshCw,
  Share2,
  Video,
  X
} from 'lucide-react';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { memo, useMemo, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

// Modal API base URL (from existing code)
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

// Component for verification badge (matches LongcutVerifyRunBadge exactly)
function VerificationBadge({
  verification,
  isLongcut = false
}: {
  verification: UnifiedVerification;
  isLongcut?: boolean;
}) {
  const score = verification.score ?? verification.golden_score;

  // Determine badge color based on score or state (matches LongcutVerifyRunBadge exactly)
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

  // Determine badge display text (matches LongcutVerifyRunBadge logic)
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

// Old UnifiedCard component - replaced by ConsistentUnifiedCard
// Keeping this for reference but not using it
function OldUnifiedCard({
  run,
  availableTests,
  gradingData,
  setGradingData
}: {
  run: UnifiedRun;
  availableTests: TestCase[];
  gradingData: Map<string, any>;
  setGradingData: React.Dispatch<React.SetStateAction<Map<string, any>>>;
}) {
  const [isDetailsOpen, setIsDetailsOpen] = useState(false);
  const [selectedGradeRun, setSelectedGradeRun] = useState<string | null>(null);
  const [expandedProgrammaticScores, setExpandedProgrammaticScores] = useState<Set<string>>(
    new Set()
  );
  const [expandedVerifications, setExpandedVerifications] = useState<Set<string>>(new Set());
  const [expandedErrors, setExpandedErrors] = useState<Set<string>>(new Set());

  const toggleProgrammaticScores = (runId: string) => {
    setExpandedProgrammaticScores((prev) => {
      const next = new Set(prev);
      if (next.has(runId)) {
        next.delete(runId);
      } else {
        next.add(runId);
      }
      return next;
    });
  };

  const toggleVerificationExpansion = (runId: string) => {
    setExpandedVerifications((prev) => {
      const next = new Set(prev);
      if (next.has(runId)) {
        next.delete(runId);
      } else {
        next.add(runId);
      }
      return next;
    });
  };

  const toggleErrorExpansion = (runId: string) => {
    setExpandedErrors((prev) => {
      const next = new Set(prev);
      if (next.has(runId)) {
        next.delete(runId);
      } else {
        next.add(runId);
      }
      return next;
    });
  };

  // Calculate metrics
  const totalRuns = run.groups.reduce((sum, group) => sum + group.items.length, 0);
  const completedRuns = run.groups.reduce(
    (sum, group) => sum + group.items.filter((item) => item.state === 'SUCCESS').length,
    0
  );
  const failedRuns = run.groups.reduce(
    (sum, group) =>
      sum +
      group.items.filter((item) => item.state === 'FAILED' || item.state === 'CRASHED').length,
    0
  );
  const runningRuns = run.groups.reduce(
    (sum, group) => sum + group.items.filter((item) => item.state === 'running').length,
    0
  );
  const verifyingRuns = run.groups.reduce(
    (sum, group) => sum + group.items.filter((item) => item.state === 'verifying').length,
    0
  );
  // Calculate total validations with fallback logic - only count verifications from successful runs
  const calculatedTotalVals = run.groups.reduce(
    (sum, group) =>
      sum +
      group.items.reduce(
        (itemSum, item) =>
          itemSum + (item.state === 'SUCCESS' ? item.verifications?.length || 0 : 0),
        0
      ),
    0
  );

  // Use the calculated value if available, otherwise fall back to the run's total_validations field
  const totalVals = calculatedTotalVals > 0 ? calculatedTotalVals : run.total_validations || 0;

  // Calculate overall average score
  const { avgScore, isProgrammatic } = computeAverageProgrammaticScore(run, [], {
    includeVerifications: true,
    scaleFactor: 10
  });

  return (
    <div className="rounded-lg border">
      <div className="p-4">
        <div className="flex items-start justify-between">
          <div className="space-y-2">
            <div className="flex items-center space-x-3">
              <span className="rounded bg-gray-100 px-2 py-1 font-mono text-sm">{run.id}</span>

              {/* Username display */}
              {(() => {
                console.log('Debug - run.meta:', run.meta, 'username:', run.meta?.username);
                return (
                  run.meta?.username && (
                    <span className="rounded bg-blue-100 px-2 py-1 text-xs font-medium text-blue-800">
                      {run.meta.username}
                    </span>
                  )
                );
              })()}

              {/* Type indicator badge */}
              <span
                className={`rounded-full px-2 py-1 text-xs font-medium ${
                  run.kind === 'shortcut'
                    ? 'bg-blue-100 text-blue-800'
                    : 'bg-purple-100 text-purple-800'
                }`}
              >
                {run.kind === 'shortcut' ? 'Shortcut' : 'Longcut'}
              </span>

              {/* URL display - different for each type */}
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

              {/* PR Link for Shortcut */}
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

              <span className="inline-flex items-center rounded-full bg-gray-100 px-2 py-1 text-xs font-medium">
                {totalRuns} {run.kind === 'longcut' ? 'EC2 run(s)' : 'run(s)'}
              </span>
              <span className="inline-flex items-center rounded-full bg-gray-100 px-2 py-1 text-xs font-medium">
                {totalVals} val{totalVals !== 1 ? 's' : ''}
              </span>
            </div>
            <div className="flex items-center gap-4 text-sm text-gray-600">
              <span>
                Run Status:
                <span className="text-green-600"> {completedRuns} ✓</span>
                {failedRuns > 0 && <span className="text-red-600"> | {failedRuns} ×</span>}
                {runningRuns > 0 && (
                  <span className="text-blue-600"> | {runningRuns} ↻</span>
                )} | {totalRuns} Total
              </span>
              <span>
                Validation Status:
                <span className="text-green-600"> {completedRuns} ✓</span>
                {verifyingRuns > 0 && (
                  <span className="text-purple-600"> | {verifyingRuns} ⟳</span>
                )}{' '}
                | {totalVals} Total
              </span>
            </div>
          </div>
          <div className="flex flex-col items-end gap-2">
            <div className="flex gap-2">
              <button
                className="flex items-center rounded border px-3 py-1 text-sm hover:bg-gray-50"
                onClick={() => setIsDetailsOpen(!isDetailsOpen)}
              >
                {isDetailsOpen ? (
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
              {/* Reverify button - Shortcut only, when no tasks are running */}
              {run.kind === 'shortcut' && runningRuns === 0 && (
                <button
                  className="rounded border px-3 py-1 text-sm hover:bg-gray-50"
                  onClick={() => alert('Reverify would trigger re-running verifications')}
                >
                  Reverify
                </button>
              )}
            </div>
            <div className="text-xs text-gray-500">{isoToLocalTimestamp(run.timestamp)}</div>
          </div>
        </div>
      </div>

      {/* Expanded details section */}
      {isDetailsOpen && (
        <div className="rounded bg-gray-50 p-1.5">
          <div className="mb-0.5 flex items-center gap-1 text-xs font-medium">
            {run.kind === 'longcut' ? 'Longcut' : 'Shortcut'} Benchmark Details:
            {avgScore > 0 && !isProgrammatic && (
              <span
                className={`inline-flex items-center rounded-full px-2 py-1 text-xs font-medium ${
                  avgScore >= 8
                    ? 'bg-green-100 text-green-800'
                    : avgScore >= 5
                      ? 'bg-yellow-100 text-yellow-800'
                      : 'bg-red-100 text-red-800'
                }`}
              >
                Avg Score: {avgScore.toFixed(2)}
              </span>
            )}
            {isProgrammatic && (
              <span className="inline-flex items-center rounded-full bg-purple-100 px-2 py-1 text-xs font-medium">
                Avg. Prog: {avgScore.toFixed(2)}
              </span>
            )}
          </div>

          {/* Task groups */}
          {run.groups.length === 0 ? (
            <div className="p-1 text-xs text-gray-500 italic">
              No task data available yet. The benchmark may still be initializing.
            </div>
          ) : null}
          {run.groups.map((taskGroup) => (
            <div
              key={taskGroup.id}
              className={`mb-1 border bg-white p-1 ${run.kind === 'shortcut' ? 'border-blue-200' : 'border-purple-200'}`}
            >
              <div className="mb-0 flex flex-row items-center gap-1">
                <span className="font-mono text-xs">{taskGroup.id}</span>
                {run.kind === 'shortcut' && taskGroup.items.length > 1 && (
                  <span className="text-xs text-gray-500">
                    ({taskGroup.items.length} run{taskGroup.items.length > 1 ? 's' : ''})
                  </span>
                )}
              </div>
              <div className="space-y-1">
                {taskGroup.items.map((item) => {
                  // Calculate average score for this item
                  const itemScores: number[] = [];
                  if (item.verifications) {
                    item.verifications.forEach((v) => {
                      const score = v.score ?? v.golden_score;
                      if (score !== undefined && score !== null) {
                        itemScores.push(score);
                      }
                    });
                  }
                  if (item.programmatic_score) {
                    if (item.programmatic_score.score !== undefined) {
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
                      className={
                        run.kind === 'shortcut' ? 'mb-0.5 rounded border bg-white p-1.5' : ''
                      }
                    >
                      <div
                        className={`${run.kind === 'longcut' ? 'ml-3' : ''} flex flex-row justify-between text-xs`}
                      >
                        <div className="flex flex-row items-center">
                          <span className="font-mono text-xs">{item.id}</span>
                          <span
                            className={`ml-2 rounded px-1 py-0.5 text-xs ${
                              item.state === 'SUCCESS'
                                ? 'bg-green-100 text-green-800'
                                : item.state === 'FAILED' || item.state === 'CRASHED'
                                  ? 'bg-red-100 text-red-800'
                                  : item.state === 'running'
                                    ? 'flex items-center bg-orange-100 text-orange-800'
                                    : item.state === 'verifying'
                                      ? 'flex items-center bg-purple-100 text-purple-800'
                                      : 'bg-orange-100 text-orange-800'
                            }`}
                          >
                            {item.state === 'running' ? (
                              <>
                                <RefreshCw className="mr-1 h-3 w-3 animate-spin" />
                                Running
                              </>
                            ) : item.state === 'verifying' ? (
                              <>
                                <RefreshCw className="mr-1 h-3 w-3 animate-spin" />
                                Verifying
                              </>
                            ) : (
                              item.state
                            )}
                          </span>

                          {/* For Longcut: Show inline programmatic scores */}
                          {run.kind === 'longcut' &&
                            item.verifications &&
                            item.verifications.length > 0 && (
                              <>
                                <span className="ml-2 text-xs text-gray-600">
                                  Programmatic:&nbsp;
                                  <VerificationBadge
                                    verification={item.verifications[0]}
                                    isLongcut={run.kind === 'longcut'}
                                  />
                                </span>
                                {/* Show expandable details button only if we have valid scores */}
                                {item.verifications[0].score !== -1 &&
                                  item.verifications[0].score !== null &&
                                  item.verifications[0].score !== undefined && (
                                    <button
                                      onClick={() => toggleProgrammaticScores(item.id)}
                                      className={`ml-2 flex items-center gap-1 rounded px-2 py-1 text-xs font-medium transition-opacity hover:opacity-80 ${
                                        itemAvgScore && itemAvgScore >= 8
                                          ? 'bg-blue-100 text-blue-800'
                                          : itemAvgScore && itemAvgScore >= 5
                                            ? 'bg-indigo-100 text-indigo-800'
                                            : 'bg-purple-100 text-purple-800'
                                      }`}
                                    >
                                      Details: {itemAvgScore ? itemAvgScore.toFixed(1) : '0.0'}/10
                                      {expandedProgrammaticScores.has(item.id) ? (
                                        <ChevronUp className="h-3 w-3" />
                                      ) : (
                                        <ChevronDown className="h-3 w-3" />
                                      )}
                                    </button>
                                  )}
                              </>
                            )}

                          {/* For Shortcut: Show different info based on type */}
                          {run.kind === 'shortcut' && (
                            <>
                              {/* Time display */}
                              {item.total_time_ms && (
                                <span className="ml-2 text-xs text-gray-600">
                                  {(item.total_time_ms / 1000).toFixed(1)}s
                                </span>
                              )}

                              {/* Programmatic score for Shortcut - both simple badge and details button */}
                              {item.programmatic_score && (
                                <>
                                  <span className="ml-2 rounded bg-blue-100 px-2 py-1 text-xs font-medium text-blue-800">
                                    P: {item.programmatic_score.score.toFixed(1)}/10
                                  </span>
                                  <button
                                    onClick={() => toggleProgrammaticScores(item.id)}
                                    className={`ml-2 flex items-center gap-1 rounded px-2 py-1 text-xs font-medium transition-opacity hover:opacity-80 ${
                                      item.programmatic_score.score >= 0.8
                                        ? 'bg-blue-100 text-blue-800'
                                        : item.programmatic_score.score >= 0.5
                                          ? 'bg-indigo-100 text-indigo-800'
                                          : 'bg-purple-100 text-purple-800'
                                    }`}
                                  >
                                    Details: {(item.programmatic_score.score * 10).toFixed(1)}/10
                                    {expandedProgrammaticScores.has(item.id) ? (
                                      <ChevronUp className="h-3 w-3" />
                                    ) : (
                                      <ChevronDown className="h-3 w-3" />
                                    )}
                                  </button>
                                </>
                              )}

                              {/* Verification results button for non-programmatic */}
                              {item.verifications &&
                                item.verifications.length > 0 &&
                                !item.programmatic_score && (
                                  <button
                                    onClick={() => toggleVerificationExpansion(item.id)}
                                    className={`ml-2 flex items-center gap-1 rounded px-2 py-1 text-xs font-medium transition-opacity hover:opacity-80 ${(() => {
                                      const avgScore =
                                        item.verifications.reduce(
                                          (sum, v) => sum + (v.golden_score || 0),
                                          0
                                        ) / item.verifications.length;
                                      return avgScore >= 0.8
                                        ? 'bg-green-100 text-green-800'
                                        : avgScore >= 0.5
                                          ? 'bg-yellow-100 text-yellow-800'
                                          : 'bg-red-100 text-red-800';
                                    })()}`}
                                  >
                                    ✓ {item.verifications.length}/
                                    {item.num_verification_runs || item.verifications.length} Vals,
                                    Average{' '}
                                    {(
                                      (item.verifications.reduce(
                                        (sum, v) => sum + (v.golden_score || 0),
                                        0
                                      ) /
                                        item.verifications.length) *
                                      10
                                    ).toFixed(1)}
                                    {expandedVerifications.has(item.id) ? (
                                      <ChevronUp className="h-3 w-3" />
                                    ) : (
                                      <ChevronDown className="h-3 w-3" />
                                    )}
                                  </button>
                                )}

                              {/* Console errors button */}
                              {item.console_errors && item.console_errors.length > 0 && (
                                <button
                                  onClick={() => toggleErrorExpansion(item.id)}
                                  className="ml-2 flex items-center gap-1 rounded bg-orange-100 px-2 py-1 text-xs font-medium text-orange-800 transition-colors hover:bg-orange-200"
                                >
                                  ⚠️ {item.console_errors.length} error
                                  {item.console_errors.length > 1 ? 's' : ''}
                                  {expandedErrors.has(item.id) ? (
                                    <ChevronUp className="h-3 w-3" />
                                  ) : (
                                    <ChevronDown className="h-3 w-3" />
                                  )}
                                </button>
                              )}
                            </>
                          )}
                        </div>
                        <div className="flex items-center gap-2 text-xs text-gray-600">
                          {/* Share button for Shortcut runs */}
                          {run.kind === 'shortcut' && item.share_link && (
                            <a
                              href={item.share_link}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="flex items-center rounded border px-2 py-1 text-xs hover:bg-gray-50"
                            >
                              <Share2 className="mr-1 h-3 w-3" />
                              Share
                            </a>
                          )}

                          {/* Dropdown menu for Shortcut runs */}
                          {run.kind === 'shortcut' &&
                            (item.modal_url || item.output_file || item.video_file) && (
                              <DropdownMenu>
                                <DropdownMenuTrigger asChild>
                                  <button className="rounded border px-2 py-1 text-xs hover:bg-gray-50">
                                    <MoreHorizontal className="h-4 w-4" />
                                  </button>
                                </DropdownMenuTrigger>
                                <DropdownMenuContent align="end">
                                  {item.modal_url && (
                                    <DropdownMenuItem asChild>
                                      <a
                                        href={item.modal_url}
                                        target="_blank"
                                        rel="noopener noreferrer"
                                      >
                                        <ExternalLink className="mr-2 h-4 w-4" />
                                        Logs
                                      </a>
                                    </DropdownMenuItem>
                                  )}
                                  {item.output_file && (
                                    <DropdownMenuItem asChild>
                                      <a
                                        href={`${MODAL_API_BASE_URL}/files${item.output_file.replace('/data/', '/')}`}
                                        target="_blank"
                                        rel="noopener noreferrer"
                                      >
                                        <FileSpreadsheet className="mr-2 h-4 w-4" />
                                        Output
                                      </a>
                                    </DropdownMenuItem>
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

                          {/* Grade button */}
                          {item.verifications && item.verifications.length > 0 && (
                            <button
                              className="flex items-center rounded border px-2 py-1 text-xs hover:bg-gray-50"
                              onClick={() =>
                                setSelectedGradeRun(selectedGradeRun === item.id ? null : item.id)
                              }
                            >
                              <FileEdit className="mr-1 h-3 w-3" />
                              {selectedGradeRun === item.id ? 'Hide Grade' : 'Grade'}
                            </button>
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
                                href={`https://smith.langchain.com/trace/${item.id}`}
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
                        </div>
                      </div>

                      {/* Expanded Console Errors for Shortcut */}
                      {run.kind === 'shortcut' &&
                        item.console_errors &&
                        item.console_errors.length > 0 &&
                        expandedErrors.has(item.id) && (
                          <div className="mt-2 ml-8 rounded border border-orange-200 bg-orange-50 p-2">
                            <div className="mb-1 flex items-center">
                              <span className="text-xs font-semibold text-orange-800">
                                Console Errors ({item.console_errors.length})
                              </span>
                            </div>
                            <div className="max-h-32 space-y-0.5 overflow-y-auto">
                              {item.console_errors.map((error, idx) => (
                                <div
                                  key={idx}
                                  className="rounded border border-orange-100 bg-white p-0.5 font-mono text-xs text-orange-700"
                                >
                                  [{idx + 1}] {error}
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                      {/* Expanded Verification Results for Shortcut */}
                      {run.kind === 'shortcut' &&
                        item.verifications &&
                        item.verifications.length > 0 &&
                        expandedVerifications.has(item.id) && (
                          <div className="mt-3 ml-8 rounded border border-blue-200 bg-blue-50 p-3">
                            <div className="mb-2 flex items-center">
                              <span className="text-xs font-semibold text-blue-800">
                                Validation Results ({item.verifications.length}/
                                {item.num_verification_runs || item.verifications.length} trials)
                              </span>
                            </div>
                            <div className="space-y-2">
                              {item.verifications.map((verification, idx) => (
                                <div
                                  key={verification.id}
                                  className="rounded border border-blue-100 bg-white p-2"
                                >
                                  <div className="flex items-center justify-between">
                                    <div className="flex items-center gap-3">
                                      <span className="font-mono text-xs">Run #{idx + 1}</span>
                                      {verification.golden_score !== null &&
                                        verification.golden_score !== undefined && (
                                          <span
                                            className={`rounded px-2 py-0.5 text-xs font-medium ${
                                              verification.golden_score >= 0.8
                                                ? 'bg-green-100 text-green-800'
                                                : verification.golden_score >= 0.5
                                                  ? 'bg-yellow-100 text-yellow-800'
                                                  : 'bg-red-100 text-red-800'
                                            }`}
                                          >
                                            Score:{' '}
                                            {run.kind === 'longcut'
                                              ? verification.golden_score?.toFixed(1)
                                              : (verification.golden_score * 10).toFixed(1)}
                                            /10
                                          </span>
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
                                      <span className="font-semibold text-gray-700">Reason:</span>
                                      <div className="mt-1 leading-relaxed text-gray-600">
                                        <p>{verification.golden_reason}</p>
                                      </div>
                                    </div>
                                  )}
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                      {/* Expanded Programmatic Scores for Shortcut */}
                      {run.kind === 'shortcut' &&
                        item.programmatic_score &&
                        expandedProgrammaticScores.has(item.id) && (
                          <div className="mt-3 rounded border border-indigo-200 bg-indigo-50 p-3">
                            <div className="mb-2 flex items-center">
                              <span className="text-xs font-semibold text-indigo-800">
                                Programmatic Verification Details (1 trial)
                              </span>
                            </div>
                            <div className="space-y-2">
                              <div className="rounded border border-indigo-100 bg-white p-2">
                                <div className="flex items-center justify-between">
                                  <div className="flex items-center gap-3">
                                    <span className="font-mono text-xs">Trial #1</span>
                                    <span
                                      className={`rounded px-2 py-0.5 text-xs font-medium ${
                                        item.programmatic_score.score >= 0.8
                                          ? 'bg-green-100 text-green-800'
                                          : item.programmatic_score.score >= 0.5
                                            ? 'bg-yellow-100 text-yellow-800'
                                            : 'bg-red-100 text-red-800'
                                      }`}
                                    >
                                      Score: {(item.programmatic_score.score * 10).toFixed(1)}/10
                                    </span>
                                    {item.programmatic_score.verification_type && (
                                      <span className="text-xs text-gray-600">
                                        Type: {item.programmatic_score.verification_type}
                                      </span>
                                    )}
                                    {item.programmatic_score.execution_time_ms && (
                                      <span className="text-xs text-gray-500">
                                        {(item.programmatic_score.execution_time_ms / 1000).toFixed(
                                          1
                                        )}
                                        s
                                      </span>
                                    )}
                                  </div>
                                  <span className="text-xs text-gray-500">
                                    {isoToLocalTimestamp(item.programmatic_score.timestamp)}
                                  </span>
                                </div>
                                {/* Display metadata information */}
                                {item.programmatic_score.metadata && (
                                  <div className="mt-2 text-xs">
                                    <span className="font-semibold text-gray-700">
                                      Verification Details:
                                    </span>
                                    <div className="mt-1 space-y-1 text-gray-600">
                                      {Object.entries(item.programmatic_score.metadata).map(
                                        ([key, value]) => (
                                          <div key={key} className="pl-2">
                                            • {key.replace(/_/g, ' ')}:{' '}
                                            <span className="font-mono">{String(value)}</span>
                                          </div>
                                        )
                                      )}
                                    </div>
                                  </div>
                                )}
                              </div>
                            </div>
                          </div>
                        )}

                      {/* Grading Form */}
                      {selectedGradeRun === item.id && (
                        <div className="mt-3 ml-8 rounded border border-gray-200 bg-white p-3">
                          <SimpleGradingForm
                            taskId={`${run.id}_${taskGroup.id}_${item.id}`}
                            onSubmit={async (formData) => {
                              // Create grading data
                              const gradingData = {
                                environment: run.kind,
                                tester_name: 'demo_user@example.com',
                                benchmark_id: run.id,
                                task_id: taskGroup.id,
                                run_id: item.id,
                                run_number: item.index || 1,
                                tags: [],
                                // Convert form data
                                tabs_graded: parseInt(formData.tabs_graded),
                                accuracy_completeness_score: parseInt(
                                  formData.accuracy_completeness_score
                                ),
                                accuracy_cell_contents_score: parseInt(
                                  formData.accuracy_cell_contents_score
                                ),
                                accuracy_cell_placement_score: parseInt(
                                  formData.accuracy_cell_placement_score
                                ),
                                accuracy_comments: formData.accuracy_comments || '',
                                format_column_widths_score: parseInt(
                                  formData.format_column_widths_score
                                ),
                                format_alignment_score: parseInt(formData.format_alignment_score),
                                format_decimal_places_score: parseInt(
                                  formData.format_decimal_places_score
                                ),
                                format_colors_score: parseInt(formData.format_colors_score),
                                format_negative_numbers_score: parseInt(
                                  formData.format_negative_numbers_score
                                ),
                                format_thousands_separator_score: parseInt(
                                  formData.format_thousands_separator_score
                                ),
                                format_comments: formData.format_comments || ''
                              };
                              setGradingData(
                                (prev) =>
                                  new Map(
                                    prev.set(`${run.id}_${taskGroup.id}_${item.id}`, gradingData)
                                  )
                              );
                              setSelectedGradeRun(null);
                            }}
                            onCancel={() => setSelectedGradeRun(null)}
                            existingGrading={null}
                            outputFileUrl={
                              run.kind === 'shortcut' && item.output_file
                                ? `${MODAL_API_BASE_URL}/files${item.output_file.replace('/data/', '/')}`
                                : run.kind === 'longcut' && item.output_file
                                  ? `${MODAL_API_BASE_URL}/files${item.output_file}`
                                  : undefined
                            }
                            testCase={(() => {
                              // Find test case for this task (like existing LongcutCard does)
                              const testCase = availableTests.find(
                                (t: TestCase) => t.task_id === taskGroup.id
                              );

                              if (testCase) {
                                return testCase;
                              }

                              // Fallback if no test case found
                              return {
                                task_id: taskGroup.id,
                                user_query: `Task: ${taskGroup.id}`,
                                initial_file: `/data/benchmarks/ten_tests/${taskGroup.id}/init_file.xlsx`,
                                reference_file: `/data/benchmarks/ten_tests/${taskGroup.id}/reference_file.xlsx`,
                                supplementary_files: [],
                                golden_query: `Task: ${taskGroup.id}`,
                                golden_diff: `**Expected Changes for ${taskGroup.id}:**
**1. Sheet Changes:**
Added sheets: TBD
Deleted sheets: TBD
**2. Modified Sheets:**
**Sheet1:**
Modified ranges: TBD
Added ranges: TBD
Deleted ranges: TBD
Formula changes: TBD
Formatting changes: TBD`,
                                tags: ['task', taskGroup.id.split('_')[0] || 'unknown']
                              };
                            })()}
                          />
                        </div>
                      )}

                      {/* Expanded programmatic scores for Longcut - detailed display */}
                      {run.kind === 'longcut' &&
                        expandedProgrammaticScores.has(item.id) &&
                        item.verifications && (
                          <div className="mt-2 ml-8 rounded border border-indigo-200 bg-indigo-50 p-3">
                            <div className="mb-2 text-xs font-semibold text-indigo-800">
                              Programmatic Verification Details (
                              {item.verifications[0]?.metadata?.programmaticScores?.length || 0}{' '}
                              trial
                              {(item.verifications[0]?.metadata?.programmaticScores?.length || 0) >
                              1
                                ? 's'
                                : ''}
                              )
                            </div>
                            <div className="space-y-2">
                              {(item.verifications[0]?.metadata?.programmaticScores || []).map(
                                (ps: any, idx: number) => (
                                  <div
                                    key={ps.trial_number || idx}
                                    className="rounded border border-indigo-100 bg-white p-2"
                                  >
                                    <div className="mb-2 flex items-center justify-between">
                                      <div className="flex items-center gap-3">
                                        <span className="font-mono text-xs">
                                          Trial #{ps.trial_number || idx}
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
                                          Score: {ps.score ? ps.score.toFixed(1) : '0'}/10
                                        </span>
                                        <span className="text-xs text-gray-600">
                                          Type: accuracy_verification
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
                                            'accuracy_verification'}
                                        </div>
                                        <div>• Test ID: {ps.metadata?.test_id || taskGroup.id}</div>
                                        <div>
                                          • Input:{' '}
                                          {ps.metadata?.input_file
                                            ? ps.metadata.input_file.split('/').pop()
                                            : 'initial_file.xlsx'}
                                        </div>
                                        <div>
                                          • Output:{' '}
                                          {ps.metadata?.output_file
                                            ? ps.metadata.output_file.split('/').pop()
                                            : 'output.xlsx'}
                                        </div>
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
                                )
                              )}
                            </div>
                          </div>
                        )}
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

interface BenchmarkRunsListProps {
  runs: UnifiedRun[];
  loading: boolean;
  onRefresh: () => void;
  searchFilter: string;
  onSearchChange: (value: string) => void;
  availableTests: TestCase[];
  onLoadFullData?: (runId: string) => Promise<UnifiedRun | null>;
  onLoadProgrammaticScores?: (runId: string, updatedRun?: UnifiedRun | null) => Promise<void>;
  loadingProgrammaticScores?: Set<string>;
  userEmail?: string;
  onReverifyRun?: (runId: string, targetUrl?: string) => Promise<void>;
  onAnalyzeBenchmark?: (runId: string) => Promise<void>;
  hoursToFetch?: number;
  onHoursChange?: (hours: number) => void;
}

export const BenchmarkRunsList = memo(function BenchmarkRunsList({
  runs,
  loading,
  onRefresh,
  searchFilter,
  onSearchChange,
  availableTests,
  onLoadFullData,
  onLoadProgrammaticScores,
  loadingProgrammaticScores,
  userEmail,
  onReverifyRun,
  onAnalyzeBenchmark,
  hoursToFetch,
  onHoursChange
}: BenchmarkRunsListProps) {
  const searchParams = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();

  const [gradingData, setGradingData] = useState<Map<string, any>>(new Map());
  const [showReverifyDialog, setShowReverifyDialog] = useState(false);
  const [selectedRunForReverify, setSelectedRunForReverify] = useState<string | null>(null);
  const [reverifyUrl, setReverifyUrl] = useState('https://staging.tryshortcut.ai');
  const [reverifyingRuns, setReverifyingRuns] = useState<Set<string>>(new Set());

  // Get filter values from URL params
  const usernameFilter = searchParams.get('username') || '';
  const typeFilter = searchParams.get('type') || '';
  const hoursFromUrl = searchParams.get('hours');

  // Extract unique usernames and types from runs data
  const uniqueUsernames = useMemo(() => {
    const usernames = new Set<string>();
    runs.forEach((run) => {
      if (run.meta?.username) {
        usernames.add(run.meta.username);
      }
    });
    return Array.from(usernames).sort();
  }, [runs]);

  const uniqueTypes = useMemo(() => {
    const types = new Set<string>();
    runs.forEach((run) => {
      if (run.kind) {
        types.add(run.kind);
      }
    });
    return Array.from(types).sort();
  }, [runs]);

  // Function to update URL params
  const updateUrlParams = (key: string, value: string) => {
    const params = new URLSearchParams(searchParams.toString());
    if (value) {
      params.set(key, value);
    } else {
      params.delete(key);
    }
    router.push(`${pathname}?${params.toString()}`);
  };

  // Function to clear all filters
  const clearAllFilters = () => {
    const params = new URLSearchParams(searchParams.toString());
    params.delete('username');
    params.delete('type');
    params.delete('search');
    params.delete('hours');
    router.push(`${pathname}?${params.toString()}`);
  };

  // Reverify handlers
  const handleReverifyRun = (runId: string) => {
    const run = runs.find((r) => r.id === runId);
    const defaultUrl = run?.target_url || 'https://staging.tryshortcut.ai';

    setSelectedRunForReverify(runId);
    setReverifyUrl(defaultUrl);
    setShowReverifyDialog(true);
  };

  const executeReverify = async () => {
    if (!selectedRunForReverify || !onReverifyRun) return;

    try {
      setReverifyingRuns((prev) => new Set(prev).add(selectedRunForReverify));
      await onReverifyRun(selectedRunForReverify, reverifyUrl);
      setShowReverifyDialog(false);
      setSelectedRunForReverify(null);
      setReverifyUrl('https://staging.tryshortcut.ai');
    } catch (error) {
      console.error('Error during reverification:', error);
      alert('Failed to start reverification. Please try again.');
    } finally {
      setReverifyingRuns((prev) => {
        const next = new Set(prev);
        next.delete(selectedRunForReverify);
        return next;
      });
    }
  };

  // Filter runs based on search, username, and type
  // Use useMemo to recompute when runs data or filters change
  const filteredRuns = useMemo(() => {
    return runs.filter((run) => {
      // Search filter
      if (searchFilter) {
        const searchLower = searchFilter.toLowerCase();
        const runId = run.id || (run as any).run_id || (run as any).benchmark_id || '';

        // Check if run ID matches
        const runIdMatches = runId.toLowerCase().includes(searchLower);

        // Check if any group or item IDs match (only if full data is loaded)
        // If groups are empty or only have summary data, skip this check to allow the run to show
        const hasFullData =
          run.groups &&
          run.groups.length > 0 &&
          run.groups.some((g) => g.items && g.items.length > 0);
        const groupsMatch = hasFullData
          ? run.groups?.some(
              (group) =>
                group.id?.toLowerCase().includes(searchLower) ||
                group.items?.some((item) => item.id?.toLowerCase().includes(searchLower))
            )
          : false;

        // Match if run ID matches OR if groups match (when full data is available)
        // If no full data is loaded yet, only match on run ID
        const matchesSearch = runIdMatches || groupsMatch;

        if (!matchesSearch) return false;
      }

      // Username filter
      if (usernameFilter) {
        const runUsername = run.meta?.username || '';
        if (runUsername !== usernameFilter) return false;
      }

      // Type filter
      if (typeFilter) {
        if (run.kind !== typeFilter) return false;
      }

      return true;
    });
  }, [runs, searchFilter, usernameFilter, typeFilter]);

  return (
    <Card className="mt-6">
      <div className="border-b p-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-4">
            <h3 className="text-lg font-semibold">All Benchmark Runs</h3>
            {/* Hours selector */}
            {hoursToFetch && onHoursChange && (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button variant="outline" size="sm" className="w-[140px]">
                    Last {hoursFromUrl ? parseInt(hoursFromUrl) : hoursToFetch} hours
                    <ChevronDown className="ml-2 h-4 w-4" />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent>
                  <DropdownMenuItem
                    onClick={() => {
                      updateUrlParams('hours', '6');
                      onHoursChange(6);
                    }}
                  >
                    Last 6 hours
                  </DropdownMenuItem>
                  <DropdownMenuItem
                    onClick={() => {
                      updateUrlParams('hours', '12');
                      onHoursChange(12);
                    }}
                  >
                    Last 12 hours
                  </DropdownMenuItem>
                  <DropdownMenuItem
                    onClick={() => {
                      updateUrlParams('hours', '24');
                      onHoursChange(24);
                    }}
                  >
                    Last 24 hours
                  </DropdownMenuItem>
                  <DropdownMenuItem
                    onClick={() => {
                      updateUrlParams('hours', '48');
                      onHoursChange(48);
                    }}
                  >
                    Last 2 days
                  </DropdownMenuItem>
                  <DropdownMenuItem
                    onClick={() => {
                      updateUrlParams('hours', '72');
                      onHoursChange(72);
                    }}
                  >
                    Last 3 days
                  </DropdownMenuItem>
                  <DropdownMenuItem
                    onClick={() => {
                      updateUrlParams('hours', '168');
                      onHoursChange(168);
                    }}
                  >
                    Last week
                  </DropdownMenuItem>
                  <DropdownMenuItem
                    onClick={() => {
                      updateUrlParams('hours', '336');
                      onHoursChange(336);
                    }}
                  >
                    Last 2 weeks
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            )}
          </div>
          <div className="flex items-center gap-2">
            <Input
              placeholder="Search runs..."
              value={searchFilter}
              onChange={(e) => onSearchChange(e.target.value)}
              className="w-64"
            />

            {/* Quick Filters - inline with search */}
            <div className="flex items-center gap-2">
              {/* Username Filter */}
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button variant="outline" size="sm" className="w-28">
                    {usernameFilter || 'User'}
                    <ChevronDown className="ml-1 h-3 w-3" />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent>
                  <DropdownMenuItem onClick={() => updateUrlParams('username', '')}>
                    All Users
                  </DropdownMenuItem>
                  {uniqueUsernames.map((username) => (
                    <DropdownMenuItem
                      key={username}
                      onClick={() => updateUrlParams('username', username)}
                    >
                      {username}
                    </DropdownMenuItem>
                  ))}
                </DropdownMenuContent>
              </DropdownMenu>

              {/* Type Filter */}
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button variant="outline" size="sm" className="w-28">
                    {typeFilter || 'Type'}
                    <ChevronDown className="ml-1 h-3 w-3" />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent>
                  <DropdownMenuItem onClick={() => updateUrlParams('type', '')}>
                    All Types
                  </DropdownMenuItem>
                  {uniqueTypes.map((type) => (
                    <DropdownMenuItem key={type} onClick={() => updateUrlParams('type', type)}>
                      {type === 'shortcut' ? 'Shortcut' : type === 'longcut' ? 'Longcut' : type}
                    </DropdownMenuItem>
                  ))}
                </DropdownMenuContent>
              </DropdownMenu>

              {/* Clear Filters Button */}
              {(usernameFilter || typeFilter) && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={clearAllFilters}
                  className="px-2 text-gray-500 hover:text-gray-700"
                >
                  <X className="h-3 w-3" />
                </Button>
              )}
            </div>

            <Button onClick={onRefresh} variant="outline" size="sm">
              <RefreshCw className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </div>

      <div className="p-4">
        {loading ? (
          <div className="flex h-64 items-center justify-center">
            <div className="h-8 w-8 animate-spin rounded-full border-b-2 border-blue-600"></div>
          </div>
        ) : filteredRuns.length === 0 ? (
          <div className="py-12 text-center">
            <p className="text-gray-500">No benchmark runs found</p>
          </div>
        ) : (
          <div className="space-y-3">
            {filteredRuns.map((run) => (
              <ConsistentUnifiedCard
                key={run.id}
                run={run}
                availableTests={availableTests}
                gradingData={gradingData}
                setGradingData={setGradingData}
                onLoadFullData={onLoadFullData}
                onLoadProgrammaticScores={onLoadProgrammaticScores}
                loadingProgrammaticScores={loadingProgrammaticScores}
                userEmail={userEmail}
                onReverifyRun={handleReverifyRun}
                onAnalyzeBenchmark={onAnalyzeBenchmark}
              />
            ))}
          </div>
        )}
      </div>

      {/* Reverify Dialog */}
      <Dialog open={showReverifyDialog} onOpenChange={setShowReverifyDialog}>
        <DialogContent className="sm:max-w-[425px]">
          <DialogHeader>
            <DialogTitle>Reverify Benchmark Run</DialogTitle>
            <DialogDescription>
              This will start a new benchmark run using the outputs from run "
              {selectedRunForReverify}" and run verification against the specified URL.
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
            <Button variant="outline" onClick={() => setShowReverifyDialog(false)}>
              Cancel
            </Button>
            <Button
              onClick={executeReverify}
              disabled={
                !reverifyUrl.trim() ||
                (selectedRunForReverify && reverifyingRuns.has(selectedRunForReverify))
                  ? true
                  : false
              }
            >
              {selectedRunForReverify && reverifyingRuns.has(selectedRunForReverify) ? (
                <>
                  <RefreshCw className="mr-1 h-3 w-3 animate-spin" />
                  Starting...
                </>
              ) : (
                'Start Reverification'
              )}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Card>
  );
});
