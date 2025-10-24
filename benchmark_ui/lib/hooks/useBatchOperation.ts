/**
 * React hook for managing batch operations with progress tracking and state management
 *
 * Provides a clean API for executing batch operations with:
 * - Progress tracking (per-item and overall)
 * - Error accumulation
 * - Cancellation support
 * - Result aggregation
 */

import {
  createBatchProcessor,
  withRetry,
  type BatchProcessorResult,
  type RetryConfig
} from '@/lib/utils/batchProcessor';
import { useCallback, useRef, useState } from 'react';

export interface BatchOperationConfig {
  /** Maximum number of concurrent operations (default: 5) */
  concurrency?: number;

  /** Retry configuration for failed operations */
  retry?: RetryConfig;
}

export interface BatchOperationState<TResult> {
  /** Whether the batch operation is currently running */
  isRunning: boolean;

  /** Progress information */
  progress: {
    /** Number of completed items */
    completed: number;
    /** Total number of items */
    total: number;
    /** Percentage completed (0-100) */
    percentage: number;
  };

  /** Results of all operations */
  results: BatchProcessorResult<TResult>['results'];

  /** Number of successful operations */
  successCount: number;

  /** Number of failed operations */
  errorCount: number;

  /** ID or description of the currently processing item */
  currentItem?: string;

  /** Whether the operation was aborted */
  aborted: boolean;
}

export interface UseBatchOperationReturn<TInput, TResult> {
  /** Current state of the batch operation */
  state: BatchOperationState<TResult>;

  /**
   * Execute a batch operation
   * @param items - Array of items to process
   * @param processor - Function to process each item
   * @param getItemId - Optional function to get a display ID for each item
   */
  execute: (
    items: TInput[],
    processor: (item: TInput, index: number) => Promise<TResult>,
    getItemId?: (item: TInput) => string
  ) => Promise<BatchProcessorResult<TResult>>;

  /** Abort the current batch operation */
  abort: () => void;

  /** Reset the state to initial values */
  reset: () => void;

  /** Get failed items for retry */
  getFailedItems: (items: TInput[]) => TInput[];

  /** Retry only failed items */
  retryFailed: (
    items: TInput[],
    processor: (item: TInput, index: number) => Promise<TResult>,
    getItemId?: (item: TInput) => string
  ) => Promise<BatchProcessorResult<TResult>>;
}

const initialState: BatchOperationState<any> = {
  isRunning: false,
  progress: { completed: 0, total: 0, percentage: 0 },
  results: [],
  successCount: 0,
  errorCount: 0,
  aborted: false
};

/**
 * Hook for managing batch operations with React state
 *
 * @example
 * ```typescript
 * const batchOp = useBatchOperation<string, Task>({
 *   concurrency: 10,
 *   retry: { maxRetries: 3 }
 * });
 *
 * const handleUpdate = async () => {
 *   const result = await batchOp.execute(
 *     selectedTaskIds,
 *     async (taskId) => {
 *       await updateTask(taskId);
 *       return await fetchTask(taskId);
 *     },
 *     (taskId) => taskId
 *   );
 *
 *   if (result.errorCount > 0) {
 *     alert(`Completed with ${result.errorCount} errors`);
 *   }
 * };
 *
 * return (
 *   <div>
 *     {batchOp.state.isRunning && (
 *       <ProgressBar
 *         value={batchOp.state.progress.percentage}
 *         label={`${batchOp.state.progress.completed} / ${batchOp.state.progress.total}`}
 *       />
 *     )}
 *     <button onClick={handleUpdate}>Update Tasks</button>
 *     {batchOp.state.isRunning && (
 *       <button onClick={batchOp.abort}>Cancel</button>
 *     )}
 *   </div>
 * );
 * ```
 */
export function useBatchOperation<TInput, TResult>(
  config?: BatchOperationConfig
): UseBatchOperationReturn<TInput, TResult> {
  const [state, setState] = useState<BatchOperationState<TResult>>(initialState);

  const abortControllerRef = useRef<AbortController | null>(null);

  const execute = useCallback(
    async (
      items: TInput[],
      processor: (item: TInput, index: number) => Promise<TResult>,
      getItemId?: (item: TInput) => string
    ): Promise<BatchProcessorResult<TResult>> => {
      // Reset state for new operation
      setState({
        isRunning: true,
        progress: { completed: 0, total: items.length, percentage: 0 },
        results: [],
        successCount: 0,
        errorCount: 0,
        currentItem: undefined,
        aborted: false
      });

      // Create new abort controller
      abortControllerRef.current = new AbortController();

      // Wrap processor with retry logic if configured
      const finalProcessor = config?.retry ? withRetry(processor, config.retry) : processor;

      try {
        const result = await createBatchProcessor({
          items,
          processor: finalProcessor,
          concurrency: config?.concurrency || 5,
          abortSignal: abortControllerRef.current.signal,
          onItemStart: (item, index) => {
            setState((prev) => ({
              ...prev,
              currentItem: getItemId ? getItemId(item) : `Item ${index + 1}`
            }));
          },
          onProgress: (completed, total) => {
            setState((prev) => ({
              ...prev,
              progress: {
                completed,
                total,
                percentage: Math.round((completed / total) * 100)
              }
            }));
          }
        });

        // Update final state
        setState({
          isRunning: false,
          progress: {
            completed: result.results.length,
            total: items.length,
            percentage: 100
          },
          results: result.results,
          successCount: result.successCount,
          errorCount: result.errorCount,
          currentItem: undefined,
          aborted: result.aborted
        });

        return result;
      } catch (error) {
        // Handle unexpected errors
        setState((prev) => ({
          ...prev,
          isRunning: false,
          currentItem: undefined
        }));
        throw error;
      }
    },
    [config?.concurrency, config?.retry]
  );

  const abort = useCallback(() => {
    abortControllerRef.current?.abort();
    setState((prev) => ({
      ...prev,
      isRunning: false,
      currentItem: undefined,
      aborted: true
    }));
  }, []);

  const reset = useCallback(() => {
    setState(initialState);
  }, []);

  const getFailedItems = useCallback(
    (items: TInput[]): TInput[] => {
      return state.results
        .filter((r) => r && !r.success)
        .map((r) => {
          const index = r.index;
          return index >= 0 && index < items.length ? items[index] : undefined;
        })
        .filter((item): item is TInput => item !== undefined);
    },
    [state.results]
  );

  const retryFailed = useCallback(
    async (
      items: TInput[],
      processor: (item: TInput, index: number) => Promise<TResult>,
      getItemId?: (item: TInput) => string
    ): Promise<BatchProcessorResult<TResult>> => {
      const failedItems = getFailedItems(items);
      return execute(failedItems, processor, getItemId);
    },
    [execute, getFailedItems]
  );

  return {
    state,
    execute,
    abort,
    reset,
    getFailedItems,
    retryFailed
  };
}
