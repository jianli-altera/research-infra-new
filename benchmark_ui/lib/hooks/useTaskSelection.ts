/**
 * Hook for managing task selection state
 */

import type { TestCase } from '@/components/devtools/benchmark-types';
import { useCallback } from 'react';

interface UseTaskSelectionProps {
  tasks: TestCase[];
  selectedTasks: Set<string>;
  setSelectedTasks: (tasks: Set<string>) => void;
}

export function useTaskSelection({
  tasks,
  selectedTasks,
  setSelectedTasks
}: UseTaskSelectionProps) {
  /**
   * Toggle selection for a single task
   */
  const handleTaskSelect = useCallback(
    (task: TestCase) => {
      const newSelected = new Set(selectedTasks);
      if (newSelected.has(task.task_id)) {
        newSelected.delete(task.task_id);
      } else {
        newSelected.add(task.task_id);
      }
      setSelectedTasks(newSelected);
    },
    [selectedTasks, setSelectedTasks]
  );

  /**
   * Select all displayed tasks or deselect all if all are already selected
   */
  const handleSelectAll = useCallback(() => {
    const newSelected = new Set(selectedTasks);

    // Check if all displayed tasks are already selected
    const allDisplayedSelected = tasks.every((task) => selectedTasks.has(task.task_id));

    if (allDisplayedSelected) {
      // Deselect all displayed tasks
      tasks.forEach((task) => newSelected.delete(task.task_id));
    } else {
      // Select all displayed tasks
      tasks.forEach((task) => newSelected.add(task.task_id));
    }

    setSelectedTasks(newSelected);
  }, [tasks, selectedTasks, setSelectedTasks]);

  /**
   * Clear all selections
   */
  const clearSelection = useCallback(() => {
    setSelectedTasks(new Set());
  }, [setSelectedTasks]);

  /**
   * Check if a task is selected
   */
  const isTaskSelected = useCallback(
    (taskId: string) => {
      return selectedTasks.has(taskId);
    },
    [selectedTasks]
  );

  /**
   * Check if all displayed tasks are selected
   */
  const areAllSelected = useCallback(() => {
    return tasks.length > 0 && tasks.every((task) => selectedTasks.has(task.task_id));
  }, [tasks, selectedTasks]);

  return {
    handleTaskSelect,
    handleSelectAll,
    clearSelection,
    isTaskSelected,
    areAllSelected,
    selectedCount: selectedTasks.size
  };
}
