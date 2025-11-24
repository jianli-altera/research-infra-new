/**
 * API layer for task management operations
 * Centralizes all fetch calls to the backend
 */

import type { TestCase } from '@/components/devtools/benchmark-types';
import { MODAL_API_BASE_URL } from '@/components/devtools/benchmark-types';
import { authenticatedFetch } from '@/lib/api-client';

export interface FetchTasksParams {
  page?: number;
  pageSize?: number;
  search?: string;
  tags?: string[];
  requireAll?: boolean;
}

export interface PaginatedTasksResponse {
  tests: TestCase[];
  pagination: {
    page: number;
    page_size: number;
    total_pages: number;
    total_count: number;
    has_next: boolean;
    has_prev: boolean;
  };
}

/**
 * Fetch tasks with pagination and filtering
 */
export async function fetchTasks(params: FetchTasksParams): Promise<PaginatedTasksResponse> {
  const { page = 1, pageSize = 100, search, tags, requireAll = false } = params;

  const url = new URL(`${MODAL_API_BASE_URL}/benchmark/tasks`);
  url.searchParams.set('page', page.toString());
  url.searchParams.set('page_size', pageSize.toString());

  if (search) {
    url.searchParams.set('search', search);
  }

  if (tags && tags.length > 0) {
    tags.forEach((tag) => url.searchParams.append('tags', tag));
    url.searchParams.set('require_all', requireAll.toString());
  }

  const response = await authenticatedFetch(url.toString(), { cache: 'no-store' });
  if (!response.ok) {
    throw new Error('Failed to fetch tasks');
  }

  return response.json();
}

/**
 * Fetch all available tags
 */
export async function fetchAllTags(): Promise<string[]> {
  const response = await authenticatedFetch(`${MODAL_API_BASE_URL}/tags`, { cache: 'no-store' });
  if (!response.ok) {
    throw new Error('Failed to fetch tags');
  }

  return response.json();
}

/**
 * Fetch tasks by specific tags
 */
export async function fetchTasksByTags(tags: string[]): Promise<TestCase[]> {
  const response = await authenticatedFetch(`${MODAL_API_BASE_URL}/tests-by-tags`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({ tags })
  });

  if (!response.ok) {
    const errorData = await response.json();
    throw new Error(errorData.error || 'Failed to fetch tasks by tags');
  }

  const data = await response.json();
  return Array.isArray(data) ? data : [];
}

/**
 * Export tasks by tags as a zip file
 */
export async function exportTasksByTags(
  tags: string[],
  requireAll: boolean = false
): Promise<Blob> {
  const formData = new FormData();
  tags.forEach((tag) => formData.append('tags', tag));
  formData.append('require_all', requireAll.toString());

  const response = await authenticatedFetch(`${MODAL_API_BASE_URL}/export-tests-by-tags`, {
    method: 'POST',
    body: formData
  });

  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(
      `Failed to export tasks: ${response.status} ${response.statusText} - ${errorText}`
    );
  }

  return response.blob();
}

/**
 * Delete a single task by ID
 */
export async function deleteTask(taskId: string): Promise<void> {
  const response = await authenticatedFetch(`${MODAL_API_BASE_URL}/delete-test/${taskId}`, {
    method: 'DELETE'
  });

  if (!response.ok) {
    throw new Error('Failed to delete task');
  }
}

/**
 * Delete multiple tasks in a batch
 */
export async function deleteTasks(taskIds: string[]): Promise<{ deleted_count: number }> {
  const response = await authenticatedFetch(`${MODAL_API_BASE_URL}/delete-tests-batch`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({ task_ids: taskIds })
  });

  if (!response.ok) {
    const data = await response.json();
    throw new Error(data.error || 'Failed to delete tasks');
  }

  return response.json();
}

/**
 * Generate golden diffs for selected tasks
 */
export async function regenerateGoldenDiffs(taskIds: string[]): Promise<{ message: string }> {
  const formData = new FormData();
  taskIds.forEach((id) => formData.append('test_ids', id));

  const response = await authenticatedFetch(`${MODAL_API_BASE_URL}/regenerate-golden-diffs`, {
    method: 'POST',
    body: formData
  });

  if (!response.ok) {
    throw new Error('Failed to regenerate golden diffs');
  }

  return response.json();
}

/**
 * Create a new task
 */
export async function createTask(
  formData: FormData,
  authToken?: string
): Promise<{ message: string }> {
  // Note: authenticatedFetch handles authorization automatically
  const response = await authenticatedFetch(`${MODAL_API_BASE_URL}/create-test`, {
    method: 'POST',
    body: formData
  });

  if (!response.ok) {
    const error = await response.text();
    throw new Error(error || 'Failed to create task');
  }

  return response.json();
}

/**
 * Update an existing task
 */
export async function updateTask(taskId: string, formData: FormData): Promise<{ message: string }> {
  const response = await authenticatedFetch(`${MODAL_API_BASE_URL}/update-test/${taskId}`, {
    method: 'PUT',
    body: formData
  });

  if (!response.ok) {
    const error = await response.text();
    throw new Error(error || 'Failed to update task');
  }

  return response.json();
}

/**
 * Fetch a single task by ID
 */
export async function fetchTaskById(taskId: string): Promise<TestCase> {
  const response = await authenticatedFetch(`${MODAL_API_BASE_URL}/tests/${taskId}`);

  if (!response.ok) {
    throw new Error('Failed to fetch task');
  }

  return response.json();
}

/**
 * Update tags for a specific task
 */
export async function setTaskTags(taskId: string, tags: string[]): Promise<void> {
  const response = await authenticatedFetch(`${MODAL_API_BASE_URL}/set-test-tags/${taskId}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({ tags })
  });

  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(errorText || 'Failed to set tags');
  }
}
