/**
 * Hook for managing task filters (search and tags)
 */

import * as api from '@/lib/api/tasksApi';
import { useCallback, useEffect, useRef, useState } from 'react';

export function useTaskFilters() {
  const [allTags, setAllTags] = useState<string[]>([]);
  const [tagSearchText, setTagSearchText] = useState('');
  const [isTagDropdownOpen, setIsTagDropdownOpen] = useState(false);
  const tagDropdownRef = useRef<HTMLDivElement>(null);
  const searchTimeoutRef = useRef<NodeJS.Timeout | null>(null);

  // Cleanup search timeout on unmount
  useEffect(() => {
    return () => {
      if (searchTimeoutRef.current) {
        clearTimeout(searchTimeoutRef.current);
      }
    };
  }, []);

  // Close tag dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (tagDropdownRef.current && !tagDropdownRef.current.contains(event.target as Node)) {
        setIsTagDropdownOpen(false);
      }
    };

    if (isTagDropdownOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }

    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [isTagDropdownOpen]);

  /**
   * Fetch all available tags from the API
   */
  const fetchAllTags = useCallback(async () => {
    try {
      const tags = await api.fetchAllTags();
      setAllTags(tags);
    } catch (error) {
      console.error('Error fetching tags:', error);
    }
  }, []);

  /**
   * Filter tags based on search text (returns all tags, both selected and unselected)
   */
  const filteredTags = useCallback(
    (selectedTags: Set<string>) => {
      return allTags.filter((tag) => tag.toLowerCase().includes(tagSearchText.toLowerCase()));
    },
    [allTags, tagSearchText]
  );

  /**
   * Export tasks by selected tags
   */
  const exportTasksByTags = useCallback(async (tags: string[], requireAll: boolean = false) => {
    try {
      const blob = await api.exportTasksByTags(tags, requireAll);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `tasks_${tags.join('_')}.zip`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
      return { success: true };
    } catch (error) {
      console.error('Error exporting tasks by tags:', error);
      return {
        success: false,
        error: error instanceof Error ? error.message : String(error)
      };
    }
  }, []);

  return {
    // State
    allTags,
    tagSearchText,
    isTagDropdownOpen,
    tagDropdownRef,
    searchTimeoutRef,

    // State setters
    setAllTags,
    setTagSearchText,
    setIsTagDropdownOpen,

    // Actions
    fetchAllTags,
    filteredTags,
    exportTasksByTags
  };
}
