/**
 * Unified Run Data Adapter
 * Converts legacy Shortcut and Longcut runs into the new unified interface
 */

import type {
  BenchmarkRun,
  LongcutBenchmarkRunHttp,
  LongcutRunHttp,
  LongcutTaskGroupHttp,
  LongcutVerifyHttp,
  TaskResult,
  VerificationResult
} from './benchmark-types';

import type {
  UnifiedGroup,
  UnifiedItem,
  UnifiedRun,
  UnifiedVerification
} from '@/lib/types/unified-types';

// ============================================================================
// HELPER FUNCTIONS
// ============================================================================

function isLongcutRun(run: BenchmarkRun | LongcutBenchmarkRunHttp): run is LongcutBenchmarkRunHttp {
  return (
    'benchmark_id' in run ||
    ('type' in run && (run as any).type === 'longcut') ||
    ('run_id' in run && typeof run.run_id === 'string' && run.run_id.includes('_longcut_'))
  );
}

function isShortcutRun(run: BenchmarkRun | LongcutBenchmarkRunHttp): run is BenchmarkRun {
  return !isLongcutRun(run);
}

// Convert Shortcut verification results to unified format
function adaptShortcutVerifications(
  verificationResults: VerificationResult[]
): UnifiedVerification[] {
  return verificationResults.map((vr, index) => ({
    id: `verify_${index}`,
    index: vr.verification_number,
    timestamp: undefined,
    modal_url: vr.modal_url,
    share_link: vr.share_link,
    output_file: null,
    state: vr.success ? 'SUCCESS' : 'FAILED',
    success: vr.success,
    score: null,
    reason: null,
    programmatic: false,
    golden_score: vr.golden_score,
    golden_reason: vr.golden_reason,
    console_errors: vr.console_errors
  }));
}

// Convert Longcut verifications to unified format
function adaptLongcutVerifications(vfs: LongcutVerifyHttp[]): UnifiedVerification[] {
  return vfs.map((vf) => ({
    id: vf.verify_id,
    index: vf.verify_index,
    timestamp: vf.timestamp,
    modal_url: vf.modal_url,
    share_link: vf.share_link,
    output_file: vf.output_file,
    state: vf.state,
    success: vf.state === 'SUCCESS',
    score: vf.score,
    reason: vf.reason,
    programmatic: vf.programmatic,
    golden_score: null,
    golden_reason: null,
    console_errors: null
  }));
}

// ============================================================================
// ADAPTER FUNCTIONS
// ============================================================================

// Convert Shortcut run to unified format with hierarchical structure
function adaptShortcutRun(run: BenchmarkRun, programmaticScores?: any[]): UnifiedRun {
  // Check if we have tasks data (full data) or just summary data (light data)
  const hasTasks = run.tasks && run.tasks.length > 0;

  let groups: UnifiedGroup[] = [];
  let totalValidations = 0;

  if (hasTasks) {
    // Full data - process tasks normally
    // Group tasks by their base task name (without run number)
    const taskGroups = new Map<string, TaskResult[]>();

    (run.tasks || []).forEach((task: TaskResult) => {
      // Extract base task name by removing _run_X suffix
      const baseTaskName = task.task_id.replace(/_run_\d+$/, '');
      if (!taskGroups.has(baseTaskName)) {
        taskGroups.set(baseTaskName, []);
      }
      taskGroups.get(baseTaskName)!.push(task);
    });

    // Convert each task group to a unified group
    groups = Array.from(taskGroups.entries()).map(([baseTaskName, tasks]) => {
      // Convert tasks to unified items
      const items: UnifiedItem[] = tasks.map((task: TaskResult) => {
        // Extract run number from task_id
        const runMatch = task.task_id.match(/_run_(\d+)$/);
        const runIndex = runMatch ? parseInt(runMatch[1]) : undefined;

        // Find programmatic scores for this specific task
        const taskProgrammaticScores = (programmaticScores || []).filter(
          (ps) =>
            ps.task_id === task.task_id || ps.original_task_id === task.task_id.split('_run_')[0]
        );

        // Use the fetched programmatic scores if available, otherwise fall back to task-level scores
        const programmaticScore =
          taskProgrammaticScores.length > 0
            ? {
                run_id: taskProgrammaticScores[0].run_id,
                original_item_id: taskProgrammaticScores[0].original_task_id,
                item_id: taskProgrammaticScores[0].task_id,
                trial_number: taskProgrammaticScores[0].trial_number,
                score: taskProgrammaticScores[0].score,
                timestamp: taskProgrammaticScores[0].timestamp,
                execution_time_ms: taskProgrammaticScores[0].execution_time_ms,
                verification_type: taskProgrammaticScores[0].verification_type,
                ranges_compared: taskProgrammaticScores[0].ranges_compared,
                metadata: taskProgrammaticScores[0].metadata
              }
            : task.programmatic_scores && task.programmatic_scores.length > 0
              ? {
                  run_id: task.programmatic_scores[0].run_id,
                  original_item_id: task.programmatic_scores[0].original_task_id,
                  item_id: task.programmatic_scores[0].task_id,
                  trial_number: task.programmatic_scores[0].trial_number,
                  score: task.programmatic_scores[0].score,
                  timestamp: task.programmatic_scores[0].timestamp,
                  execution_time_ms: task.programmatic_scores[0].execution_time_ms,
                  verification_type: task.programmatic_scores[0].verification_type,
                  ranges_compared: task.programmatic_scores[0].ranges_compared,
                  metadata: task.programmatic_scores[0].metadata
                }
              : task.programmatic_score
                ? {
                    run_id: task.programmatic_score.run_id,
                    original_item_id: task.programmatic_score.original_task_id,
                    item_id: task.programmatic_score.task_id,
                    trial_number: task.programmatic_score.trial_number,
                    score: task.programmatic_score.score,
                    timestamp: task.programmatic_score.timestamp,
                    execution_time_ms: task.programmatic_score.execution_time_ms,
                    verification_type: task.programmatic_score.verification_type,
                    ranges_compared: task.programmatic_score.ranges_compared,
                    metadata: task.programmatic_score.metadata
                  }
                : null;

        return {
          id: task.task_id,
          index: runIndex,
          timestamp: run.timestamp || run.run_id,
          state:
            task.status === 'verifying'
              ? 'verifying'
              : task.status === 'running'
                ? 'running'
                : task.status === 'cancelled'
                  ? 'cancelled'
                  : task.success === true
                    ? 'SUCCESS'
                    : 'FAILED',
          success: task.success,
          output_file: task.output_file,
          result_json_path: task.result_json_path,
          video_file: task.video_file,
          share_link: task.share_link,
          modal_url: task.modal_url,
          error: task.error,
          console_errors: task.console_errors,
          total_time_ms: task.total_time_ms,
          verifications: task.verification_results
            ? adaptShortcutVerifications(task.verification_results)
            : undefined,
          num_verification_runs: task.num_verification_runs,
          programmatic_score: programmaticScore,
          programmatic_scores: (task.programmatic_scores as any) || null,
          conversation_parts: (task.conversation_parts as any) || null,
          network_trace: (task.network_trace as any) || null
        };
      });

      return {
        id: baseTaskName,
        timestamp: run.timestamp || run.run_id,
        modal_url: null,
        total_items: tasks.length,
        total_validations: items.reduce((sum, item) => sum + (item.verifications?.length || 0), 0),
        items
      };
    });

    totalValidations = groups.reduce((sum, group) => sum + group.total_validations!, 0);
  } else {
    // Light data - we don't have task details yet, but we have summary counts
    // For light data, create a summary group that shows aggregate information
    groups = [
      {
        id: 'summary',
        timestamp: run.timestamp || run.run_id,
        modal_url: null,
        total_items: run.total_tasks || 0,
        total_validations: run.completed_tasks || 0,
        items: [] // Empty items - will be populated when full data is loaded
      }
    ];

    // For Shortcut runs, estimate validations based on completed tasks
    totalValidations = run.completed_tasks || 0;
  }

  // Generate fallback timestamp from run_id if no timestamp is available
  let timestamp = run.timestamp;
  if (!timestamp && run.run_id) {
    // Try to extract timestamp from run_id (format: run_YYYYMMDD_HHMMSS_*)
    const timestampMatch = run.run_id.match(/_(\d{8}_\d{6})_/);
    if (timestampMatch) {
      const dateStr = timestampMatch[1];
      const year = dateStr.substring(0, 4);
      const month = dateStr.substring(4, 6);
      const day = dateStr.substring(6, 8);
      const hour = dateStr.substring(9, 11);
      const minute = dateStr.substring(11, 13);
      const second = dateStr.substring(13, 15);
      timestamp = `${year}-${month}-${day}T${hour}:${minute}:${second}.000Z`;
    }
  }

  return {
    id: run.run_id || `unknown-shortcut-${Date.now()}`,
    kind: 'shortcut',
    timestamp: timestamp || run.run_id,
    target_url: run.target_url,
    api_url: null,
    pr_link: run.pr_link,
    modal_url: null,
    total_items: run.total_tasks,
    completed_items: run.completed_tasks,
    failed_items: run.failed_tasks,
    running_items: run.running_tasks,
    verifying_items: run.verifying_tasks,
    cancelled_items: run.cancelled_tasks,
    total_validations: totalValidations,
    groups,
    programmatic_score: null,
    average_programmatic_score: run.average_programmatic_score,
    meta: run.metadata || {}
  };
}

// Convert Longcut run to unified format
function adaptLongcutRun(run: LongcutBenchmarkRunHttp, programmaticScores?: any[]): UnifiedRun {
  // Check if we have task_groups data (full data) or just summary data (light data)
  const hasTaskGroups = run.task_groups && run.task_groups.length > 0;

  let groups: UnifiedGroup[] = [];

  if (hasTaskGroups) {
    // Full data - process task groups normally
    run.task_groups!.forEach((taskGroup: LongcutTaskGroupHttp) => {
      // Convert runs to unified items
      const items: UnifiedItem[] = taskGroup.runs.map((taskRun: LongcutRunHttp) => {
        // Find programmatic scores for this task group
        const runProgrammaticScores = (programmaticScores || []).filter(
          (ps) => ps.task_id === taskGroup.task_id
        );

        return {
          id: taskRun.run_id,
          index: taskRun.run_index,
          timestamp: taskRun.timestamp,
          state: taskRun.state,
          success: taskRun.state === 'SUCCESS',
          output_file: taskRun.output_file,
          video_file: null,
          share_link: null,
          modal_url: taskRun.modal_url,
          error: null,
          console_errors: null,
          total_time_ms: null,
          verifications: taskRun.vfs.map((vf) => {
            const adapted = adaptLongcutVerifications([vf])[0];
            return {
              ...adapted,
              metadata: {
                programmaticScores: runProgrammaticScores
              }
            };
          }),
          num_verification_runs: taskRun.vfs.length,
          programmatic_score: null,
          conversation_parts: null,
          network_trace: null
        };
      });

      // Create unified group
      const group: UnifiedGroup = {
        id: taskGroup.task_id,
        timestamp: taskGroup.timestamp,
        modal_url: taskGroup.modal_url,
        total_items: taskGroup.total_runs,
        total_validations: taskGroup.total_vals,
        items
      };

      groups.push(group);
    });
  } else {
    groups = [];
  }

  return {
    id: run.benchmark_id || `unknown-longcut-${Date.now()}`,
    kind: 'longcut',
    timestamp: run.timestamp,
    target_url: null,
    api_url: run.api_url,
    pr_link: null,
    modal_url: run.modal_url,
    total_items: run.total_runs,
    completed_items: run.completed_runs,
    failed_items: run.failed_runs,
    running_items: run.running_runs,
    verifying_items: run.verifying_runs,
    total_validations: run.total_vals,
    groups,
    programmatic_score: null,
    average_programmatic_score: run.average_programmatic_score,
    meta: run.metadata || {}
  };
}

// ============================================================================
// MAIN EXPORT FUNCTIONS
// ============================================================================

// Main adapter function
export function adaptRun(
  run: BenchmarkRun | LongcutBenchmarkRunHttp,
  programmaticScores?: any[]
): UnifiedRun {
  if (isShortcutRun(run)) {
    return adaptShortcutRun(run, programmaticScores);
  } else if (isLongcutRun(run)) {
    return adaptLongcutRun(run, programmaticScores);
  } else {
    throw new Error('Unknown run type');
  }
}
// ============================================================================
// UTILITY FUNCTIONS FOR DISPLAY
// ============================================================================

export function getRunDisplayName(run: UnifiedRun): string {
  return run.id;
}

export function getRunUrlDisplay(run: UnifiedRun): string {
  const url = run.target_url || run.api_url;
  if (!url) return 'No URL';

  try {
    return new URL(url).hostname;
  } catch {
    return url;
  }
}

export function getRunStatusDisplay(run: UnifiedRun): string {
  const { total_items, completed_items, failed_items, running_items, verifying_items } = run;

  if (running_items && running_items > 0) {
    return `${running_items} Running`;
  } else if (verifying_items && verifying_items > 0) {
    return `${verifying_items} Verifying`;
  } else {
    return `${completed_items}/${total_items} Completed`;
  }
}

export function getRunStatusColor(run: UnifiedRun): string {
  const { running_items, failed_items, verifying_items } = run;

  if (running_items && running_items > 0) return 'blue';
  if (verifying_items && verifying_items > 0) return 'purple';
  if (failed_items === 0) return 'green';
  return 'yellow';
}

export function getItemStatusColor(item: UnifiedItem): string {
  switch (item.state) {
    case 'SUCCESS':
      return item.success ? 'green' : 'red';
    case 'running':
      return 'orange';
    case 'verifying':
      return 'purple';
    case 'cancelled':
      return 'gray';
    case 'FAILED':
      return 'red';
    default:
      return 'gray';
  }
}

export function getScoreColor(score: number): string {
  if (score >= 8) return 'green';
  if (score >= 5) return 'yellow';
  return 'red';
}

// ============================================================================
// HIERARCHY NAVIGATION HELPERS
// ============================================================================

export function getAllItems(run: UnifiedRun): UnifiedItem[] {
  return run.groups.flatMap((group) => group.items);
}

export function getAllVerifications(run: UnifiedRun): UnifiedVerification[] {
  return run.groups.flatMap((group) => group.items.flatMap((item) => item.verifications || []));
}

export function getItemById(run: UnifiedRun, itemId: string): UnifiedItem | undefined {
  return getAllItems(run).find((item) => item.id === itemId);
}

export function getVerificationById(
  run: UnifiedRun,
  verificationId: string
): UnifiedVerification | undefined {
  return getAllVerifications(run).find((verification) => verification.id === verificationId);
}
