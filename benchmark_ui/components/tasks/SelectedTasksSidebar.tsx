'use client';

import type { TestCase } from '@/components/devtools/benchmark-types';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip';
import { getTagColor } from '@/lib/utils/tagColors';
import { CheckSquare, Tag, Trash2, Wand2, X } from 'lucide-react';

interface SelectedTasksSidebarProps {
  selectedTasks: Set<string>;
  taskCache: Map<string, TestCase>;
  isGeneratingDiffs: boolean;
  isDeleting: boolean;
  onClearAll: () => void;
  onRemoveTask: (taskId: string) => void;
  onBatchTagEdit: () => void;
  onGenerateGoldenDiffs: () => void;
  onBatchDelete: () => void;
}

export function SelectedTasksSidebar({
  selectedTasks,
  taskCache,
  isGeneratingDiffs,
  isDeleting,
  onClearAll,
  onRemoveTask,
  onBatchTagEdit,
  onGenerateGoldenDiffs,
  onBatchDelete
}: SelectedTasksSidebarProps) {
  return (
    <div className="border-excelgreen/20 from-excelgreen/5 to-excelgreen/10 flex w-80 flex-col rounded-r-lg border-r bg-gradient-to-b shadow-lg">
      {/* Header */}
      <div className="rounded-t-r-lg border-excelgreen/20 border-b bg-white/50 p-4 backdrop-blur-sm">
        <div className="flex items-center justify-between">
          <h3 className="text-excelgreen text-sm font-semibold">
            Selected Tasks ({selectedTasks.size})
          </h3>
          {selectedTasks.size > 0 && (
            <Button
              variant="outline"
              size="sm"
              onClick={onClearAll}
              className="border-excelgreen/30 text-excelgreen hover:bg-excelgreen/10 h-7 rounded-md px-3 text-xs font-medium shadow-sm"
            >
              Clear All
            </Button>
          )}
        </div>
      </div>

      {/* Task List */}
      <div className="flex-1 overflow-y-auto p-1.5">
        {selectedTasks.size > 0 ? (
          <div className="space-y-0.5">
            {Array.from(selectedTasks)
              .map((taskId) => {
                const currentTask = taskCache.get(taskId);

                if (!currentTask) {
                  return null;
                }

                return (
                  <div
                    key={currentTask.task_id}
                    className="group border-l-excelgreen hover:bg-excelgreen/5 flex min-h-0 items-center gap-2 rounded-md border border-l-2 border-slate-200 bg-white px-2 py-1 transition-colors duration-200"
                  >
                    <Button
                      variant="ghost"
                      size="sm"
                      className="h-3 w-3 flex-shrink-0 rounded-full p-0 text-slate-400 transition-colors duration-200 hover:bg-red-100 hover:text-red-600"
                      onClick={() => onRemoveTask(taskId)}
                      title="Remove from selection"
                    >
                      <X className="h-2 w-2" />
                    </Button>
                    <div className="min-w-0 flex-1">
                      <div className="space-y-0.5">
                        <span
                          className="block text-xs leading-tight font-medium break-words text-slate-900"
                          title={currentTask.task_id}
                          style={{
                            wordBreak: 'break-word',
                            overflowWrap: 'break-word',
                            hyphens: 'auto'
                          }}
                        >
                          {currentTask.task_id}
                        </span>
                        {currentTask.tags && currentTask.tags.length > 0 ? (
                          <div className="flex flex-wrap gap-1">
                            {currentTask.tags.slice(0, 2).map((tag) => (
                              <Badge
                                key={tag}
                                variant="outline"
                                className={`rounded-md px-1.5 py-0.5 text-xs font-medium ${getTagColor(tag)}`}
                              >
                                {tag}
                              </Badge>
                            ))}
                            {currentTask.tags.length > 2 && (
                              <TooltipProvider>
                                <Tooltip>
                                  <TooltipTrigger asChild>
                                    <Badge
                                      variant="outline"
                                      className="cursor-pointer rounded-md border-gray-200 bg-gray-100 px-1.5 py-0.5 text-xs font-medium text-gray-600 hover:bg-gray-200"
                                    >
                                      +{currentTask.tags.length - 2}
                                    </Badge>
                                  </TooltipTrigger>
                                  <TooltipContent className="max-w-90 min-w-20 p-2" align="start">
                                    <div className="space-y-1">
                                      <p className="text-xs font-medium text-gray-700">All tags:</p>
                                      <div className="flex flex-wrap gap-1">
                                        {currentTask.tags.map((tag) => (
                                          <Badge
                                            key={tag}
                                            variant="outline"
                                            className={`px-2 py-0.5 text-xs ${getTagColor(tag)}`}
                                          >
                                            {tag}
                                          </Badge>
                                        ))}
                                      </div>
                                    </div>
                                  </TooltipContent>
                                </Tooltip>
                              </TooltipProvider>
                            )}
                          </div>
                        ) : null}
                      </div>
                    </div>
                  </div>
                );
              })
              .filter(Boolean)}
          </div>
        ) : (
          <div className="flex h-full flex-col items-center justify-center p-4 text-center">
            <div className="bg-excelgreen/10 mb-3 flex h-12 w-12 items-center justify-center rounded-full">
              <CheckSquare className="text-excelgreen h-6 w-6" />
            </div>
            <p className="mb-1 text-xs font-medium text-slate-600">No tasks selected</p>
          </div>
        )}
      </div>

      {/* Action Buttons */}
      {selectedTasks.size > 0 && (
        <div className="rounded-b-r-lg border-excelgreen/20 border-t bg-white/50 p-3 backdrop-blur-sm">
          <div className="space-y-2">
            <Button
              variant="outline"
              size="sm"
              onClick={onBatchTagEdit}
              className="border-excelgreen/30 text-excelgreen hover:bg-excelgreen/10 flex h-8 w-full items-center gap-1.5 rounded-md px-3 text-xs font-medium shadow-sm transition-all duration-200"
            >
              <Tag className="h-3 w-3" />
              Edit Tags
            </Button>

            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={onGenerateGoldenDiffs}
                disabled={isGeneratingDiffs}
                className="flex h-8 flex-1 items-center gap-1.5 rounded-md border-amber-300 px-3 text-xs font-medium text-amber-700 shadow-sm transition-all duration-200 hover:bg-amber-50 disabled:opacity-50"
              >
                {isGeneratingDiffs ? (
                  <>
                    <div className="h-3 w-3 animate-spin rounded-full border-2 border-amber-700 border-t-transparent"></div>
                    Generating...
                  </>
                ) : (
                  <>
                    <Wand2 className="h-3 w-3" />
                    Generate Golden Diffs
                  </>
                )}
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={onBatchDelete}
                disabled={isDeleting}
                className="flex h-8 flex-1 items-center gap-1.5 rounded-md border-red-300 px-3 text-xs font-medium text-red-700 shadow-sm transition-all duration-200 hover:bg-red-100 disabled:opacity-50"
              >
                {isDeleting ? (
                  <>
                    <div className="h-3 w-3 animate-spin rounded-full border-2 border-red-700 border-t-transparent"></div>
                    Deleting...
                  </>
                ) : (
                  <>
                    <Trash2 className="h-3 w-3" />
                    Delete
                  </>
                )}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
