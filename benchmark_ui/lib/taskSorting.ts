/**
 * Task sorting utilities
 *
 * Sorts tasks by status priority first, then alphabetically within each status group.
 */

import { TaskStatus } from '@/types/execution';

/**
 * Interface for task data with status property.
 * Use this for type-safe task sorting.
 */
export interface TaskWithStatus {
  status?: TaskStatus | string;
  [key: string]: any;
}

/**
 * Status priority for sorting (lower number = higher priority = appears first)
 */
const STATUS_PRIORITY: Record<string, number> = {
  // Failures first (need attention)
  [TaskStatus.AGENT_FAILED]: 0,
  [TaskStatus.VERIFICATION_FAILED]: 1,

  // In-progress states (active work)
  [TaskStatus.RUNNING]: 2,

  // Mixed states
  [TaskStatus.PARTIAL]: 3,

  // Success states
  [TaskStatus.COMPLETED]: 4,

  // Cancelled/inactive states
  [TaskStatus.CANCELLED]: 5,
  [TaskStatus.NOT_STARTED]: 6,
  [TaskStatus.UNKNOWN]: 7
};

/**
 * Sort task entries by status priority, then alphabetically within each status group.
 *
 * Priority order:
 * 1. Failed (agent_failed, verification_failed)
 * 2. Running (running, analysing, verifying)
 * 3. Partial (mixed statuses)
 * 4. Completed
 * 5. Cancelled
 * 6. Not Started
 * 7. Unknown
 *
 * Within each group, tasks are sorted alphabetically by task_id.
 *
 * **Important:** This function returns a NEW array and does not mutate the input.
 *
 * @param tasks - Array of [taskId, taskData] tuples
 * @returns New sorted array
 */
export function sortTasksByStatusThenAlphabetically<T extends TaskWithStatus = TaskWithStatus>(
  tasks: ReadonlyArray<[string, T]>
): Array<[string, T]> {
  // Create shallow copy to avoid mutating original array
  return [...tasks].sort((a, b) => {
    const [taskIdA, taskDataA] = a;
    const [taskIdB, taskDataB] = b;

    // Type-safe status extraction with fallback
    const statusA = taskDataA?.status || 'unknown';
    const statusB = taskDataB?.status || 'unknown';

    // Get priority (default to 7 if status not in map)
    const priorityA = STATUS_PRIORITY[statusA] ?? 7;
    const priorityB = STATUS_PRIORITY[statusB] ?? 7;

    // First sort by status priority
    if (priorityA !== priorityB) {
      return priorityA - priorityB;
    }

    // Then alphabetically within same status group
    return taskIdA.localeCompare(taskIdB);
  });
}
