'use client';

import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { useTaskCreate } from '@/lib/hooks/useTaskCreate';
import { File, FileSpreadsheet, FolderOpen, Plus, RefreshCw, X } from 'lucide-react';
import { useEffect, useRef } from 'react';

interface TaskCreateDialogProps {
  open: boolean;
  onOpenChange: (open: boolean, wasSuccessful?: boolean) => void;
  onSave: (formData: FormData) => Promise<{ success: boolean; data?: any; error?: string }>;
  loading?: boolean;
}

// Helper component for file display
const FileDisplay = ({
  file,
  onRemove,
  icon: Icon = File
}: {
  file: File | null;
  onRemove: () => void;
  icon?: any;
}) => {
  if (!file) return null;

  return (
    <div className="mt-2 flex items-center justify-between rounded-md border border-slate-200 bg-slate-50 p-2">
      <div className="flex items-center gap-2">
        <Icon className="text-excelgreen h-4 w-4" />
        <span className="text-sm text-slate-700">{file.name}</span>
        <span className="text-xs text-slate-500">({(file.size / 1024).toFixed(1)} KB)</span>
      </div>
      <button
        type="button"
        onClick={onRemove}
        className="text-slate-500 transition-colors hover:text-red-500"
      >
        <X className="h-4 w-4" />
      </button>
    </div>
  );
};

export function TaskCreateDialog({
  open,
  onOpenChange,
  onSave,
  loading = false
}: TaskCreateDialogProps) {
  const taskCreate = useTaskCreate();
  const userQueryTextareaRef = useRef<HTMLTextAreaElement>(null);
  const goldenQueryTextareaRef = useRef<HTMLTextAreaElement>(null);

  // Auto-resize textarea to fit content
  const autoResizeTextarea = (
    textarea: HTMLTextAreaElement | null,
    minHeight: number,
    maxHeight: number
  ) => {
    if (textarea) {
      textarea.style.height = 'auto';
      const scrollHeight = textarea.scrollHeight;
      const newHeight = Math.min(Math.max(scrollHeight, minHeight), maxHeight);
      textarea.style.height = `${newHeight}px`;
    }
  };

  // Auto-resize textareas when content changes
  useEffect(() => {
    autoResizeTextarea(userQueryTextareaRef.current, 120, 300);
  }, [taskCreate.newTask.userQuery]);

  useEffect(() => {
    autoResizeTextarea(goldenQueryTextareaRef.current, 60, 250);
  }, [taskCreate.newTask.goldenQuery]);

  const handleSubmitClick = async () => {
    const success = await taskCreate.handleSubmit(onSave);
    if (success) {
      alert('Task created successfully!');
      onOpenChange(false, true);
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(newOpen) => {
        if (!newOpen) {
          taskCreate.handleClear();
        }
        onOpenChange(newOpen);
      }}
    >
      <DialogContent
        className="max-h-[90vh] bg-slate-50"
        style={{ maxWidth: '1024px', width: '100%' }}
      >
        <DialogHeader className="border-b border-slate-200 bg-white/50 pb-4 backdrop-blur-sm">
          <DialogTitle className="pb-2 text-slate-900">Create New Task</DialogTitle>
        </DialogHeader>

        <div
          className="scrollbar-thin scrollbar-thumb-slate-300 scrollbar-track-slate-100 space-y-4 overflow-y-auto px-1 pt-2 pb-6"
          style={{ maxHeight: 'calc(90vh - 180px)' }}
        >
          {/* Drag and Drop Zone */}
          <div
            onDragOver={taskCreate.handleDragOver}
            onDragLeave={taskCreate.handleDragLeave}
            onDrop={taskCreate.handleDrop}
            className={`rounded-lg border-2 border-dashed p-4 text-center transition-colors ${
              taskCreate.isDragging ? 'border-excelgreen bg-excelgreen/5' : 'border-excelgreen/30'
            }`}
          >
            {taskCreate.isImportedFromFolder ? (
              <>
                <div className="mx-auto mb-2 flex h-8 w-8 items-center justify-center rounded-full bg-green-100">
                  <span className="text-lg text-green-600">✓</span>
                </div>
                <p className="text-sm text-slate-600">Task imported from folder</p>
                <p className="mt-1 text-xs text-slate-500">
                  Drag another folder to replace, or manually edit fields below
                </p>
              </>
            ) : (
              <>
                <FolderOpen className="text-excelgreen/70 mx-auto mb-2 h-8 w-8" />
                <p className="text-sm text-slate-600">
                  Drag and drop a task folder here to auto-populate fields
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  Expected: prompt.txt, init/blank Excel, golden Excel, tags.txt, etc.
                </p>
              </>
            )}

            {taskCreate.isImportedFromFolder &&
              (taskCreate.newTask.initialFile ||
                taskCreate.newTask.goldenFile ||
                taskCreate.newTask.userQuery) && (
                <div className="mt-3 rounded-md border border-green-200 bg-green-50 p-2">
                  <p className="mb-1 text-xs font-medium text-green-800">✓ Imported from folder</p>
                  <div className="space-y-0.5 text-left text-xs text-green-700">
                    {taskCreate.newTask.userQuery && <div>• Query loaded</div>}
                    {taskCreate.newTask.initialFile && (
                      <div>• Initial file: {taskCreate.newTask.initialFile.name}</div>
                    )}
                    {taskCreate.newTask.goldenFile && (
                      <div>• Golden file: {taskCreate.newTask.goldenFile.name}</div>
                    )}
                    {taskCreate.newTask.supplementaryFiles.length > 0 && (
                      <div>
                        • {taskCreate.newTask.supplementaryFiles.length} supplementary files
                      </div>
                    )}
                    {taskCreate.newTask.tags.length > 0 && (
                      <div>• {taskCreate.newTask.tags.length} tags</div>
                    )}
                  </div>
                </div>
              )}
          </div>

          {/* Task ID */}
          <div className="space-y-2">
            <Label htmlFor="taskId" className="text-sm font-medium text-slate-700">
              Task ID
            </Label>
            <Input
              id="taskId"
              value={taskCreate.newTask.taskId}
              onChange={(e) => {
                const value = e.target.value;
                if (taskCreate.validateTaskId(value)) {
                  taskCreate.setNewTask({ ...taskCreate.newTask, taskId: value });
                  taskCreate.setTaskIdError('');
                } else {
                  taskCreate.setTaskIdError(
                    'Task ID can only contain letters, numbers, and underscores'
                  );
                }
              }}
              placeholder="e.g., excel_task_001"
              className={`focus:border-excelgreen focus:ring-excelgreen/20 border-slate-200 bg-slate-50 transition-all duration-200 hover:border-slate-300 hover:bg-white focus:ring-2 ${
                taskCreate.taskIdError ? 'border-red-300' : ''
              }`}
            />
            {taskCreate.taskIdError && (
              <p className="text-xs text-red-600">{taskCreate.taskIdError}</p>
            )}
          </div>

          {/* User Query */}
          <div className="space-y-2">
            <Label htmlFor="userQuery" className="text-sm font-medium text-slate-700">
              User Query
            </Label>
            <textarea
              ref={userQueryTextareaRef}
              id="userQuery"
              className="focus:border-excelgreen focus:ring-excelgreen/20 w-full resize-none overflow-y-auto rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-sm transition-all duration-200 placeholder:text-slate-400 hover:border-slate-300 hover:bg-white focus:ring-2"
              style={{ minHeight: '120px', maxHeight: '300px' }}
              value={taskCreate.newTask.userQuery}
              onChange={(e) => {
                taskCreate.setNewTask({ ...taskCreate.newTask, userQuery: e.target.value });
              }}
              placeholder="Enter the task prompt/query..."
            />
          </div>

          {/* Files Section */}
          <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
            <div className="mb-3 flex items-center justify-between border-b border-slate-100 pb-2">
              <h4 className="text-sm font-semibold text-slate-800">Files</h4>
            </div>

            <div className="space-y-3">
              {/* Initial File */}
              <div className="space-y-2">
                <Label className="text-xs font-medium text-slate-600">Initial File</Label>
                {taskCreate.newTask.initialFile ? (
                  <div className="flex items-center justify-between rounded-md border border-slate-200 bg-slate-50 p-2">
                    <div className="flex items-center gap-1">
                      <FileSpreadsheet className="text-excelgreen h-3 w-3" />
                      <span className="truncate text-xs text-slate-700">
                        {taskCreate.newTask.initialFile.name}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        taskCreate.setNewTask({ ...taskCreate.newTask, initialFile: null })
                      }
                      className="text-slate-500 transition-colors hover:text-red-500"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                ) : (
                  <Input
                    type="file"
                    accept=".xlsx,.xls,.json"
                    className="focus:border-excelgreen focus:ring-excelgreen/20 border-slate-200 bg-slate-50 text-xs"
                    onChange={(e) => {
                      const file = e.target.files?.[0] || null;
                      taskCreate.setNewTask({ ...taskCreate.newTask, initialFile: file });
                    }}
                  />
                )}
              </div>

              {/* Supplementary Files */}
              <div className="space-y-2">
                <Label className="text-xs font-medium text-slate-600">Supplementary Files</Label>
                {taskCreate.newTask.supplementaryFiles.length > 0 ? (
                  <div className="space-y-1">
                    {taskCreate.newTask.supplementaryFiles.map((file, index) => (
                      <div
                        key={index}
                        className="flex items-center justify-between rounded-md border border-slate-200 bg-slate-50 p-1"
                      >
                        <div className="flex items-center gap-1">
                          <File className="text-excelgreen h-3 w-3" />
                          <span className="truncate text-xs text-slate-700">{file.name}</span>
                        </div>
                        <button
                          type="button"
                          onClick={() => {
                            taskCreate.setNewTask({
                              ...taskCreate.newTask,
                              supplementaryFiles: taskCreate.newTask.supplementaryFiles.filter(
                                (_, i) => i !== index
                              )
                            });
                          }}
                          className="text-slate-500 transition-colors hover:text-red-500"
                        >
                          <X className="h-2 w-2" />
                        </button>
                      </div>
                    ))}
                  </div>
                ) : (
                  <Input
                    type="file"
                    multiple
                    className="focus:border-excelgreen focus:ring-excelgreen/20 border-slate-200 bg-slate-50 text-xs"
                    onChange={(e) => {
                      const files = Array.from(e.target.files || []);
                      taskCreate.setNewTask({ ...taskCreate.newTask, supplementaryFiles: files });
                    }}
                  />
                )}
              </div>

              {/* Golden File */}
              <div className="space-y-2">
                <Label className="text-xs font-medium text-slate-600">Golden File</Label>
                {taskCreate.newTask.goldenFile ? (
                  <div className="flex items-center justify-between rounded-md border border-slate-200 bg-slate-50 p-2">
                    <div className="flex items-center gap-1">
                      <FileSpreadsheet className="text-excelgreen h-3 w-3" />
                      <span className="truncate text-xs text-slate-700">
                        {taskCreate.newTask.goldenFile.name}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        taskCreate.setNewTask({ ...taskCreate.newTask, goldenFile: null })
                      }
                      className="text-slate-500 transition-colors hover:text-red-500"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                ) : (
                  <Input
                    type="file"
                    accept=".xlsx,.xls"
                    className="focus:border-excelgreen focus:ring-excelgreen/20 border-slate-200 bg-slate-50 text-xs"
                    onChange={(e) => {
                      const file = e.target.files?.[0] || null;
                      taskCreate.setNewTask({ ...taskCreate.newTask, goldenFile: file });
                    }}
                  />
                )}
              </div>
            </div>
          </div>

          {/* Golden Query */}
          <div className="space-y-2">
            <Label htmlFor="goldenQuery" className="text-sm font-medium text-slate-700">
              Golden Validation Query (Optional)
            </Label>
            <textarea
              ref={goldenQueryTextareaRef}
              id="goldenQuery"
              rows={3}
              className="focus:border-excelgreen focus:ring-excelgreen/20 w-full resize-y overflow-y-auto rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-sm transition-all duration-200 placeholder:text-slate-400 hover:border-slate-300 hover:bg-white focus:ring-2"
              style={{ minHeight: '60px', maxHeight: '250px' }}
              value={taskCreate.newTask.goldenQuery}
              onChange={(e) =>
                taskCreate.setNewTask({ ...taskCreate.newTask, goldenQuery: e.target.value })
              }
              placeholder="Optional query to validate against golden file..."
            />
          </div>

          {/* Tags */}
          <div className="space-y-2">
            <Label className="text-sm font-medium text-slate-700">Tags</Label>
            <div className="flex gap-2">
              <Input
                value={taskCreate.tagInput}
                onChange={(e) => {
                  taskCreate.setTagInput(e.target.value);
                  if (taskCreate.tagError) taskCreate.setTagError('');
                }}
                onKeyPress={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault();
                    taskCreate.handleAddTag();
                  }
                }}
                placeholder="Add tag..."
                className={`focus:border-excelgreen focus:ring-excelgreen/20 border-slate-200 bg-slate-50 ${
                  taskCreate.tagError ? 'border-red-300' : ''
                }`}
              />
              <Button
                type="button"
                onClick={taskCreate.handleAddTag}
                disabled={!taskCreate.tagInput.trim()}
                className="bg-excelgreen hover:bg-excelgreen/90"
              >
                <Plus className="h-4 w-4" />
              </Button>
            </div>
            {taskCreate.tagError && <p className="text-xs text-red-600">{taskCreate.tagError}</p>}
            {taskCreate.newTask.tags.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {taskCreate.newTask.tags.map((tag) => (
                  <Badge key={tag} variant="secondary" className="flex items-center gap-1">
                    {tag}
                    <button
                      type="button"
                      onClick={() => taskCreate.handleRemoveTag(tag)}
                      className="text-slate-500 hover:text-red-600"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </Badge>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between border-t border-slate-200 bg-white/50 pt-4">
          <Button
            type="button"
            variant="outline"
            onClick={taskCreate.handleClear}
            className="border-slate-300"
          >
            <RefreshCw className="mr-2 h-4 w-4" />
            Clear All
          </Button>
          <div className="flex gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
              className="border-slate-300"
            >
              Cancel
            </Button>
            <Button
              type="button"
              onClick={handleSubmitClick}
              disabled={loading || !taskCreate.newTask.taskId.trim()}
              className="bg-excelgreen hover:bg-excelgreen/90"
            >
              {loading ? (
                <>
                  <RefreshCw className="mr-2 h-4 w-4 animate-spin" />
                  Creating Task...
                </>
              ) : (
                'Create Task'
              )}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
