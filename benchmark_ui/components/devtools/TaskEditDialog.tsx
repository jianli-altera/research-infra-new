'use client';

import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { getAuthenticatedUrl } from '@/lib/api-client';
import { Download, Plus, RefreshCw, Save, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import type { EditFormData, TestCase } from './benchmark-types';
import { MODAL_API_BASE_URL } from './benchmark-types';

interface TaskEditDialogProps {
  task: TestCase | null;
  open: boolean;
  onOpenChange: (open: boolean, wasSuccessful?: boolean) => void;
  onSave: (
    taskId: string,
    formData: FormData
  ) => Promise<{ success: boolean; data?: any; error?: string }>;
  loading?: boolean;
  canEdit?: boolean;
}

export function TaskEditDialog({
  task,
  open,
  onOpenChange,
  onSave,
  loading = false,
  canEdit = true
}: TaskEditDialogProps) {
  const [editForm, setEditForm] = useState<EditFormData>({
    userQuery: '',
    goldenQuery: '',
    initialFile: null,
    supplementaryFiles: [],
    goldenFile: null,
    tags: []
  });
  const [tagInput, setTagInput] = useState('');
  const [tagError, setTagError] = useState('');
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

  // Update form when task changes
  useEffect(() => {
    if (task) {
      setEditForm({
        userQuery: task.user_query?.trim() || '',
        goldenQuery: task.golden_query || '',
        initialFile: null,
        supplementaryFiles: [],
        goldenFile: null,
        tags: task.tags || []
      });
      setTagInput('');
      setTagError('');
    }
  }, [task]);

  // Auto-resize textareas when content changes
  useEffect(() => {
    autoResizeTextarea(userQueryTextareaRef.current, 120, 300);
  }, [editForm.userQuery]);

  useEffect(() => {
    autoResizeTextarea(goldenQueryTextareaRef.current, 60, 250);
  }, [editForm.goldenQuery]);

  const handleSave = async () => {
    if (!task) return;

    const formData = new FormData();

    // Always send text fields (empty string will clear)
    formData.append('user_query', editForm.userQuery);
    formData.append('golden_query', editForm.goldenQuery);

    // Only send files if user selected new ones
    if (editForm.initialFile) {
      formData.append('initial_file', editForm.initialFile);
    }

    if (editForm.supplementaryFiles.length > 0) {
      editForm.supplementaryFiles.forEach((file) => {
        formData.append('supplementary_files', file);
      });
    }

    if (editForm.goldenFile) {
      formData.append('golden_file', editForm.goldenFile);
    }

    // Add tags to form data
    editForm.tags.forEach((tag) => {
      formData.append('tags', tag);
    });

    const result = await onSave(task.task_id, formData);
    if (result.success) {
      alert('Task updated successfully!');
      onOpenChange(false, true);
    } else {
      alert(`Error: ${result.error}`);
    }
  };

  if (!task) return null;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className="max-h-[90vh] bg-slate-50"
        style={{ maxWidth: '1024px', width: '100%' }}
      >
        <DialogHeader className="border-b border-slate-200 bg-white/50 pb-4 backdrop-blur-sm">
          <DialogTitle className="pb-2 text-slate-900">Edit Task: {task.task_id}</DialogTitle>
        </DialogHeader>

        <div
          className="scrollbar-thin scrollbar-thumb-slate-300 scrollbar-track-slate-100 space-y-4 overflow-y-auto px-1 pt-2 pb-6"
          style={{ maxHeight: 'calc(90vh - 180px)' }}
        >
          {/* User Query - always editable */}
          <div className="space-y-2">
            <Label htmlFor="editUserQuery" className="text-sm font-medium text-slate-700">
              User Query
            </Label>
            <textarea
              ref={userQueryTextareaRef}
              id="editUserQuery"
              className="focus:border-excelgreen focus:ring-excelgreen/20 w-full resize-none overflow-y-auto rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-sm transition-all duration-200 placeholder:text-slate-400 hover:border-slate-300 hover:bg-white focus:ring-2"
              style={{ minHeight: '120px', maxHeight: '300px' }}
              value={editForm.userQuery}
              onChange={(e) => setEditForm({ ...editForm, userQuery: e.target.value })}
              placeholder="Enter the task query..."
            />
          </div>

          {/* File Uploads - Inline Layout */}
          <div className="space-y-3">
            <h3 className="text-sm font-medium text-slate-700">File Uploads</h3>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              {/* Initial File */}
              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <Label className="text-xs font-medium text-slate-600">Initial File</Label>
                  {task.initial_file && (
                    <Button
                      variant="outline"
                      size="sm"
                      asChild
                      className="hover:border-excelgreen/30 hover:bg-excelgreen/5 h-5 border-slate-200 bg-slate-50 px-1 text-xs text-slate-700 transition-all duration-200"
                    >
                      <a
                        href={getAuthenticatedUrl(
                          `${MODAL_API_BASE_URL}/files/${task.initial_file.replace(/^\//, '')}`
                        )}
                        target="_blank"
                        rel="noopener noreferrer"
                        download
                      >
                        <Download className="h-2 w-2" />
                      </a>
                    </Button>
                  )}
                </div>
                <div className="mb-1 text-xs text-slate-600">
                  <span className="truncate">
                    Current: {task.initial_file ? task.initial_file.split('/').pop() : 'None'}
                  </span>
                </div>
                <Input
                  type="file"
                  accept=".xlsx,.xls"
                  className="focus:border-excelgreen focus:ring-excelgreen/20 border-slate-200 bg-slate-50 text-xs transition-all duration-200 hover:border-slate-300 hover:bg-white focus:ring-2"
                  onChange={(e) => {
                    const file = e.target.files?.[0] || null;
                    setEditForm({ ...editForm, initialFile: file });
                  }}
                />
                <p className="text-xs text-slate-500">Leave empty to keep current</p>
              </div>

              {/* Supplementary Files */}
              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <Label className="text-xs font-medium text-slate-600">Supplementary Files</Label>
                  {task.supplementary_files && task.supplementary_files.length > 0 && (
                    <Button
                      variant="outline"
                      size="sm"
                      asChild
                      className="hover:border-excelgreen/30 hover:bg-excelgreen/5 h-5 border-slate-200 bg-slate-50 px-1 text-xs text-slate-700 transition-all duration-200"
                    >
                      <a
                        href={getAuthenticatedUrl(
                          `${MODAL_API_BASE_URL}/files/${task.supplementary_files[0].replace(/^\//, '')}`
                        )}
                        target="_blank"
                        rel="noopener noreferrer"
                        download
                      >
                        <Download className="h-2 w-2" />
                      </a>
                    </Button>
                  )}
                </div>
                <div className="mb-1 truncate text-xs text-slate-600">
                  Current:{' '}
                  {task.supplementary_files?.length
                    ? task.supplementary_files.map((f) => f.split('/').pop()).join(', ')
                    : 'None'}
                </div>
                <Input
                  type="file"
                  multiple
                  className="focus:border-excelgreen focus:ring-excelgreen/20 border-slate-200 bg-slate-50 text-xs transition-all duration-200 hover:border-slate-300 hover:bg-white focus:ring-2"
                  onChange={(e) => {
                    const files = Array.from(e.target.files || []);
                    setEditForm({ ...editForm, supplementaryFiles: files });
                  }}
                />
                <p className="text-xs text-slate-500">Replaces ALL current files</p>
              </div>

              {/* Golden File */}
              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <Label className="text-xs font-medium text-slate-600">Golden File</Label>
                  {task.reference_file && (
                    <Button
                      variant="outline"
                      size="sm"
                      asChild
                      className="hover:border-excelgreen/30 hover:bg-excelgreen/5 h-5 border-slate-200 bg-slate-50 px-1 text-xs text-slate-700 transition-all duration-200"
                    >
                      <a
                        href={getAuthenticatedUrl(
                          `${MODAL_API_BASE_URL}/files/${task.reference_file.replace(/^\//, '')}`
                        )}
                        target="_blank"
                        rel="noopener noreferrer"
                        download
                      >
                        <Download className="h-2 w-2" />
                      </a>
                    </Button>
                  )}
                </div>
                <div className="mb-1 truncate text-xs text-amber-600">
                  Current:{' '}
                  {task.reference_file ? '✨ ' + task.reference_file.split('/').pop() : 'None'}
                </div>
                <Input
                  type="file"
                  accept=".xlsx,.xls"
                  className="focus:border-excelgreen focus:ring-excelgreen/20 border-slate-200 bg-slate-50 text-xs transition-all duration-200 hover:border-slate-300 hover:bg-white focus:ring-2"
                  onChange={(e) => {
                    const file = e.target.files?.[0] || null;
                    setEditForm({ ...editForm, goldenFile: file });
                  }}
                />
                <p className="text-xs text-slate-500">Leave empty to keep current</p>
              </div>
            </div>
          </div>

          {/* Golden Query - always editable */}
          <div className="space-y-2">
            <Label htmlFor="editGoldenQuery" className="text-sm font-medium text-slate-700">
              Golden Validation Query
            </Label>
            <textarea
              ref={goldenQueryTextareaRef}
              id="editGoldenQuery"
              rows={3}
              className="focus:border-excelgreen focus:ring-excelgreen/20 w-full resize-y overflow-y-auto rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-sm transition-all duration-200 placeholder:text-slate-400 hover:border-slate-300 hover:bg-white focus:ring-2"
              style={{ minHeight: '60px', maxHeight: '250px' }}
              value={editForm.goldenQuery}
              onChange={(e) => setEditForm({ ...editForm, goldenQuery: e.target.value })}
              placeholder="Optional validation query..."
            />
          </div>

          {/* Golden Diff - Read Only */}
          {task.golden_diff && (
            <div className="space-y-2">
              <Label className="text-sm font-medium text-slate-700">
                Expected Changes (Auto-generated)
              </Label>
              <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-sm text-slate-700">
                {task.golden_diff}
              </div>
            </div>
          )}

          {/* Tags */}
          <div className="space-y-2">
            <Label htmlFor="tags" className="text-sm font-medium text-slate-700">
              Tags
            </Label>
            <div className="space-y-2">
              <div className="flex gap-2">
                <Input
                  id="tags"
                  value={tagInput}
                  onChange={(e) => {
                    const value = e.target.value;
                    // Validate: lowercase, no spaces
                    const validTag = value.toLowerCase().replace(/\s+/g, '');
                    if (value !== validTag) {
                      setTagError('Tags must be lowercase with no spaces');
                    } else {
                      setTagError('');
                    }
                    setTagInput(value);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      const cleanedTag = tagInput.toLowerCase().replace(/\s+/g, '');
                      if (cleanedTag && !editForm.tags.includes(cleanedTag)) {
                        setEditForm({
                          ...editForm,
                          tags: [...editForm.tags, cleanedTag]
                        });
                        setTagInput('');
                        setTagError('');
                      }
                    }
                  }}
                  placeholder="Add a tag (lowercase, no spaces)"
                  className={`focus:border-excelgreen focus:ring-excelgreen/20 border-slate-200 bg-slate-50 text-sm transition-all duration-200 placeholder:text-slate-400 hover:border-slate-300 hover:bg-white focus:ring-2 ${tagError ? 'border-red-500' : ''}`}
                />
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    const cleanedTag = tagInput.toLowerCase().replace(/\s+/g, '');
                    if (cleanedTag && !editForm.tags.includes(cleanedTag)) {
                      setEditForm({
                        ...editForm,
                        tags: [...editForm.tags, cleanedTag]
                      });
                      setTagInput('');
                      setTagError('');
                    }
                  }}
                  disabled={!tagInput || !!tagError}
                  className="hover:border-excelgreen/30 hover:bg-excelgreen/5 border-slate-200 bg-slate-50 text-slate-700 transition-all duration-200"
                >
                  <Plus className="h-4 w-4" />
                  Add
                </Button>
              </div>
              {tagError && <p className="text-xs text-red-500">{tagError}</p>}
              {editForm.tags.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {editForm.tags.map((tag, index) => (
                    <div
                      key={index}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-100 px-2 py-1 text-sm"
                    >
                      <span className="text-slate-700">{tag}</span>
                      <button
                        type="button"
                        onClick={() => {
                          setEditForm({
                            ...editForm,
                            tags: editForm.tags.filter((_, i) => i !== index)
                          });
                        }}
                        className="text-slate-500 transition-colors duration-200 hover:text-red-500"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>

        <div className="flex justify-end gap-2 border-t border-slate-200 bg-white/50 pt-4 backdrop-blur-sm">
          <Button
            variant="outline"
            onClick={() => onOpenChange(false)}
            className="border-slate-200 bg-slate-50 text-slate-700 transition-all duration-200 hover:border-slate-300 hover:bg-slate-100"
          >
            Cancel
          </Button>
          <Button
            onClick={handleSave}
            disabled={loading || !canEdit}
            className="bg-excelgreen hover:bg-excelgreen/90 text-white shadow-sm transition-all duration-200"
          >
            {loading ? (
              <>
                <RefreshCw className="mr-2 h-4 w-4 animate-spin" />
                Saving Changes...
              </>
            ) : (
              <>
                <Save className="mr-2 h-4 w-4" />
                Save Changes
              </>
            )}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
