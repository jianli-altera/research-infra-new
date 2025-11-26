/**
 * Custom hook for task action handlers
 * Centralizes all task-related actions like create, update, delete, export, etc.
 */

import type { TestCase } from '@/components/devtools/benchmark-types';
import { MODAL_API_BASE_URL } from '@/components/devtools/benchmark-types';
import { authenticatedFetch, getAuthenticatedUrl } from '@/lib/api-client';
import * as api from '@/lib/api/tasksApi';
import { useState } from 'react';
import { useTaskManagement } from './useTaskManagement';

interface UseTaskActionsProps {
  selectedTasks: Set<string>;
  setSelectedTasks: (tasks: Set<string>) => void;
  selectedTags: Set<string>;
  tagFilterMode: 'AND' | 'OR';
}

export function useTaskActions({
  selectedTasks,
  setSelectedTasks,
  selectedTags,
  tagFilterMode
}: UseTaskActionsProps) {
  const taskManagement = useTaskManagement();

  const [isDeleting, setIsDeleting] = useState(false);
  const [isGeneratingDiffs, setIsGeneratingDiffs] = useState(false);
  const [isExportingByTags, setIsExportingByTags] = useState(false);
  const [isCreatingTask, setIsCreatingTask] = useState(false);
  const [isUpdatingTask, setIsUpdatingTask] = useState(false);
  const [operationCompleted, setOperationCompleted] = useState(false);

  const handleGenerateGoldenDiffs = async () => {
    const selectedTaskIds = Array.from(selectedTasks);
    if (selectedTaskIds.length === 0) {
      alert('Please select at least one task to generate diffs for');
      return;
    }

    if (!confirm(`Generate golden diffs for ${selectedTaskIds.length} task(s)?`)) {
      return;
    }

    setIsGeneratingDiffs(true);
    const result = await taskManagement.generateGoldenDiffs(selectedTaskIds);
    setIsGeneratingDiffs(false);

    if (result.success) {
      alert(result.message);
      // Return success to trigger refresh in page.tsx
      return { success: true };
    } else {
      alert(`Error: ${result.error}`);
      return { success: false };
    }
  };

  const handleBatchDelete = async () => {
    const selectedTaskIds = Array.from(selectedTasks);
    if (selectedTaskIds.length === 0) {
      alert('Please select at least one task to delete');
      return;
    }

    if (!confirm(`Delete ${selectedTaskIds.length} task(s)?`)) {
      return;
    }

    setIsDeleting(true);
    const result = await taskManagement.deleteBatchTasks(selectedTaskIds);
    setIsDeleting(false);

    if (result.success) {
      setSelectedTasks(new Set());
      alert(`Successfully deleted ${result.deleted_count} tasks`);
      // Return success to trigger refresh in page.tsx
      return { success: true, deleted_count: result.deleted_count };
    } else {
      alert(`Error: ${result.error}`);
      return { success: false };
    }
  };

  const handleExportByTags = async () => {
    if (selectedTags.size === 0) return;

    const tagsArray = Array.from(selectedTags);

    try {
      // Show confirmation - export always uses OR logic regardless of current filter mode
      const confirmMessage = `Export tasks that have ANY of these tags: ${tagsArray.join(', ')}?\n\nNote: Export always uses OR logic (tasks with any selected tag), regardless of the current filter mode.\n\nThis will download a single zip file containing all matching tasks.`;
      if (!confirm(confirmMessage)) {
        return;
      }

      setIsExportingByTags(true);

      // Use the proper API function - always use OR logic for export
      const blob = await api.exportTasksByTags(tagsArray, false);

      // Create download
      const downloadUrl = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = downloadUrl;
      link.download = `tasks_export_${tagsArray.join('_')}_${new Date().toISOString().split('T')[0]}.zip`;
      link.style.display = 'none';
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(downloadUrl);

      const successMessage = `Successfully exported tasks that have ANY of these tags: ${tagsArray.join(', ')}`;
      alert(successMessage);
    } catch (error) {
      console.error('Error exporting tasks by tags:', error);
      if (error instanceof TypeError && error.message === 'Failed to fetch') {
        alert(
          'Network error: Unable to reach the export API. Please check your connection and try again.'
        );
      } else {
        alert(`Error exporting tasks: ${error instanceof Error ? error.message : String(error)}`);
      }
    } finally {
      setIsExportingByTags(false);
    }
  };

  const handleCreateTask = async (formData: FormData, authToken?: string) => {
    setIsCreatingTask(true);
    setOperationCompleted(false);
    try {
      // Use authenticatedFetch which handles JWT token from localStorage automatically
      const response = await authenticatedFetch(`${MODAL_API_BASE_URL}/create-test`, {
        method: 'POST',
        body: formData
      });

      if (response.ok) {
        const result = await response.json();
        setOperationCompleted(true);
        // Don't reset loading flag here - let the dialog close handler do it
        return { success: true, data: result };
      } else {
        const error = await response.text();
        setIsCreatingTask(false);
        return { success: false, error: error || 'Failed to create task' };
      }
    } catch (error) {
      console.error('Error creating task:', error);
      setIsCreatingTask(false);
      return {
        success: false,
        error: error instanceof Error ? error.message : 'Unknown error occurred'
      };
    }
  };

  const handleUpdateTask = async (taskId: string, formData: FormData) => {
    setIsUpdatingTask(true);
    setOperationCompleted(false);
    try {
      const result = await taskManagement.updateTask(taskId, formData);
      setOperationCompleted(true);
      // Don't reset loading flag here - let the dialog close handler do it
      return { success: true, data: result };
    } catch (error) {
      setIsUpdatingTask(false);
      return {
        success: false,
        error: error instanceof Error ? error.message : 'Unknown error occurred'
      };
    }
  };

  const handleDownloadTask = async (task: TestCase) => {
    // Open the download URL directly - browser will download the zip file
    const url = getAuthenticatedUrl(`${MODAL_API_BASE_URL}/export-test/${task.task_id}`);
    window.open(url, '_blank');
  };

  const resetLoadingFlags = () => {
    setIsCreatingTask(false);
    setIsUpdatingTask(false);
    setOperationCompleted(false);
  };

  return {
    // State
    isDeleting,
    isGeneratingDiffs,
    isExportingByTags,
    isCreatingTask,
    isUpdatingTask,
    operationCompleted,

    // Actions
    handleGenerateGoldenDiffs,
    handleBatchDelete,
    handleExportByTags,
    handleCreateTask,
    handleUpdateTask,
    handleDownloadTask,
    resetLoadingFlags
  };
}
