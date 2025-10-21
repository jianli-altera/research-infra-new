'use client';

import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip';
import { getTagColor } from '@/lib/utils/tagColors';
import { CheckSquare, Download, Edit, FileText, Square, Trash2 } from 'lucide-react';
import { memo } from 'react';
import type { TestCase } from './benchmark-types';

interface TaskGridProps {
  tasks: TestCase[];
  onEdit: (task: TestCase) => void;
  onDelete: (taskId: string) => void;
  onDownload?: (task: TestCase) => void;
  selectedTasks?: Set<string>;
  onTaskSelect?: (task: TestCase) => void;
}

interface TaskCellProps {
  task: TestCase;
  onEdit: (task: TestCase) => void;
  onDelete: (taskId: string) => void;
  onDownload?: (task: TestCase) => void;
  isSelected?: boolean;
  onSelect?: (task: TestCase) => void;
}

function TaskCell({
  task,
  onEdit,
  onDelete,
  onDownload,
  isSelected = false,
  onSelect
}: TaskCellProps) {
  const truncateText = (text: string, maxLength: number) => {
    if (text.length <= maxLength) return text;
    return text.substring(0, maxLength) + '...';
  };

  const formatDate = (dateString: string) => {
    try {
      return new Date(dateString).toLocaleDateString();
    } catch {
      return 'Unknown';
    }
  };

  // Grid view
  return (
    <Card
      className={`cursor-pointer transition-all duration-200 hover:shadow-md ${isSelected ? 'bg-excelgreen/5 ring-excelgreen ring-2' : ''}`}
      onClick={() => onSelect && onSelect(task)}
    >
      <CardContent className="p-2">
        <div className="mb-1 flex items-start gap-2">
          {onSelect && (
            <Button
              variant="ghost"
              size="sm"
              className="mt-0.5 h-4 w-4 flex-shrink-0 p-0"
              onClick={(e) => {
                e.stopPropagation();
                onSelect(task);
              }}
            >
              {isSelected ? (
                <CheckSquare className="text-excelgreen h-3 w-3" />
              ) : (
                <Square className="h-3 w-3 text-gray-400" />
              )}
            </Button>
          )}
          <div className="min-w-0 flex-1">
            <h3
              className="mb-0.5 text-sm leading-tight font-medium break-words text-gray-900"
              title={task.task_id}
            >
              {task.task_id}
            </h3>
          </div>
          <div className="flex flex-shrink-0 gap-1">
            <Button
              variant="ghost"
              size="sm"
              className="h-5 w-5 p-0 text-blue-600 opacity-60 transition-opacity hover:text-blue-700 hover:opacity-100"
              onClick={(e) => {
                e.stopPropagation();
                onEdit(task);
              }}
              title="Edit task"
            >
              <Edit className="h-3 w-3" />
            </Button>
            {onDownload && (
              <Button
                variant="ghost"
                size="sm"
                className="h-5 w-5 p-0 text-green-600 opacity-60 transition-opacity hover:text-green-700 hover:opacity-100"
                onClick={(e) => {
                  e.stopPropagation();
                  onDownload(task);
                }}
                title="Download task files"
              >
                <Download className="h-3 w-3" />
              </Button>
            )}
            <Button
              variant="ghost"
              size="sm"
              className="h-5 w-5 p-0 text-red-600 opacity-60 transition-opacity hover:text-red-700 hover:opacity-100"
              onClick={(e) => {
                e.stopPropagation();
                onDelete(task.task_id);
              }}
              title="Delete task"
            >
              <Trash2 className="h-3 w-3" />
            </Button>
          </div>
        </div>

        <p className="mb-1 line-clamp-2 text-xs leading-tight text-gray-600">{task.user_query}</p>

        {task.tags && task.tags.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {task.tags.slice(0, 2).map((tag) => (
              <Badge
                key={tag}
                variant="outline"
                className={`px-2 py-0.5 text-xs ${getTagColor(tag)}`}
              >
                {tag}
              </Badge>
            ))}
            {task.tags.length > 2 && (
              <TooltipProvider>
                <Tooltip>
                  <TooltipTrigger asChild>
                    <Badge
                      variant="outline"
                      className="cursor-pointer border-gray-200 bg-gray-100 px-2 py-0.5 text-xs text-gray-600 hover:bg-gray-200"
                    >
                      +{task.tags.length - 2}
                    </Badge>
                  </TooltipTrigger>
                  <TooltipContent className="max-w-90 min-w-20 p-2" align="start">
                    <div className="space-y-1">
                      <p className="text-xs font-medium text-gray-700">All tags:</p>
                      <div className="flex flex-wrap gap-1">
                        {task.tags.map((tag) => (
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
        )}
      </CardContent>
    </Card>
  );
}

export const TaskGrid = memo(function TaskGrid({
  tasks,
  onEdit,
  onDelete,
  onDownload,
  selectedTasks,
  onTaskSelect
}: TaskGridProps) {
  if (tasks.length === 0) {
    return (
      <div className="py-12 text-center">
        <FileText className="mx-auto mb-4 h-12 w-12 text-gray-400" />
        <h3 className="mb-2 text-lg font-medium text-gray-900">No tasks found</h3>
        <p className="text-gray-600">
          {tasks.length === 0
            ? 'Create your first task to get started'
            : 'Try adjusting your search or filter criteria'}
        </p>
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
      {tasks.map((task) => (
        <TaskCell
          key={task.task_id}
          task={task}
          onEdit={onEdit}
          onDelete={onDelete}
          onDownload={onDownload}
          isSelected={selectedTasks ? selectedTasks.has(task.task_id) : false}
          onSelect={onTaskSelect}
        />
      ))}
    </div>
  );
});
