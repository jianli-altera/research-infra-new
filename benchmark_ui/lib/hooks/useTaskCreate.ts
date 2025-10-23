'use client';

import { processTestFiles, TestCaseData } from '@/components/devtools/utils';
import { useCallback, useState } from 'react';

export function useTaskCreate() {
  const [newTask, setNewTask] = useState<TestCaseData>({
    taskId: '',
    userQuery: '',
    initialFile: null,
    supplementaryFiles: [],
    goldenFile: null,
    goldenQuery: '',
    tags: []
  });

  const [taskIdError, setTaskIdError] = useState('');
  const [tagInput, setTagInput] = useState('');
  const [tagError, setTagError] = useState('');
  const [isDragging, setIsDragging] = useState(false);
  const [isImportedFromFolder, setIsImportedFromFolder] = useState(false);

  // Validation function for task ID
  const validateTaskId = useCallback((value: string): boolean => {
    const validPattern = /^[a-zA-Z0-9_]*$/;
    return validPattern.test(value);
  }, []);

  // Process folder drop
  const processFolderDrop = useCallback(async (items: DataTransferItemList) => {
    const files: File[] = [];
    let folderName = '';

    const processEntry = async (entry: FileSystemEntry): Promise<void> => {
      if (entry.isFile) {
        const fileEntry = entry as FileSystemFileEntry;
        const file = await new Promise<File>((resolve) => {
          fileEntry.file(resolve);
        });
        files.push(file);
      } else if (entry.isDirectory) {
        const dirEntry = entry as FileSystemDirectoryEntry;
        const reader = dirEntry.createReader();
        const entries = await new Promise<FileSystemEntry[]>((resolve) => {
          reader.readEntries(resolve);
        });
        for (const childEntry of entries) {
          await processEntry(childEntry);
        }
      }
    };

    for (let i = 0; i < items.length; i++) {
      const item = items[i];
      const entry = item.webkitGetAsEntry?.();
      if (entry) {
        if (entry.isDirectory) {
          folderName = entry.name;
          await processEntry(entry);
        } else if (entry.isFile) {
          const fileEntry = entry as FileSystemFileEntry;
          const file = await new Promise<File>((resolve) => {
            fileEntry.file(resolve);
          });
          files.push(file);
        }
      }
    }

    if (files.length === 0) {
      return null;
    }

    const parsedResult = await processTestFiles(files);
    if (parsedResult) {
      return {
        ...parsedResult,
        taskId: folderName || parsedResult.taskId
      };
    }
    return null;
  }, []);

  // Drag handlers
  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  }, []);

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
  }, []);

  const handleDrop = useCallback(
    async (e: React.DragEvent) => {
      e.preventDefault();
      setIsDragging(false);

      const items = e.dataTransfer.items;
      if (!items) return;

      const result = await processFolderDrop(items);
      if (result) {
        setNewTask(result);
        setIsImportedFromFolder(true);
      }
    },
    [processFolderDrop]
  );

  // Tag handling
  const handleAddTag = useCallback(() => {
    const tag = tagInput.trim();

    if (!tag) {
      setTagError('Tag cannot be empty');
      return;
    }

    if (newTask.tags.includes(tag)) {
      setTagError('Tag already exists');
      return;
    }

    setNewTask((prev) => ({ ...prev, tags: [...prev.tags, tag] }));
    setTagInput('');
    setTagError('');
  }, [tagInput, newTask.tags]);

  const handleRemoveTag = useCallback((tagToRemove: string) => {
    setNewTask((prev) => ({
      ...prev,
      tags: prev.tags.filter((t) => t !== tagToRemove)
    }));
  }, []);

  // Clear/reset
  const handleClear = useCallback(() => {
    setNewTask({
      taskId: '',
      userQuery: '',
      initialFile: null,
      supplementaryFiles: [],
      goldenFile: null,
      goldenQuery: '',
      tags: []
    });
    setTaskIdError('');
    setTagInput('');
    setTagError('');
    setIsImportedFromFolder(false);
  }, []);

  // Submit
  const handleSubmit = useCallback(
    async (
      onSave: (formData: FormData) => Promise<{ success: boolean; data?: any; error?: string }>
    ) => {
      if (!newTask.taskId || !newTask.taskId.trim()) {
        alert('Task ID is required');
        return false;
      }

      if (!validateTaskId(newTask.taskId)) {
        alert('Task ID can only contain letters, numbers, and underscores');
        return false;
      }

      const formData = new FormData();
      formData.append('task_id', newTask.taskId);
      formData.append('user_query', newTask.userQuery);

      if (newTask.initialFile) {
        formData.append('initial_file', newTask.initialFile);
      }

      newTask.supplementaryFiles.forEach((file) => {
        formData.append('supplementary_files', file);
      });

      if (newTask.goldenFile) {
        formData.append('golden_file', newTask.goldenFile);
      }

      if (newTask.goldenQuery) {
        formData.append('golden_query', newTask.goldenQuery);
      }

      newTask.tags.forEach((tag) => {
        formData.append('tags', tag);
      });

      const result = await onSave(formData);
      if (result.success) {
        handleClear();
        return true;
      } else {
        alert(`Failed to create task: ${result.error || 'Unknown error'}`);
        return false;
      }
    },
    [newTask, validateTaskId, handleClear]
  );

  return {
    // State
    newTask,
    setNewTask,
    taskIdError,
    setTaskIdError,
    tagInput,
    setTagInput,
    tagError,
    setTagError,
    isDragging,
    isImportedFromFolder,

    // Methods
    validateTaskId,
    handleDragOver,
    handleDragLeave,
    handleDrop,
    handleAddTag,
    handleRemoveTag,
    handleClear,
    handleSubmit
  };
}
