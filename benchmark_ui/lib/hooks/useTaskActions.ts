/**
 * Custom hook for task action handlers
 * Centralizes all task-related actions like create, update, delete, export, etc.
 */

import type { TestCase } from '@/components/devtools/benchmark-types';
import { MODAL_API_BASE_URL } from '@/components/devtools/benchmark-types';
import { useState } from 'react';
import { useTaskManagement } from './useTaskManagement';

interface UseTaskActionsProps {
  selectedTasks: Set<string>;
  setSelectedTasks: (tasks: Set<string>) => void;
  selectedTags: Set<string>;
}

export function useTaskActions({
  selectedTasks,
  setSelectedTasks,
  selectedTags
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
      // Show confirmation
      const confirmMessage = `Export tasks with tags: ${tagsArray.join(', ')}?\n\nThis will download a single zip file containing all matching tasks.`;
      if (!confirm(confirmMessage)) {
        return;
      }

      setIsExportingByTags(true);

      // Proceed with export using POST method as per API documentation
      const formData = new FormData();
      tagsArray.forEach((tag) => {
        formData.append('tags', tag);
      });
      formData.append('require_all', 'false');

      console.log('Exporting with URL:', `${MODAL_API_BASE_URL}/export-tests-by-tags`);
      console.log('FormData contents:', Array.from(formData.entries()));

      const response = await fetch(`${MODAL_API_BASE_URL}/export-tests-by-tags`, {
        method: 'POST',
        body: formData
      });

      if (response.ok) {
        const blob = await response.blob();
        const downloadUrl = window.URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = downloadUrl;
        link.download = `tasks_export_${tagsArray.join('_')}_${new Date().toISOString().split('T')[0]}.zip`;
        link.style.display = 'none';
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        window.URL.revokeObjectURL(downloadUrl);

        alert(`Successfully exported tasks with tags: ${tagsArray.join(', ')}`);
      } else {
        const errorText = await response.text();
        console.error('Export API error response:', errorText);
        throw new Error(
          `Failed to export tasks by tags: ${response.status} ${response.statusText} - ${errorText}`
        );
      }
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

  const handleCreateTask = async (formData: FormData) => {
    setIsCreatingTask(true);
    setOperationCompleted(false);
    try {
      const response = await fetch(`${MODAL_API_BASE_URL}/create-test`, {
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
    window.open(`${MODAL_API_BASE_URL}/export-test/${task.task_id}`, '_blank');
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
