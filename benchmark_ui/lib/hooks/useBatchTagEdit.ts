'use client';

import { useCallback, useEffect, useState } from 'react';

export type TagOperation = 'add' | 'replace' | 'remove';

interface TagOperationData {
  type: TagOperation;
  addTags: string[];
  replaceFrom: string;
  replaceTo: string;
  removeTags: string[];
}

interface UseBatchTagEditProps {
  open: boolean;
  selectedTaskIds: string[];
  apiUrl: string;
}

export function useBatchTagEdit({ open, selectedTaskIds, apiUrl }: UseBatchTagEditProps) {
  const [loading, setLoading] = useState(false);
  const [operation, setOperation] = useState<TagOperation>('add');
  const [error, setError] = useState<string | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);

  // Add tags state
  const [addTagInput, setAddTagInput] = useState('');
  const [tagsToAdd, setTagsToAdd] = useState<string[]>([]);

  // Replace tags state
  const [replaceFrom, setReplaceFrom] = useState('');
  const [replaceTo, setReplaceTo] = useState('');

  // Remove tags state
  const [tagsToRemove, setTagsToRemove] = useState<string[]>([]);

  // Existing tags from selected tasks (with counts)
  const [existingTags, setExistingTags] = useState<Map<string, number>>(new Map());
  const [loadingTags, setLoadingTags] = useState(false);

  // Cache task data to avoid redundant API calls
  const [tasksCache, setTasksCache] = useState<Map<string, any>>(new Map());

  const clearAllInputs = useCallback(() => {
    setAddTagInput('');
    setTagsToAdd([]);
    setReplaceFrom('');
    setReplaceTo('');
    setTagsToRemove([]);
    setOperation('add');
    setError(null);
    setWarnings([]);
  }, []);

  // Fetch existing tags from selected tasks
  const fetchExistingTags = useCallback(async () => {
    if (selectedTaskIds.length === 0) return;

    setLoadingTags(true);
    const tagCounts = new Map<string, number>();
    const tasksData = new Map<string, any>();

    try {
      const fetchPromises = selectedTaskIds.map(async (taskId) => {
        try {
          const response = await fetch(`${apiUrl}/tests/${taskId}`);
          if (response.ok) {
            const task = await response.json();
            return { taskId, task };
          }
          return { taskId, task: null };
        } catch (error) {
          console.error(`Error fetching task ${taskId}:`, error);
          return { taskId, task: null };
        }
      });

      const results = await Promise.all(fetchPromises);

      for (const { taskId, task } of results) {
        if (task) {
          tasksData.set(taskId, task);
          const tags = task.tags || [];
          for (const tag of tags) {
            tagCounts.set(tag, (tagCounts.get(tag) || 0) + 1);
          }
        }
      }

      setExistingTags(tagCounts);
      setTasksCache(tasksData);
    } catch (error) {
      console.error('Error fetching tags:', error);
    } finally {
      setLoadingTags(false);
    }
  }, [selectedTaskIds, apiUrl]);

  // Clear inputs and fetch tags when dialog opens
  useEffect(() => {
    if (open) {
      clearAllInputs();
      fetchExistingTags();
    }
  }, [open, selectedTaskIds, clearAllInputs, fetchExistingTags]);

  // Clear other tabs' state when switching operations
  useEffect(() => {
    if (operation === 'add') {
      setReplaceFrom('');
      setReplaceTo('');
      setTagsToRemove([]);
    } else if (operation === 'replace') {
      setTagsToAdd([]);
      setAddTagInput('');
      setTagsToRemove([]);
    } else if (operation === 'remove') {
      setTagsToAdd([]);
      setAddTagInput('');
      setReplaceFrom('');
      setReplaceTo('');
      setTagsToRemove([]);
    }
    setWarnings([]);
    setError(null);
  }, [operation]);

  // Validate tag format
  const validateTag = useCallback((tag: string): { valid: boolean; error?: string } => {
    if (!tag || tag.trim().length === 0) {
      return { valid: false, error: 'Tag cannot be empty' };
    }
    if (tag.trim() !== tag) {
      return { valid: false, error: 'Tag cannot have leading or trailing whitespace' };
    }
    if (tag.includes(',')) {
      return { valid: false, error: 'Tag cannot contain commas' };
    }
    if (tag.includes(';')) {
      return { valid: false, error: 'Tag cannot contain semicolons' };
    }
    if (tag.length > 50) {
      return { valid: false, error: 'Tag is too long (max 50 characters)' };
    }
    if (/^\s+$/.test(tag)) {
      return { valid: false, error: 'Tag cannot be only whitespace' };
    }
    return { valid: true };
  }, []);

  const handleAddTag = useCallback(() => {
    const tag = addTagInput.trim();
    const validation = validateTag(tag);

    if (!validation.valid) {
      setError(validation.error || 'Invalid tag');
      return;
    }

    if (!tag) return;

    if (tagsToAdd.includes(tag)) {
      setError(`Tag "${tag}" is already in the list`);
      return;
    }

    setTagsToAdd([...tagsToAdd, tag]);
    setAddTagInput('');
    setError(null);
  }, [addTagInput, tagsToAdd, validateTag]);

  const handleRemoveAddTag = useCallback((tagToRemove: string) => {
    setTagsToAdd((prev) => prev.filter((tag) => tag !== tagToRemove));
  }, []);

  const handleRemoveRemoveTag = useCallback((tagToRemove: string) => {
    setTagsToRemove((prev) => prev.filter((tag) => tag !== tagToRemove));
  }, []);

  const applyTagOperations = useCallback(
    (currentTags: string[], operations: TagOperationData[]): string[] => {
      let tags = [...currentTags];

      for (const op of operations) {
        if (op.type === 'add') {
          for (const tag of op.addTags) {
            if (!tags.includes(tag)) {
              tags.push(tag);
            }
          }
        } else if (op.type === 'replace' && op.replaceFrom && op.replaceTo) {
          const index = tags.indexOf(op.replaceFrom);
          if (index !== -1) {
            tags[index] = op.replaceTo;
          }
        } else if (op.type === 'remove') {
          tags = tags.filter((tag) => !op.removeTags.includes(tag));
        }
      }

      return tags;
    },
    []
  );

  const validateOperations = useCallback(async () => {
    if (selectedTaskIds.length === 0) return { warnings: [], error: null };

    const operations: TagOperationData[] = [];

    if (operation === 'add' && tagsToAdd.length > 0) {
      operations.push({
        type: 'add',
        addTags: tagsToAdd,
        replaceFrom: '',
        replaceTo: '',
        removeTags: []
      });
    } else if (operation === 'replace' && replaceFrom && replaceTo) {
      if (!replaceFrom.trim() || !replaceTo.trim()) {
        return {
          warnings: [],
          error: 'Both "Replace From" and "Replace To" tags are required'
        };
      }
      operations.push({
        type: 'replace',
        addTags: [],
        replaceFrom: replaceFrom.trim(),
        replaceTo: replaceTo.trim(),
        removeTags: []
      });
    } else if (operation === 'remove' && tagsToRemove.length > 0) {
      operations.push({
        type: 'remove',
        addTags: [],
        replaceFrom: '',
        replaceTo: '',
        removeTags: tagsToRemove
      });
    } else {
      return {
        warnings: [],
        error: 'Please specify tags to add, replace, or remove'
      };
    }

    const newWarnings: string[] = [];

    for (const taskId of selectedTaskIds) {
      const task = tasksCache.get(taskId);
      if (!task) continue;

      const currentTags = task.tags || [];
      const newTags = applyTagOperations(currentTags, operations);

      if (newTags.length === 0 && currentTags.length > 0) {
        newWarnings.push(
          `Task "${task.task_key || taskId}" will have no tags after this operation`
        );
      }
    }

    return { warnings: newWarnings, error: null };
  }, [
    selectedTaskIds,
    operation,
    tagsToAdd,
    replaceFrom,
    replaceTo,
    tagsToRemove,
    tasksCache,
    applyTagOperations
  ]);

  const handleSubmit = useCallback(async () => {
    if (selectedTaskIds.length === 0) return { success: false };

    // Validate inputs
    if (operation === 'add' && tagsToAdd.length > 0) {
      for (const tag of tagsToAdd) {
        const validation = validateTag(tag);
        if (!validation.valid) {
          setError(`Invalid tag "${tag}": ${validation.error}`);
          return { success: false };
        }
      }
    }

    if (operation === 'replace') {
      const fromValidation = validateTag(replaceFrom);
      if (!fromValidation.valid) {
        setError(`Invalid "Replace From" tag: ${fromValidation.error}`);
        return { success: false };
      }
      const toValidation = validateTag(replaceTo);
      if (!toValidation.valid) {
        setError(`Invalid "Replace To" tag: ${toValidation.error}`);
        return { success: false };
      }
    }

    if (operation === 'remove' && tagsToRemove.length > 0) {
      for (const tag of tagsToRemove) {
        const validation = validateTag(tag);
        if (!validation.valid) {
          setError(`Invalid tag "${tag}": ${validation.error}`);
          return { success: false };
        }
      }
    }

    setLoading(true);
    setError(null);
    setWarnings([]);

    try {
      const validation = await validateOperations();

      if (validation.error) {
        throw new Error(validation.error);
      }

      if (validation.warnings.length > 0) {
        setWarnings(validation.warnings);
        setLoading(false);
        return { success: false };
      }

      const operations: TagOperationData[] = [];
      if (operation === 'add') {
        operations.push({
          type: 'add',
          addTags: tagsToAdd,
          replaceFrom: '',
          replaceTo: '',
          removeTags: []
        });
      } else if (operation === 'replace') {
        operations.push({
          type: 'replace',
          addTags: [],
          replaceFrom: replaceFrom.trim(),
          replaceTo: replaceTo.trim(),
          removeTags: []
        });
      } else if (operation === 'remove') {
        operations.push({
          type: 'remove',
          addTags: [],
          replaceFrom: '',
          replaceTo: '',
          removeTags: tagsToRemove
        });
      }

      const updatedTasks = [];

      for (const taskId of selectedTaskIds) {
        const task = tasksCache.get(taskId);
        if (!task) continue;

        const currentTags = task.tags || [];
        const newTags = applyTagOperations(currentTags, operations);

        const response = await fetch(`${apiUrl}/set-test-tags/${taskId}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ tags: newTags })
        });

        if (!response.ok) {
          const errorText = await response.text();
          throw new Error(errorText || `Failed to update tags for task ${taskId}`);
        }

        const updatedTaskResponse = await fetch(`${apiUrl}/tests/${taskId}`);
        if (updatedTaskResponse.ok) {
          const updatedTask = await updatedTaskResponse.json();
          updatedTasks.push(updatedTask);
        }
      }

      return { success: true, updatedTasks };
    } catch (error) {
      console.error('Error updating tags:', error);
      setError(error instanceof Error ? error.message : 'Failed to update tags');
      return { success: false };
    } finally {
      setLoading(false);
    }
  }, [
    selectedTaskIds,
    operation,
    tagsToAdd,
    replaceFrom,
    replaceTo,
    tagsToRemove,
    tasksCache,
    apiUrl,
    validateTag,
    validateOperations,
    applyTagOperations
  ]);

  const getAffectedTasksCount = useCallback((): number => {
    let affectedCount = 0;

    for (const taskId of selectedTaskIds) {
      const task = tasksCache.get(taskId);
      if (!task) continue;

      const currentTags = task.tags || [];
      let willBeModified = false;

      if (operation === 'add' && tagsToAdd.length > 0) {
        willBeModified = tagsToAdd.some((tag) => !currentTags.includes(tag));
      } else if (operation === 'replace' && replaceFrom.trim() && replaceTo.trim()) {
        willBeModified = currentTags.includes(replaceFrom.trim());
      } else if (operation === 'remove' && tagsToRemove.length > 0) {
        willBeModified = tagsToRemove.some((tag) => currentTags.includes(tag));
      }

      if (willBeModified) {
        affectedCount++;
      }
    }

    return affectedCount;
  }, [selectedTaskIds, operation, tagsToAdd, replaceFrom, replaceTo, tagsToRemove, tasksCache]);

  return {
    // State
    loading,
    operation,
    setOperation,
    error,
    setError,
    warnings,
    setWarnings,

    // Add tags
    addTagInput,
    setAddTagInput,
    tagsToAdd,
    setTagsToAdd,

    // Replace tags
    replaceFrom,
    setReplaceFrom,
    replaceTo,
    setReplaceTo,

    // Remove tags
    tagsToRemove,
    setTagsToRemove,

    // Existing tags
    existingTags,
    loadingTags,

    // Actions
    handleAddTag,
    handleRemoveAddTag,
    handleRemoveRemoveTag,
    handleSubmit,
    clearAllInputs,
    getAffectedTasksCount
  };
}
