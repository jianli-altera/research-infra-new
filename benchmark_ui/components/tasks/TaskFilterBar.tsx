/**
 * Task filter bar component
 * Contains search input, tag filtering, and select all functionality
 */

import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { getTagColor } from '@/lib/utils/tagColors';
import { CheckSquare, ChevronDown, Download, Loader2, Search, Square, Tag, X } from 'lucide-react';
import { useEffect } from 'react';

interface TaskFilterBarProps {
  // Search state
  searchText: string;
  onSearchChange: (value: string) => void;
  onClearSearch: () => void;

  // Tag filtering state
  selectedTags: Set<string>;
  allTags: string[];
  tagSearchText: string;
  onTagSearchChange: (value: string) => void;
  onToggleTag: (tag: string) => void;
  onClearAllTags: () => void;
  tagFilterMode: 'AND' | 'OR';
  onTagFilterModeChange: (mode: 'AND' | 'OR') => void;

  // Tag dropdown state
  isTagDropdownOpen: boolean;
  onToggleTagDropdown: () => void;
  tagDropdownRef: React.RefObject<HTMLDivElement | null>;

  // Export by tags
  isExportingByTags: boolean;
  onExportByTags: () => void;
  tasksCount: number;

  // Select all
  hasSelection: boolean;
  isAllSelected: boolean;
  onToggleSelectAll: () => void;
  totalTasks: number;
}

export function TaskFilterBar({
  searchText,
  onSearchChange,
  onClearSearch,
  selectedTags,
  allTags,
  tagSearchText,
  onTagSearchChange,
  onToggleTag,
  onClearAllTags,
  tagFilterMode,
  onTagFilterModeChange,
  isTagDropdownOpen,
  onToggleTagDropdown,
  tagDropdownRef,
  isExportingByTags,
  onExportByTags,
  tasksCount,
  hasSelection,
  isAllSelected,
  onToggleSelectAll,
  totalTasks
}: TaskFilterBarProps) {
  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (tagDropdownRef.current && !tagDropdownRef.current.contains(event.target as Node)) {
        onToggleTagDropdown();
      }
    };

    if (isTagDropdownOpen) {
      document.addEventListener('mousedown', handleClickOutside);
      return () => document.removeEventListener('mousedown', handleClickOutside);
    }
  }, [isTagDropdownOpen, tagDropdownRef, onToggleTagDropdown]);

  return (
    <div className="flex flex-wrap items-center gap-3">
      {/* Search Input - Real-time search */}
      <div className="group relative">
        <Search className="group-focus-within:text-excelgreen absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 transform text-slate-400 transition-colors duration-200" />
        <Input
          placeholder="Search tasks by name or query..."
          value={searchText}
          onChange={(e) => onSearchChange(e.target.value)}
          className="focus:border-excelgreen focus:ring-excelgreen/20 h-10 w-100 border-slate-200 bg-slate-50 pr-4 pl-10 text-sm font-medium transition-all duration-200 placeholder:text-slate-400 hover:border-slate-300 hover:bg-white focus:ring-2"
        />
        {searchText && (
          <Button
            variant="ghost"
            size="sm"
            onClick={onClearSearch}
            className="absolute top-1/2 right-1 h-6 w-6 -translate-y-1/2 transform rounded-full p-0 hover:bg-slate-100"
          >
            <X className="h-3 w-3 text-slate-400" />
          </Button>
        )}
      </div>

      {/* Tag Filter Dropdown - Wider */}
      {allTags.length > 0 && (
        <div className="relative" ref={tagDropdownRef}>
          <Button
            variant="outline"
            size="sm"
            onClick={onToggleTagDropdown}
            className="hover:border-excelgreen/30 hover:bg-excelgreen/5 focus:ring-excelgreen/20 flex min-h-[40px] max-w-[500px] min-w-[300px] items-center justify-between gap-2 border-slate-200 bg-slate-50 px-3 py-2 text-sm font-medium transition-all duration-200 hover:bg-white focus:ring-2"
          >
            <div className="flex w-200 flex-1 items-center gap-2 overflow-hidden">
              <Tag className="h-3 w-3 flex-shrink-0 text-slate-500" />
              {selectedTags.size === 0 ? (
                <span className="text-slate-700">Filter by tags</span>
              ) : (
                <div
                  className="flex w-full items-center gap-1 overflow-x-auto overflow-y-hidden"
                  style={{
                    scrollbarGutter: 'stable'
                  }}
                >
                  {Array.from(selectedTags).map((tag) => (
                    <Badge
                      key={tag}
                      variant="outline"
                      className={`flex flex-shrink-0 items-center gap-1 px-2 py-0.5 text-xs font-medium ${getTagColor(tag)}`}
                    >
                      {tag}
                      <div
                        onClick={(e) => {
                          e.stopPropagation();
                          onToggleTag(tag);
                        }}
                        className="flex h-3 w-3 cursor-pointer items-center justify-center rounded p-0 hover:bg-transparent"
                      >
                        <X className="h-2 w-2" />
                      </div>
                    </Badge>
                  ))}
                </div>
              )}
            </div>
            <ChevronDown
              className={`h-3 w-3 text-slate-400 transition-transform duration-200 ${isTagDropdownOpen ? 'rotate-180' : ''} mt-1 flex-shrink-0`}
            />
          </Button>

          {isTagDropdownOpen && (
            <div className="absolute top-full left-0 z-10 mt-1 w-full rounded-lg border border-slate-200 bg-white shadow-xl backdrop-blur-sm">
              <div className="p-2">
                <div className="mb-2 flex items-center justify-between border-b border-slate-100 pb-1">
                  <span className="text-xs font-semibold text-slate-800">Filter by tags</span>
                  {selectedTags.size > 0 && (
                    <div className="flex gap-2">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={onExportByTags}
                        disabled={isExportingByTags}
                        className="h-6 rounded px-2 text-xs font-medium text-green-600 transition-colors duration-200 hover:bg-green-50 hover:text-green-700 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        {isExportingByTags ? (
                          <>
                            <Loader2 className="mr-1 h-3 w-3 animate-spin" />
                            Exporting...
                          </>
                        ) : (
                          <>
                            <Download className="mr-1 h-3 w-3" />
                            Export by tags ({tasksCount})
                          </>
                        )}
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={onClearAllTags}
                        className="h-6 rounded px-2 text-xs font-medium text-red-500 transition-colors duration-200 hover:bg-red-50 hover:text-red-600"
                      >
                        Clear all
                      </Button>
                    </div>
                  )}
                </div>

                {/* Search input for tags */}
                <div className="relative mb-2">
                  <Input
                    placeholder="Search tags..."
                    value={tagSearchText}
                    onChange={(e) => onTagSearchChange(e.target.value)}
                    className="h-7 pr-8 text-xs"
                  />
                  {tagSearchText && (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => onTagSearchChange('')}
                      className="absolute top-1/2 right-1 h-5 w-5 -translate-y-1/2 p-0 hover:bg-transparent"
                    >
                      <X className="h-3 w-3" />
                    </Button>
                  )}
                </div>

                <div className="max-h-32 space-y-0.5 overflow-y-auto">
                  {(() => {
                    const filteredTags = allTags.filter((tag) =>
                      tag.toLowerCase().includes(tagSearchText.toLowerCase())
                    );
                    return filteredTags.length > 0
                      ? filteredTags.map((tag) => (
                          <div
                            key={tag}
                            className="group hover:bg-excelgreen/5 flex cursor-pointer items-center gap-2 rounded p-1.5 transition-colors duration-200"
                            onClick={() => onToggleTag(tag)}
                          >
                            <div
                              className={`flex h-4 w-4 items-center justify-center rounded border-2 transition-all duration-200 ${
                                selectedTags.has(tag)
                                  ? 'border-excelgreen bg-excelgreen shadow-sm'
                                  : 'group-hover:border-excelgreen/50 border-slate-300'
                              }`}
                            >
                              {selectedTags.has(tag) && (
                                <CheckSquare className="h-2.5 w-2.5 text-white" />
                              )}
                            </div>
                            <Badge
                              variant="outline"
                              className={`px-2 py-0.5 text-xs font-medium ${getTagColor(tag)} transition-all duration-200 group-hover:shadow-sm`}
                            >
                              {tag}
                            </Badge>
                          </div>
                        ))
                      : null;
                  })()}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Tag Filter Mode Toggle - Only show when tags are selected */}
      {selectedTags.size > 0 && (
        <div className="flex rounded-md border border-slate-200 bg-slate-50">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => onTagFilterModeChange('OR')}
            className={`h-7 px-2 text-xs font-medium transition-all duration-200 ${
              tagFilterMode === 'OR'
                ? 'bg-excelgreen text-white shadow-sm'
                : 'text-slate-600 hover:bg-slate-100 hover:text-slate-800'
            }`}
            title="OR: Show tasks with any selected tag"
          >
            OR
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => onTagFilterModeChange('AND')}
            className={`h-7 px-2 text-xs font-medium transition-all duration-200 ${
              tagFilterMode === 'AND'
                ? 'bg-excelgreen text-white shadow-sm'
                : 'text-slate-600 hover:bg-slate-100 hover:text-slate-800'
            }`}
            title="AND: Show tasks with all selected tags"
          >
            AND
          </Button>
        </div>
      )}

      {/* Select All Button */}
      {totalTasks > 0 && (
        <Button
          variant="outline"
          size="sm"
          onClick={onToggleSelectAll}
          className="hover:border-excelgreen/30 hover:bg-excelgreen/5 hover:text-excelgreen flex h-8 items-center gap-1 border-slate-200 px-3 text-sm font-medium whitespace-nowrap text-slate-700 transition-all duration-200"
        >
          {isAllSelected ? <CheckSquare className="h-3 w-3" /> : <Square className="h-3 w-3" />}
          {isAllSelected ? 'Deselect All' : 'Select All'}
        </Button>
      )}
    </div>
  );
}
