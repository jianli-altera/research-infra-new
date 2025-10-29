'use client';

import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { getTagColor } from '@/lib/utils/tagColors';
import { CheckSquare, Download, Edit, File, Files, FileText, Square, Trash2 } from 'lucide-react';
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

  const extractFileName = (path: string) => {
    if (!path) return null;
    const parts = path.split('/').filter((part) => part.length > 0);
    return parts.length > 0 ? parts[parts.length - 1] : null;
  };

  // Grid view
  return (
    <Card
      className={`cursor-pointer transition-all duration-200 hover:shadow-md ${isSelected ? 'bg-excelgreen/5 ring-excelgreen ring-2' : ''}`}
      onClick={() => onSelect && onSelect(task)}
      onDoubleClick={() => onEdit && onEdit(task)}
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
          <div className="flex flex-shrink-0 items-start gap-1">
            {task.metadata?.username && (
              <div className="max-w-[80px] truncate rounded-full bg-gray-100 px-2 py-0.5 text-xs text-gray-600">
                {task.metadata.username}
              </div>
            )}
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

        <p className="mb-2 line-clamp-2 text-xs leading-tight text-gray-600">{task.user_query}</p>

        {/* File information panel */}
        {(task.initial_file ||
          task.reference_file ||
          (task.supplementary_files && task.supplementary_files.length > 0)) && (
          <div className="mb-2 space-y-1 rounded-md bg-gray-50 p-2">
            {task.initial_file && (
              <div className="flex items-center gap-1.5 text-xs text-gray-700">
                <File className="h-3 w-3 flex-shrink-0 text-blue-500" />
                <span className="min-w-[45px] font-medium">Input:</span>
                <span className="truncate font-mono" title={task.initial_file}>
                  {extractFileName(task.initial_file)}
                </span>
              </div>
            )}
            {task.reference_file && (
              <div className="flex items-center gap-1.5 text-xs text-gray-700">
                <File className="h-3 w-3 flex-shrink-0 text-green-500" />
                <span className="min-w-[45px] font-medium">Output:</span>
                <span className="truncate font-mono" title={task.reference_file}>
                  {extractFileName(task.reference_file)}
                </span>
              </div>
            )}
            {task.supplementary_files && task.supplementary_files.length > 0 && (
              <div className="flex items-center gap-1.5 text-xs text-gray-700">
                <Files className="h-3 w-3 flex-shrink-0 text-purple-500" />
                <span className="min-w-[45px] font-medium">Files:</span>
                <span className="truncate" title={task.supplementary_files.join(', ')}>
                  {task.supplementary_files.length} attachment
                  {task.supplementary_files.length > 1 ? 's' : ''}
                </span>
              </div>
            )}
          </div>
        )}

        {task.tags && task.tags.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {task.tags.map((tag) => (
              <Badge
                key={tag}
                variant="outline"
                className={`py-0.3 px-1.5 text-xs ${getTagColor(tag)}`}
              >
                {tag}
              </Badge>
            ))}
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
