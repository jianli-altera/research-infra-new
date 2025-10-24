/**
 * Generic batch processor for running async operations with controlled concurrency
 *
 * Features:
 * - Controlled concurrency (prevents overwhelming the server)
 * - Per-item error handling (failures don't stop the batch)
 * - Progress tracking
 * - Cancellation support
 * - Detailed results with success/error breakdown
 */

import pLimit from 'p-limit';

export interface BatchProcessorConfig<TInput, TResult> {
  /** Array of items to process */
  items: TInput[];

  /** Function to process each item */
  processor: (item: TInput, index: number) => Promise<TResult>;

  /** Maximum number of concurrent operations (default: 5) */
  concurrency?: number;

  /** Called when an item starts processing */
  onItemStart?: (item: TInput, index: number) => void;

  /** Called when an item completes successfully */
  onItemComplete?: (item: TInput, index: number, result: TResult) => void;

  /** Called when an item fails */
  onItemError?: (item: TInput, index: number, error: Error) => void;

  /** Called after each item completes (success or failure) */
  onProgress?: (completed: number, total: number) => void;

  /** AbortSignal to cancel the batch operation */
  abortSignal?: AbortSignal;
}

export interface BatchProcessorResult<TResult> {
  /** Results for each item (in original order) */
  results: Array<
    | { success: true; data: TResult; index: number }
    | { success: false; error: Error; index: number; aborted?: boolean }
  >;

  /** Number of successful operations */
  successCount: number;

  /** Number of failed operations */
  errorCount: number;

  /** Whether the operation was aborted */
  aborted: boolean;
}

/**
 * Process a batch of items with controlled concurrency
 *
 * @example
 * ```typescript
 * const result = await createBatchProcessor({
 *   items: taskIds,
 *   processor: async (taskId) => {
 *     await updateTask(taskId);
 *     return await fetchTask(taskId);
 *   },
 *   concurrency: 10,
 *   onProgress: (completed, total) => {
 *     console.log(`Progress: ${completed}/${total}`);
 *   }
 * });
 *
 * console.log(`Success: ${result.successCount}, Failed: ${result.errorCount}`);
 * ```
 */
export async function createBatchProcessor<TInput, TResult>(
  config: BatchProcessorConfig<TInput, TResult>
): Promise<BatchProcessorResult<TResult>> {
  const {
    items,
    processor,
    concurrency = 5,
    onItemStart,
    onItemComplete,
    onItemError,
    onProgress,
    abortSignal
  } = config;

  // Initialize concurrency limiter
  const limit = pLimit(concurrency);

  // Store results in order - initialize with placeholder aborted results
  // This ensures no undefined entries in the results array, preventing TypeError
  // when consuming components access properties on result objects
  const results: BatchProcessorResult<TResult>['results'] = items.map((_, index) => ({
    success: false,
    error: new Error('Batch operation aborted'),
    index,
    aborted: true
  }));

  let completed = 0;

  // Create a task for each item
  const tasks = items.map((item, index) =>
    limit(async () => {
      // Check for abort before starting
      if (abortSignal?.aborted) {
        // Result is already initialized as aborted, just update progress
        completed++;
        onProgress?.(completed, items.length);
        return;
      }

      // Notify start
      onItemStart?.(item, index);

      try {
        // Process the item
        const result = await processor(item, index);

        // Store success result
        results[index] = { success: true, data: result, index };

        // Notify completion
        onItemComplete?.(item, index, result);
      } catch (error) {
        // Convert to Error type
        const err = error instanceof Error ? error : new Error(String(error));

        // Store error result
        results[index] = { success: false, error: err, index, aborted: false };

        // Notify error
        onItemError?.(item, index, err);
      }

      // Update progress
      completed++;
      onProgress?.(completed, items.length);
    })
  );

  // Wait for all tasks to complete
  try {
    await Promise.all(tasks);
  } catch (error) {
    // If aborted, some tasks may throw - abort status will be determined from results
  }

  // All results are now guaranteed to be initialized (either as aborted or actual results)

  // Calculate final counts
  const successCount = results.filter((r) => r && r.success).length;
  const errorCount = results.filter((r) => r && !r.success).length;

  // Determine if any tasks were aborted by checking the dedicated abort flag
  const wasAborted = results.some((r) => r && !r.success && r.aborted === true);

  return {
    results,
    successCount,
    errorCount,
    aborted: wasAborted
  };
}

/**
 * Retry configuration for batch operations
 */
export interface RetryConfig {
  /** Maximum number of retry attempts (default: 3) */
  maxRetries?: number;

  /** Delay between retries in milliseconds (default: 1000) */
  retryDelay?: number;

  /** Whether to use exponential backoff (default: true) */
  exponentialBackoff?: boolean;

  /** Function to determine if error is retryable (default: retry 5xx and network errors) */
  shouldRetry?: (error: Error, attempt: number) => boolean;
}

/**
 * Default retry logic: retry on server errors and network failures
 */
function defaultShouldRetry(error: Error, attempt: number): boolean {
  const message = error.message.toLowerCase();

  // Retry on network errors
  if (message.includes('network') || message.includes('timeout') || message.includes('fetch')) {
    return true;
  }

  // Retry on server errors (5xx)
  if (message.includes('500') || message.includes('503') || message.includes('504')) {
    return true;
  }

  // Don't retry client errors (4xx)
  return false;
}

/**
 * Wrap a processor function with retry logic
 *
 * @example
 * ```typescript
 * const result = await createBatchProcessor({
 *   items: taskIds,
 *   processor: withRetry(
 *     async (taskId) => await updateTask(taskId),
 *     { maxRetries: 3, exponentialBackoff: true }
 *   )
 * });
 * ```
 */
export function withRetry<TInput, TResult>(
  processor: (item: TInput, index: number) => Promise<TResult>,
  config?: RetryConfig
): (item: TInput, index: number) => Promise<TResult> {
  const {
    maxRetries = 3,
    retryDelay = 1000,
    exponentialBackoff = true,
    shouldRetry = defaultShouldRetry
  } = config || {};

  return async (item: TInput, index: number): Promise<TResult> => {
    let lastError: Error | undefined;

    for (let attempt = 1; attempt <= maxRetries; attempt++) {
      try {
        return await processor(item, index);
      } catch (error) {
        lastError = error instanceof Error ? error : new Error(String(error));

        // Check if we should retry
        const canRetry = attempt < maxRetries && shouldRetry(lastError, attempt);

        if (!canRetry) {
          throw lastError;
        }

        // Calculate delay with optional exponential backoff
        const delay = exponentialBackoff ? retryDelay * Math.pow(2, attempt - 1) : retryDelay;

        // Wait before retry
        await new Promise((resolve) => setTimeout(resolve, delay));
      }
    }

    throw lastError!;
  };
}
