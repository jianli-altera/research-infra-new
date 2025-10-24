/**
 * Hook for managing task state, fetching, and CRUD operations
 */

import type { TestCase } from '@/components/devtools/benchmark-types';
import * as api from '@/lib/api/tasksApi';
import { useCallback, useState } from 'react';

export function useTaskManagement() {
  const [tasks, setTasks] = useState<TestCase[]>([]);
  const [allLoadedTasks, setAllLoadedTasks] = useState<TestCase[]>([]);
  const [unfilteredTasks, setUnfilteredTasks] = useState<TestCase[]>([]);
  const [taskCache, setTaskCache] = useState<Map<string, TestCase>>(new Map());
  const [loadedPages, setLoadedPages] = useState<Set<number>>(new Set([1]));
  const [currentFilters, setCurrentFilters] = useState<{
    search?: string;
    tags?: string[];
    requireAll?: boolean;
  }>({});
  const [totalTasks, setTotalTasks] = useState<number>(0);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [hasMorePages, setHasMorePages] = useState(true);
  const [currentPage, setCurrentPage] = useState(1);

  /**
   * Fetch tasks from API with pagination and filtering
   */
  const fetchTasks = useCallback(
    async (
      page: number = 1,
      append: boolean = false,
      search?: string,
      tags?: string[],
      showLoading: boolean = true,
      requireAll: boolean = false
    ) => {
      try {
        if (!append && showLoading) {
          setLoading(true);
        } else if (append) {
          setLoadingMore(true);
        }

        const hasFilters = search || (tags && tags.length > 0);
        const pageSize = hasFilters ? 500 : 100;

        setCurrentFilters({ search, tags, requireAll });

        const data = await api.fetchTasks({
          page,
          pageSize,
          search,
          tags,
          requireAll
        });

        let pageTasks = data.tests || [];

        // Fallback: if API doesn't support the required logic, filter client-side
        if (tags && tags.length > 0) {
          const originalCount = pageTasks.length;
          if (requireAll) {
            // AND logic: task must have ALL selected tags
            pageTasks = pageTasks.filter((task: any) =>
              tags.every((tag) => task.tags?.includes(tag))
            );
          } else {
            // OR logic: task must have ANY of the selected tags
            pageTasks = pageTasks.filter((task: any) =>
              tags.some((tag) => task.tags?.includes(tag))
            );
          }
          if (pageTasks.length === 0 && originalCount > 0) {
            console.log(
              `API may not support ${requireAll ? 'AND' : 'OR'} logic, applying client-side filtering`
            );
          }
        }

        if (append) {
          setTasks((prev) => {
            const existingTasks = new Map(prev.map((task) => [task.task_id, task]));
            const initialCount = existingTasks.size;

            pageTasks.forEach((task: TestCase) => {
              existingTasks.set(task.task_id, task);
            });

            if (existingTasks.size === initialCount) {
              console.log('No new tasks added, all were duplicates');
            }

            const newTasks = Array.from(existingTasks.values());

            setAllLoadedTasks((prevAll) => {
              const allExistingTasks = new Map(prevAll.map((task) => [task.task_id, task]));
              pageTasks.forEach((task: TestCase) => {
                allExistingTasks.set(task.task_id, task);
              });
              return Array.from(allExistingTasks.values());
            });

            setTaskCache((prevCache) => {
              const newCache = new Map(prevCache);
              pageTasks.forEach((task: TestCase) => {
                newCache.set(task.task_id, task);
              });
              return newCache;
            });

            setUnfilteredTasks((prev) => {
              if (!hasFilters) {
                const unfilteredExisting = new Map(prev.map((task) => [task.task_id, task]));
                pageTasks.forEach((task: TestCase) => {
                  unfilteredExisting.set(task.task_id, task);
                });
                return Array.from(unfilteredExisting.values());
              }
              return prev;
            });

            return newTasks;
          });
        } else {
          setTasks(pageTasks);
          setAllLoadedTasks(pageTasks);

          const newCache = new Map(taskCache);
          pageTasks.forEach((task: TestCase) => {
            newCache.set(task.task_id, task);
          });
          setTaskCache(newCache);

          if (!hasFilters) {
            setUnfilteredTasks(pageTasks);
          }
        }

        const pagination = data.pagination;
        if (pagination) {
          setTotalTasks(pagination.total_count);
          setCurrentPage(pagination.page);
          setHasMorePages(pagination.has_next);

          if (append) {
            setLoadedPages((prev) => new Set([...prev, page]));
          } else {
            setLoadedPages(new Set([page]));
          }
        }
      } catch (error) {
        console.error('Error fetching tasks:', error);
      } finally {
        setLoading(false);
        setLoadingMore(false);
      }
    },
    [taskCache]
  );

  /**
   * Load more tasks (pagination)
   */
  const loadMoreTasks = useCallback(async () => {
    if (!hasMorePages || loadingMore) return;

    const hasActiveFilters =
      currentFilters.search || (currentFilters.tags && currentFilters.tags.length > 0);

    if (!hasActiveFilters) {
      const nextPage = currentPage + 1;
      if (loadedPages.has(nextPage)) {
        return;
      }
      await fetchTasks(
        nextPage,
        true,
        currentFilters.search,
        currentFilters.tags,
        false,
        currentFilters.requireAll ?? false
      );
    }
  }, [hasMorePages, loadingMore, currentFilters, currentPage, loadedPages, fetchTasks]);

  /**
   * Delete a single task
   */
  const deleteTask = useCallback(
    async (taskId: string) => {
      if (!confirm('Are you sure you want to delete this task?')) {
        return false;
      }

      try {
        await api.deleteTask(taskId);
        await fetchTasks(1, false);
        return true;
      } catch (error) {
        console.error('Error deleting task:', error);
        alert('Failed to delete task: ' + (error instanceof Error ? error.message : String(error)));
        return false;
      }
    },
    [fetchTasks]
  );

  /**
   * Delete multiple tasks in batch
   */
  const deleteBatchTasks = useCallback(
    async (taskIds: string[]) => {
      try {
        const data = await api.deleteTasks(taskIds);

        if (data.deleted_count > 0) {
          await fetchTasks(1, false);
          return { success: true, deleted_count: data.deleted_count };
        } else {
          throw new Error('Failed to delete tasks');
        }
      } catch (error) {
        console.error('Error deleting selected tasks:', error);
        return {
          success: false,
          error: error instanceof Error ? error.message : String(error)
        };
      }
    },
    [fetchTasks]
  );

  /**
   * Generate golden diffs for selected tasks
   */
  const generateGoldenDiffs = useCallback(async (taskIds: string[]) => {
    try {
      const data = await api.regenerateGoldenDiffs(taskIds);
      return { success: true, message: data.message };
    } catch (error) {
      console.error('Error generating golden diffs:', error);
      return {
        success: false,
        error: error instanceof Error ? error.message : String(error)
      };
    }
  }, []);

  /**
   * Create a new task
   */
  const createTask = useCallback(
    async (formData: FormData) => {
      try {
        const result = await api.createTask(formData);
        await fetchTasks(1, false);
        return { success: true, message: result.message };
      } catch (error) {
        const errorMessage = error instanceof Error ? error.message : String(error);
        console.error('Error creating task:', errorMessage);
        return { success: false, error: errorMessage };
      }
    },
    [fetchTasks]
  );

  /**
   * Update an existing task
   */
  const updateTask = useCallback(
    async (taskId: string, formData: FormData) => {
      try {
        const result = await api.updateTask(taskId, formData);

        // Update task in cache
        setTaskCache((prevCache) => {
          const newCache = new Map(prevCache);
          const existingTask = newCache.get(taskId);
          if (existingTask) {
            newCache.set(taskId, {
              ...existingTask
              // Update with values from formData if available
            });
          }
          return newCache;
        });

        await fetchTasks(1, false);
        return { success: true, message: result.message };
      } catch (error) {
        const errorMessage = error instanceof Error ? error.message : String(error);
        console.error('Error updating task:', errorMessage);
        return { success: false, error: errorMessage };
      }
    },
    [fetchTasks]
  );

  /**
   * Update task cache (for batch tag edits, etc.)
   */
  const updateTaskCache = useCallback((updatedTasks: TestCase[]) => {
    setTaskCache((prevCache) => {
      const newCache = new Map(prevCache);
      updatedTasks.forEach((task) => {
        newCache.set(task.task_id, task);
      });
      return newCache;
    });
  }, []);

  return {
    // State
    tasks,
    allLoadedTasks,
    unfilteredTasks,
    taskCache,
    loadedPages,
    currentFilters,
    totalTasks,
    loading,
    loadingMore,
    hasMorePages,
    currentPage,

    // State setters
    setTasks,
    setTaskCache,

    // Actions
    fetchTasks,
    loadMoreTasks,
    deleteTask,
    deleteBatchTasks,
    generateGoldenDiffs,
    createTask,
    updateTask,
    updateTaskCache
  };
}
