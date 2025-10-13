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

import type { UnifiedGroup, UnifiedItem, UnifiedRun, UnifiedVerification } from './unified-types';

// ============================================================================
// HELPER FUNCTIONS
// ============================================================================

function isShortcutRun(run: BenchmarkRun | LongcutBenchmarkRunHttp): run is BenchmarkRun {
  return 'run_id' in run && (!('type' in run) || run.type === 'shortcut');
}

function isLongcutRun(run: BenchmarkRun | LongcutBenchmarkRunHttp): run is LongcutBenchmarkRunHttp {
  return (
    'benchmark_id' in run && (!('type' in run) || run.type === 'longcut' || run.type === 'external')
  );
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
    metadata_file: null,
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
    metadata_file: vf.metadata_file,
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
function adaptShortcutRun(run: BenchmarkRun): UnifiedRun {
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
  const groups: UnifiedGroup[] = Array.from(taskGroups.entries()).map(([baseTaskName, tasks]) => {
    // Convert tasks to unified items
    const items: UnifiedItem[] = tasks.map((task: TaskResult) => {
      // Extract run number from task_id
      const runMatch = task.task_id.match(/_run_(\d+)$/);
      const runIndex = runMatch ? parseInt(runMatch[1]) : undefined;

      return {
        id: task.task_id,
        index: runIndex,
        timestamp: run.timestamp || run.run_id,
        state:
          task.status === 'verifying'
            ? 'verifying'
            : task.status === 'running'
              ? 'running'
              : task.success === true
                ? 'SUCCESS'
                : 'FAILED',
        success: task.success,
        output_file: task.output_file,
        metadata_file: null,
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
        programmatic_score: task.programmatic_score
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
          : null,
        conversation_parts: task.conversation_parts,
        network_trace: task.network_trace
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

  const totalValidations = groups.reduce((sum, group) => sum + group.total_validations!, 0);

  return {
    id: run.run_id,
    kind: 'shortcut',
    timestamp: run.timestamp || run.run_id,
    target_url: run.target_url,
    api_url: null,
    pr_link: run.pr_link,
    modal_url: null,
    total_items: run.total_tasks,
    completed_items: run.completed_tasks,
    failed_items: run.failed_tasks,
    running_items: run.running_tasks,
    verifying_items: run.verifying_tasks,
    total_validations: totalValidations,
    groups,
    programmatic_score: null,
    meta: {}
  };
}

// Convert Longcut run to unified format
function adaptLongcutRun(run: LongcutBenchmarkRunHttp): UnifiedRun {
  const groups: UnifiedGroup[] = [];

  // Convert task groups to unified groups
  if (run.task_groups) {
    run.task_groups.forEach((taskGroup: LongcutTaskGroupHttp) => {
      // Convert runs to unified items
      const items: UnifiedItem[] = taskGroup.runs.map((taskRun: LongcutRunHttp) => ({
        id: taskRun.run_id,
        index: taskRun.run_index,
        timestamp: taskRun.timestamp,
        state: taskRun.state,
        success: taskRun.state === 'SUCCESS',
        output_file: taskRun.output_file,
        metadata_file: taskRun.metadata_file,
        video_file: null,
        share_link: null,
        modal_url: taskRun.modal_url,
        error: null,
        console_errors: null,
        total_time_ms: null,
        verifications: adaptLongcutVerifications(taskRun.vfs),
        num_verification_runs: taskRun.vfs.length,
        programmatic_score: null,
        conversation_parts: null,
        network_trace: null
      }));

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
  }

  return {
    id: run.benchmark_id,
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
    meta: {}
  };
}

// ============================================================================
// MAIN EXPORT FUNCTIONS
// ============================================================================

// Main adapter function
export function adaptRun(run: BenchmarkRun | LongcutBenchmarkRunHttp): UnifiedRun {
  if (isShortcutRun(run)) {
    return adaptShortcutRun(run);
  } else if (isLongcutRun(run)) {
    return adaptLongcutRun(run);
  } else {
    throw new Error('Unknown run type');
  }
}

// Batch adapter for multiple runs
export function adaptRuns(runs: (BenchmarkRun | LongcutBenchmarkRunHttp)[]): UnifiedRun[] {
  return runs.map(adaptRun);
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
