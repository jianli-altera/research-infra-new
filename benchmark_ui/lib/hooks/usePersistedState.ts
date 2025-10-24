/**
 * Custom hooks for persisting state to sessionStorage
 */

import { useCallback, useState } from 'react';

/**
 * Hook for persisting search filters to sessionStorage
 */
export function usePersistedFilters() {
  const [searchText, setSearchText] = useState(() => {
    if (typeof window === 'undefined') return '';
    try {
      const saved = sessionStorage.getItem('tasks-search');
      return typeof saved === 'string' ? saved : '';
    } catch {
      return '';
    }
  });

  const [selectedTags, setSelectedTags] = useState<Set<string>>(() => {
    if (typeof window === 'undefined') return new Set();
    try {
      const saved = sessionStorage.getItem('tasks-selected-tags');
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed)) {
          return new Set(parsed);
        }
      }
    } catch {
      //ignore
    }
    return new Set();
  });

  const [tagFilterMode, setTagFilterMode] = useState<'AND' | 'OR'>(() => {
    if (typeof window === 'undefined') return 'OR';
    try {
      const saved = sessionStorage.getItem('tasks-tag-filter-mode');
      return saved === 'AND' ? 'AND' : 'OR';
    } catch {
      return 'OR';
    }
  });

  const saveSearchText = useCallback((value: string) => {
    setSearchText(value);
    try {
      sessionStorage.setItem('tasks-search', value);
    } catch (error) {
      console.warn('Failed to save search text:', error);
    }
  }, []);

  const saveSelectedTags = useCallback((tags: Set<string>) => {
    setSelectedTags(tags);
    try {
      sessionStorage.setItem('tasks-selected-tags', JSON.stringify(Array.from(tags)));
    } catch (error) {
      console.warn('Failed to save selected tags:', error);
    }
  }, []);

  const saveTagFilterMode = useCallback((mode: 'AND' | 'OR') => {
    setTagFilterMode(mode);
    try {
      sessionStorage.setItem('tasks-tag-filter-mode', mode);
    } catch (error) {
      console.warn('Failed to save tag filter mode:', error);
    }
  }, []);

  return {
    searchText,
    setSearchText: saveSearchText,
    selectedTags,
    setSelectedTags: saveSelectedTags,
    tagFilterMode,
    setTagFilterMode: saveTagFilterMode
  };
}

/**
 * Hook for persisting task selections to sessionStorage
 */
export function usePersistedSelections() {
  const [selectedTasks, setSelectedTasks] = useState<Set<string>>(() => {
    if (typeof window === 'undefined') return new Set();
    try {
      const saved = sessionStorage.getItem('tasks-selected-tasks');
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed)) {
          return new Set(parsed);
        }
      }
    } catch {
      //ignore
    }
    return new Set();
  });

  const saveSelectedTasks = useCallback((taskIds: Set<string>) => {
    setSelectedTasks(taskIds);
    try {
      sessionStorage.setItem('tasks-selected-tasks', JSON.stringify(Array.from(taskIds)));
    } catch (error) {
      console.warn('Failed to save selected tasks:', error);
    }
  }, []);

  return { selectedTasks, setSelectedTasks: saveSelectedTasks };
}
