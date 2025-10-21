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
    } else {
      alert(`Error: ${result.error}`);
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
      alert(`Successfully deleted ${result.deleted_count} tasks`);
      setSelectedTasks(new Set());
    } else {
      alert(`Error: ${result.error}`);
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
    try {
      const response = await fetch(`${MODAL_API_BASE_URL}/create-test`, {
        method: 'POST',
        body: formData
      });

      if (response.ok) {
        const result = await response.json();
        // Refresh the task list
        await taskManagement.fetchTasks(1, false);
        // Dialog will close itself after successful return
        return result;
      } else {
        const error = await response.text();
        throw new Error(error || 'Failed to create task');
      }
    } catch (error) {
      console.error('Error creating task:', error);
      throw error; // Re-throw so dialog can handle it
    }
  };

  const handleUpdateTask = async (taskId: string, formData: FormData) => {
    const result = await taskManagement.updateTask(taskId, formData);
    return result;
  };

  const handleDownloadTask = async (task: TestCase) => {
    window.open(`${process.env.NEXT_PUBLIC_API_URL || ''}/export-test/${task.task_id}`, '_blank');
  };

  return {
    // State
    isDeleting,
    isGeneratingDiffs,
    isExportingByTags,

    // Actions
    handleGenerateGoldenDiffs,
    handleBatchDelete,
    handleExportByTags,
    handleCreateTask,
    handleUpdateTask,
    handleDownloadTask
  };
}
