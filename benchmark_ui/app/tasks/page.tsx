'use client';

import { BatchImportDialog } from '@/components/devtools/BatchImportDialog';
import { BatchTagEditDialog } from '@/components/devtools/BatchTagEditDialog';
import type { TestCase } from '@/components/devtools/benchmark-types';
import { MODAL_API_BASE_URL } from '@/components/devtools/benchmark-types';
import { TaskCreateDialog } from '@/components/devtools/TaskCreateDialog';
import { TaskEditDialog } from '@/components/devtools/TaskEditDialog';
import { TaskGrid } from '@/components/devtools/TaskGrid';
import { SelectedTasksSidebar } from '@/components/tasks/SelectedTasksSidebar';
import { TaskFilterBar } from '@/components/tasks/TaskFilterBar';
import { TaskPageHeader } from '@/components/tasks/TaskPageHeader';
import { Button } from '@/components/ui/button';
import { authenticatedFetch } from '@/lib/api-client';
import { useAuth } from '@/lib/auth/AuthProvider';
import { usePersistedFilters, usePersistedSelections } from '@/lib/hooks/usePersistedState';
import { useTaskActions } from '@/lib/hooks/useTaskActions';
import { useTaskFilters } from '@/lib/hooks/useTaskFilters';
import { useTaskManagement } from '@/lib/hooks/useTaskManagement';
import { useTaskSelection } from '@/lib/hooks/useTaskSelection';
import { Search } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';

export default function TasksPage() {
  const { user, isAuthenticated, isLoading, login } = useAuth();

  // Extract username from email for Bearer token (backend expects username, not JWT)
  const username = user?.email?.split('@')[0] || null;

  // Use custom hooks
  const taskManagement = useTaskManagement();
  const taskFilters = useTaskFilters();
  const {
    searchText,
    setSearchText,
    selectedTags,
    setSelectedTags,
    tagFilterMode,
    setTagFilterMode
  } = usePersistedFilters();
  const { selectedTasks, setSelectedTasks } = usePersistedSelections();
  const taskSelection = useTaskSelection({
    tasks: taskManagement.tasks,
    selectedTasks,
    setSelectedTasks
  });
  const taskActions = useTaskActions({
    selectedTasks,
    setSelectedTasks,
    selectedTags,
    tagFilterMode
  });

  // Local UI state
  const [editingTask, setEditingTask] = useState<TestCase | null>(null);
  const [showCreateDialog, setShowCreateDialog] = useState(false);
  const [showBatchImportDialog, setShowBatchImportDialog] = useState(false);
  const [showBatchTagEditDialog, setShowBatchTagEditDialog] = useState(false);
  const [isTagDropdownOpen, setIsTagDropdownOpen] = useState(false);
  const [tagSearchText, setTagSearchText] = useState('');

  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const loadMoreTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const tagDropdownRef = useRef<HTMLDivElement>(null);

  // Calculate OR count for export button (always shows tasks with ANY selected tag)
  const getExportTasksCount = useCallback(() => {
    if (selectedTags.size === 0) return 0;

    const tagsArray = Array.from(selectedTags);
    // Count tasks that have ANY of the selected tags (OR logic)
    return taskManagement.allLoadedTasks.filter((task: any) =>
      tagsArray.some((tag) => task.tags?.includes(tag))
    ).length;
  }, [selectedTags, taskManagement.allLoadedTasks]);

  // Fetch tags and initial tasks on mount
  useEffect(() => {
    taskFilters.fetchAllTags();
    taskManagement.fetchTasks(1, false);
  }, []);

  // Fetch tasks when tag filters or filter mode change
  useEffect(() => {
    const search = searchText || undefined;
    const tags = selectedTags.size > 0 ? Array.from(selectedTags) : undefined;
    const requireAll = tagFilterMode === 'AND';
    taskManagement.fetchTasks(1, false, search, tags, true, requireAll);
  }, [selectedTags, tagFilterMode]); // Trigger on tag changes and filter mode changes

  // Fetch missing selected tasks that aren't in the cache
  useEffect(() => {
    if (selectedTasks.size === 0 || taskManagement.loading) return;

    // Find tasks that are selected but not in the cache
    const missingTaskIds = Array.from(selectedTasks).filter(
      (taskId) => !taskManagement.taskCache.has(taskId)
    );

    if (missingTaskIds.length === 0) return;

    // Fetch missing tasks
    const fetchMissingTasks = async () => {
      console.log(`Fetching ${missingTaskIds.length} missing selected tasks...`);

      const fetchPromises = missingTaskIds.map(async (taskId) => {
        try {
          const response = await authenticatedFetch(`${MODAL_API_BASE_URL}/tests/${taskId}`);
          if (response.ok) {
            const task = await response.json();
            return { taskId, task };
          }
          return { taskId, task: null };
        } catch (error) {
          console.error(`Failed to fetch task ${taskId}:`, error);
          return { taskId, task: null };
        }
      });

      const results = await Promise.all(fetchPromises);
      const fetchedTasks = results.filter((r) => r.task !== null);

      if (fetchedTasks.length > 0) {
        // Update the cache with fetched tasks
        taskManagement.updateTaskCache(fetchedTasks.map((r) => r.task));
        console.log(`Successfully fetched ${fetchedTasks.length} missing tasks`);
      }

      // Remove tasks that couldn't be fetched from selection
      const failedTaskIds = results.filter((r) => r.task === null).map((r) => r.taskId);
      if (failedTaskIds.length > 0) {
        console.log(`Removing ${failedTaskIds.length} tasks that no longer exist`);
        const updatedSelection = new Set(
          Array.from(selectedTasks).filter((id) => !failedTaskIds.includes(id))
        );
        setSelectedTasks(updatedSelection);
      }
    };

    fetchMissingTasks();
  }, [
    selectedTasks,
    taskManagement.taskCache,
    taskManagement.loading,
    taskManagement.updateTaskCache,
    setSelectedTasks
  ]);

  // Handle scroll for infinite loading
  useEffect(() => {
    const scrollContainer = scrollContainerRef.current;
    if (!scrollContainer) return;

    const handleScroll = () => {
      const { scrollHeight, scrollTop, clientHeight } = scrollContainer;
      const distanceFromBottom = scrollHeight - (scrollTop + clientHeight);

      if (distanceFromBottom < 200 && !taskManagement.loadingMore) {
        if (loadMoreTimeoutRef.current) clearTimeout(loadMoreTimeoutRef.current);
        loadMoreTimeoutRef.current = setTimeout(() => {
          taskManagement.loadMoreTasks();
        }, 100);
      }
    };

    scrollContainer.addEventListener('scroll', handleScroll);
    return () => scrollContainer.removeEventListener('scroll', handleScroll);
  }, [taskManagement.loadMoreTasks, taskManagement.loadingMore]);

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

  // Handlers
  const handleSearchChange = (value: string) => {
    // Update search text immediately for responsive input
    setSearchText(value);

    // Clear existing timer
    if (taskFilters.searchTimeoutRef.current) {
      clearTimeout(taskFilters.searchTimeoutRef.current);
    }

    // Debounce the API call (don't show loading spinner during search)
    taskFilters.searchTimeoutRef.current = setTimeout(() => {
      const tags = selectedTags.size > 0 ? Array.from(selectedTags) : undefined;
      const requireAll = tagFilterMode === 'AND';
      taskManagement.fetchTasks(1, false, value || undefined, tags, false, requireAll); // showLoading = false
    }, 400);
  };

  const handleClearSearch = () => {
    setSearchText('');
    // Clear the search and fetch tasks
    const tags = selectedTags.size > 0 ? Array.from(selectedTags) : undefined;
    const requireAll = tagFilterMode === 'AND';
    taskManagement.fetchTasks(1, false, undefined, tags, true, requireAll);
  };

  const toggleTagFilter = (tag: string) => {
    const newSelectedTags = new Set(selectedTags);
    if (newSelectedTags.has(tag)) {
      newSelectedTags.delete(tag);
    } else {
      newSelectedTags.add(tag);
    }
    setSelectedTags(newSelectedTags);
  };

  const handleClearAllFilters = () => {
    setSearchText('');
    setSelectedTags(new Set());
  };

  const handleBatchTagEdit = () => {
    if (selectedTasks.size === 0) {
      alert('Please select at least one task');
      return;
    }
    setShowBatchTagEditDialog(true);
  };

  const handleUpdateTask = async (taskId: string, formData: FormData) => {
    return await taskActions.handleUpdateTask(taskId, formData);
  };

  // Login screen
  if (!isLoading && !isAuthenticated) {
    return (
      <div className="flex h-screen items-center justify-center bg-gray-50">
        <div className="max-w-md px-6 text-center">
          <h1 className="mb-4 text-3xl font-bold text-gray-900">Task Management</h1>
          <p className="mb-8 text-gray-600">
            Sign in with your Shortcut account to manage benchmark tasks.
          </p>
          <button
            onClick={login}
            className="rounded-lg bg-blue-600 px-8 py-3 font-medium text-white shadow-md transition-colors hover:bg-blue-700"
          >
            Sign In
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col bg-slate-50">
      <div className="flex flex-1 overflow-hidden">
        {/* Left Sidebar */}
        <SelectedTasksSidebar
          selectedTasks={selectedTasks}
          taskCache={taskManagement.taskCache}
          isGeneratingDiffs={taskActions.isGeneratingDiffs}
          isDeleting={taskActions.isDeleting}
          onClearAll={() => setSelectedTasks(new Set())}
          onRemoveTask={(taskId) => {
            const newSelected = new Set(selectedTasks);
            newSelected.delete(taskId);
            setSelectedTasks(newSelected);
          }}
          onBatchTagEdit={handleBatchTagEdit}
          onGenerateGoldenDiffs={async () => {
            const result = await taskActions.handleGenerateGoldenDiffs();
            if (result?.success) {
              taskManagement.fetchTasks(1, false);
            }
          }}
          onBatchDelete={async () => {
            const result = await taskActions.handleBatchDelete();
            if (result?.success) {
              taskManagement.fetchTasks(1, false);
            }
          }}
        />

        {/* Main Content */}
        <div className="flex flex-1 flex-col overflow-hidden">
          {/* Header */}
          <div className="flex-shrink-0 border-b border-slate-200 bg-white p-4">
            <div className="container mx-auto space-y-4">
              <TaskPageHeader
                onBatchImport={() => setShowBatchImportDialog(true)}
                onCreateTask={() => setShowCreateDialog(true)}
              />

              {/* Search and Filters */}
              <TaskFilterBar
                searchText={searchText}
                onSearchChange={handleSearchChange}
                onClearSearch={handleClearSearch}
                selectedTags={selectedTags}
                allTags={taskFilters.allTags}
                tagSearchText={tagSearchText}
                onTagSearchChange={setTagSearchText}
                onToggleTag={toggleTagFilter}
                onClearAllTags={() => setSelectedTags(new Set())}
                tagFilterMode={tagFilterMode}
                onTagFilterModeChange={setTagFilterMode}
                isTagDropdownOpen={isTagDropdownOpen}
                onToggleTagDropdown={() => {
                  if (!isTagDropdownOpen) {
                    setTagSearchText('');
                  }
                  setIsTagDropdownOpen(!isTagDropdownOpen);
                }}
                tagDropdownRef={tagDropdownRef}
                isExportingByTags={taskActions.isExportingByTags}
                onExportByTags={taskActions.handleExportByTags}
                tasksCount={getExportTasksCount()}
                hasSelection={selectedTasks.size > 0}
                isAllSelected={taskSelection.areAllSelected()}
                onToggleSelectAll={taskSelection.handleSelectAll}
                totalTasks={taskManagement.tasks.length}
              />

              {/* Task Stats */}
              <div className="flex items-center gap-3 text-xs text-slate-600">
                <span className="font-medium">
                  {taskManagement.tasks.length} tasks displayed
                  {(searchText || selectedTags.size > 0) && (
                    <span className="ml-1 text-slate-400">(filtered)</span>
                  )}
                </span>
                {selectedTasks.size > 0 && (
                  <span className="text-excelgreen font-semibold">
                    {selectedTasks.size} selected
                  </span>
                )}
              </div>
            </div>
          </div>

          {/* Task Grid */}
          <div ref={scrollContainerRef} className="flex-1 overflow-y-auto">
            <div className="relative container mx-auto p-4">
              {/* Loading overlay - only show on initial load when no tasks */}
              {(taskManagement.loading || isLoading) && taskManagement.tasks.length === 0 ? (
                <div className="flex h-full min-h-[400px] items-center justify-center">
                  <div className="flex flex-col items-center space-y-4">
                    <div className="border-excelgreen/20 border-t-excelgreen h-12 w-12 animate-spin rounded-full border-4"></div>
                    <span className="text-sm font-medium text-slate-600">Loading tasks...</span>
                  </div>
                </div>
              ) : taskManagement.loading ? (
                <div className="flex h-full min-h-[400px] items-center justify-center">
                  <div className="flex flex-col items-center space-y-4">
                    <div className="border-excelgreen/20 border-t-excelgreen h-12 w-12 animate-spin rounded-full border-4"></div>
                    <span className="text-sm font-medium text-slate-600">Refreshing tasks...</span>
                  </div>
                </div>
              ) : taskManagement.tasks.length > 0 ? (
                <>
                  <TaskGrid
                    tasks={taskManagement.tasks}
                    onEdit={setEditingTask}
                    onDelete={async (taskId) => {
                      const success = await taskManagement.deleteTask(taskId);
                      if (success) {
                        alert('Task deleted successfully!');
                      }
                    }}
                    onDownload={taskActions.handleDownloadTask}
                    selectedTasks={selectedTasks}
                    onTaskSelect={taskSelection.handleTaskSelect}
                  />
                  {taskManagement.loadingMore && (
                    <div className="flex justify-center py-2">
                      <div className="flex items-center space-x-2 text-sm text-slate-500">
                        <div className="border-excelgreen h-3 w-3 animate-spin rounded-full border-b-2"></div>
                        <span>Loading more tasks...</span>
                      </div>
                    </div>
                  )}
                </>
              ) : (
                <div className="flex flex-col items-center justify-center py-16 text-center">
                  <div className="mb-6 flex h-24 w-24 items-center justify-center rounded-full bg-gray-100">
                    <Search className="h-12 w-12 text-gray-400" />
                  </div>
                  <h3 className="mb-2 text-lg font-semibold text-gray-900">No tasks found</h3>
                  <p className="mb-6 max-w-md text-gray-500">
                    Try adjusting your search terms or filters to find what you're looking for.
                  </p>
                  <div className="flex gap-3">
                    <Button variant="outline" onClick={handleClearAllFilters} className="px-4 py-2">
                      Clear all filters
                    </Button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Dialogs - Outside of scrollable area */}
      {editingTask && (
        <TaskEditDialog
          task={editingTask}
          open={!!editingTask}
          onOpenChange={(open: boolean, wasSuccessful?: boolean) => {
            if (!open) {
              setEditingTask(null);
              // Reset loading flags
              taskActions.resetLoadingFlags();
              // Refresh tasks after dialog closes successfully
              if (wasSuccessful) {
                taskManagement.fetchTasks(1, false);
              }
            }
          }}
          onSave={handleUpdateTask}
          loading={taskActions.isUpdatingTask}
        />
      )}

      {showCreateDialog && (
        <TaskCreateDialog
          open={showCreateDialog}
          onOpenChange={(open, wasSuccessful?: boolean) => {
            if (!open) {
              setShowCreateDialog(open);
              // Reset loading flags
              taskActions.resetLoadingFlags();
              // Refresh tasks after dialog closes successfully
              if (wasSuccessful) {
                taskManagement.fetchTasks(1, false);
              }
            } else {
              setShowCreateDialog(open);
            }
          }}
          onSave={async (formData: FormData) =>
            taskActions.handleCreateTask(formData, username || undefined)
          }
          loading={taskActions.isCreatingTask}
        />
      )}

      <BatchImportDialog
        open={showBatchImportDialog}
        onOpenChange={setShowBatchImportDialog}
        onSave={async (formData: FormData) => {
          const result = await taskActions.handleCreateTask(formData, username || undefined);
          if (!result.success) {
            throw new Error(result.error || 'Failed to create task');
          }
        }}
        onSuccess={() => taskManagement.fetchTasks(1, false)}
      />

      <BatchTagEditDialog
        open={showBatchTagEditDialog}
        onOpenChange={setShowBatchTagEditDialog}
        selectedTaskIds={Array.from(selectedTasks)}
        onSuccess={(updatedTasks) => {
          // Update task cache with the updated tasks
          taskManagement.updateTaskCache(updatedTasks);

          // Update tasks in state to reflect changes immediately in the UI
          taskManagement.setTasks((prevTasks) =>
            prevTasks.map((task) => {
              const updatedTask = updatedTasks.find((t) => t.task_id === task.task_id);
              return updatedTask ? { ...task, ...updatedTask } : task;
            })
          );
        }}
        apiUrl={MODAL_API_BASE_URL}
      />
    </div>
  );
}
