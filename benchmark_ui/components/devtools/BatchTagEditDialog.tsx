'use client';

import { MODAL_API_BASE_URL } from '@/components/devtools/benchmark-types';
import { Badge } from '@/components/ui/badge';
import { BatchOperationProgress } from '@/components/ui/BatchOperationProgress';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { useBatchTagEdit } from '@/lib/hooks/useBatchTagEdit';
import { getTagColor } from '@/lib/utils/tagColors';
import { Plus, Tag, Trash2, X } from 'lucide-react';

interface BatchTagEditDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  selectedTaskIds: string[];
  onSuccess: (updatedTasks: any[]) => void;
  apiUrl?: string;
}

export function BatchTagEditDialog({
  open,
  onOpenChange,
  selectedTaskIds,
  onSuccess,
  apiUrl = MODAL_API_BASE_URL
}: BatchTagEditDialogProps) {
  const batchTagEdit = useBatchTagEdit({
    open,
    selectedTaskIds,
    apiUrl
  });

  const handleClose = () => {
    if (!batchTagEdit.loading) {
      batchTagEdit.clearAllInputs();
      onOpenChange(false);
    }
  };

  const handleSubmitClick = async () => {
    const result = await batchTagEdit.handleSubmit();
    if (result.success && result.updatedTasks) {
      alert(`Successfully updated tags for ${result.updatedTasks.length} task(s)`);
      onSuccess(result.updatedTasks);
      handleClose();
    }
  };

  const hasChanges =
    (batchTagEdit.operation === 'add' && batchTagEdit.tagsToAdd.length > 0) ||
    (batchTagEdit.operation === 'replace' &&
      batchTagEdit.replaceFrom.trim() &&
      batchTagEdit.replaceTo.trim()) ||
    (batchTagEdit.operation === 'remove' && batchTagEdit.tagsToRemove.length > 0);

  const canSubmit =
    hasChanges &&
    !batchTagEdit.error &&
    batchTagEdit.warnings.length === 0 &&
    !batchTagEdit.loading;
  const affectedTasksCount = batchTagEdit.getAffectedTasksCount();

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle className="text-lg font-semibold text-slate-900">
            Batch Edit Tags
          </DialogTitle>
        </DialogHeader>

        <Tabs
          value={batchTagEdit.operation}
          onValueChange={(value) => batchTagEdit.setOperation(value as any)}
          className="w-full"
        >
          <TabsList className="bg-excelgreen/10 grid w-full grid-cols-3">
            <TabsTrigger
              value="add"
              className="data-[state=active]:bg-excelgreen text-sm font-medium data-[state=active]:text-white"
            >
              Add Tags
            </TabsTrigger>
            <TabsTrigger
              value="replace"
              className="data-[state=active]:bg-excelgreen text-sm font-medium data-[state=active]:text-white"
            >
              Replace Tags
            </TabsTrigger>
            <TabsTrigger
              value="remove"
              className="data-[state=active]:bg-excelgreen text-sm font-medium data-[state=active]:text-white"
            >
              Remove Tags
            </TabsTrigger>
          </TabsList>

          {/* Add Tags Tab */}
          <TabsContent value="add" className="mt-4 space-y-4">
            <div className="space-y-3">
              <div className="space-y-2">
                <Label htmlFor="add-tag-input" className="text-sm font-medium text-slate-700">
                  Add Tags
                </Label>
                <p className="text-xs text-slate-600">
                  Add new tags to all selected tasks. Existing tags will be preserved - only new
                  tags will be added.
                </p>
              </div>
              <div className="flex gap-2">
                <Input
                  id="add-tag-input"
                  value={batchTagEdit.addTagInput}
                  onChange={(e) => {
                    batchTagEdit.setAddTagInput(e.target.value);
                    if (batchTagEdit.error) batchTagEdit.setError(null);
                  }}
                  onKeyPress={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      batchTagEdit.handleAddTag();
                    }
                  }}
                  placeholder="Enter tag name..."
                  className="focus:border-excelgreen focus:ring-excelgreen/20 flex-1 border-slate-300"
                />
                <Button
                  onClick={batchTagEdit.handleAddTag}
                  disabled={!batchTagEdit.addTagInput.trim()}
                  className="bg-excelgreen hover:bg-excelgreen/90 text-white"
                >
                  <Plus className="h-4 w-4" />
                </Button>
              </div>

              {batchTagEdit.tagsToAdd.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {batchTagEdit.tagsToAdd.map((tag) => (
                    <Badge
                      key={tag}
                      variant="secondary"
                      className={`flex items-center gap-1 ${getTagColor(tag)}`}
                    >
                      <Tag className="h-3 w-3" />
                      {tag}
                      <Button
                        variant="ghost"
                        size="sm"
                        className="h-4 w-4 p-0 hover:bg-red-100 hover:text-red-600"
                        onClick={() => batchTagEdit.handleRemoveAddTag(tag)}
                      >
                        <X className="h-3 w-3" />
                      </Button>
                    </Badge>
                  ))}
                </div>
              )}
            </div>
          </TabsContent>

          {/* Replace Tags Tab */}
          <TabsContent value="replace" className="mt-4 space-y-4">
            <div className="space-y-4">
              <div className="space-y-2">
                <Label className="text-sm font-medium text-slate-700">Replace Tags</Label>
                <p className="text-xs text-slate-600">
                  Select a tag from the selected tasks to replace with a new tag name.
                </p>
              </div>

              {batchTagEdit.loadingTags ? (
                <div className="text-sm text-slate-500">Loading tags...</div>
              ) : batchTagEdit.existingTags.size > 0 ? (
                <div className="space-y-2">
                  <Label className="text-sm font-medium text-slate-700">
                    Select Tag to Replace
                  </Label>
                  <div className="max-h-48 overflow-y-auto rounded border border-slate-200 bg-slate-50 p-3">
                    <div className="flex flex-wrap gap-2">
                      {Array.from(batchTagEdit.existingTags.entries())
                        .sort((a, b) => b[1] - a[1])
                        .map(([tag, count]) => (
                          <Badge
                            key={tag}
                            variant="secondary"
                            className={`cursor-pointer transition-all hover:scale-105 ${
                              batchTagEdit.replaceFrom === tag
                                ? 'border-excelgreen bg-excelgreen/10 text-excelgreen border-2'
                                : getTagColor(tag)
                            }`}
                            onClick={() => {
                              batchTagEdit.setReplaceFrom(tag);
                              if (batchTagEdit.error) batchTagEdit.setError(null);
                            }}
                          >
                            <Tag className="mr-1 h-3 w-3" />
                            {tag}
                            <span className="ml-1 rounded bg-white/50 px-1 text-xs">{count}</span>
                          </Badge>
                        ))}
                    </div>
                  </div>
                  {batchTagEdit.replaceFrom && (
                    <div className="text-excelgreen text-xs">
                      Selected: <strong>{batchTagEdit.replaceFrom}</strong>
                    </div>
                  )}
                </div>
              ) : (
                <div className="rounded border border-slate-200 bg-slate-50 p-3 text-sm text-slate-500">
                  No tags found in the selected tasks
                </div>
              )}

              <div className="space-y-2">
                <Label htmlFor="replace-to" className="text-sm font-medium text-slate-700">
                  Replace To
                </Label>
                <Input
                  id="replace-to"
                  value={batchTagEdit.replaceTo}
                  onChange={(e) => {
                    batchTagEdit.setReplaceTo(e.target.value);
                    if (batchTagEdit.error) batchTagEdit.setError(null);
                  }}
                  placeholder="e.g., mock_multiturn"
                  className="focus:border-excelgreen focus:ring-excelgreen/20 border-slate-300"
                />
              </div>
              {batchTagEdit.replaceFrom.trim() && batchTagEdit.replaceTo.trim() && (
                <div className="border-excelgreen/20 bg-excelgreen/5 rounded-md border p-3">
                  <p className="text-excelgreen text-sm">
                    This will replace all instances of <strong>"{batchTagEdit.replaceFrom}"</strong>{' '}
                    with <strong>"{batchTagEdit.replaceTo}"</strong> in the selected tasks.
                  </p>
                </div>
              )}
            </div>
          </TabsContent>

          {/* Remove Tags Tab */}
          <TabsContent value="remove" className="mt-4 space-y-4">
            <div className="space-y-3">
              <div className="space-y-2">
                <Label className="text-sm font-medium text-slate-700">Remove Tags</Label>
                <p className="text-xs text-slate-600">
                  Select tags to remove from all selected tasks. Other tags will remain unchanged.
                </p>
              </div>

              {batchTagEdit.loadingTags ? (
                <div className="text-sm text-slate-500">Loading tags...</div>
              ) : batchTagEdit.existingTags.size > 0 ? (
                <div className="space-y-2">
                  <Label className="text-sm font-medium text-slate-700">
                    Select Tags to Remove
                  </Label>
                  <div className="max-h-48 overflow-y-auto rounded border border-slate-200 bg-slate-50 p-3">
                    <div className="flex flex-wrap gap-2">
                      {Array.from(batchTagEdit.existingTags.entries())
                        .sort((a, b) => b[1] - a[1])
                        .map(([tag, count]) => {
                          const isSelected = batchTagEdit.tagsToRemove.includes(tag);
                          return (
                            <Badge
                              key={tag}
                              variant="secondary"
                              className={`cursor-pointer transition-all hover:scale-105 ${
                                isSelected
                                  ? 'border-2 border-red-500 bg-red-100 text-red-800'
                                  : getTagColor(tag)
                              }`}
                              onClick={() => {
                                if (isSelected) {
                                  batchTagEdit.setTagsToRemove(
                                    batchTagEdit.tagsToRemove.filter((t) => t !== tag)
                                  );
                                } else {
                                  batchTagEdit.setTagsToRemove([...batchTagEdit.tagsToRemove, tag]);
                                }
                                if (batchTagEdit.error) batchTagEdit.setError(null);
                              }}
                            >
                              {isSelected ? (
                                <Trash2 className="mr-1 h-3 w-3" />
                              ) : (
                                <Tag className="mr-1 h-3 w-3" />
                              )}
                              {tag}
                              <span className="ml-1 rounded bg-white/50 px-1 text-xs">{count}</span>
                            </Badge>
                          );
                        })}
                    </div>
                  </div>
                </div>
              ) : (
                <div className="rounded border border-slate-200 bg-slate-50 p-3 text-sm text-slate-500">
                  No tags found in the selected tasks
                </div>
              )}

              {batchTagEdit.tagsToRemove.length > 0 && (
                <div className="space-y-2">
                  <Label className="text-sm font-medium text-slate-700">Tags to Remove</Label>
                  <div className="flex flex-wrap gap-2">
                    {batchTagEdit.tagsToRemove.map((tag) => (
                      <Badge
                        key={tag}
                        variant="destructive"
                        className="flex items-center gap-1 border-red-200 bg-red-100 text-red-800"
                      >
                        <Trash2 className="h-3 w-3" />
                        {tag}
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-4 w-4 p-0 hover:bg-red-200"
                          onClick={() => batchTagEdit.handleRemoveRemoveTag(tag)}
                        >
                          <X className="h-3 w-3" />
                        </Button>
                      </Badge>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </TabsContent>
        </Tabs>

        {/* Error Display */}
        {batchTagEdit.error && (
          <div className="rounded-md border border-red-200 bg-red-50 p-4">
            <div className="flex">
              <div className="flex-shrink-0">
                <X className="h-5 w-5 text-red-400" />
              </div>
              <div className="ml-3 flex-1">
                <h3 className="text-sm font-medium text-red-800">Error</h3>
                <div className="mt-2 text-sm text-red-700">
                  <p>{batchTagEdit.error}</p>
                </div>
                <div className="mt-3 flex gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => batchTagEdit.setError(null)}
                    className="border-red-300 text-red-700 hover:bg-red-100"
                  >
                    Dismiss Error
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      batchTagEdit.setError(null);
                      batchTagEdit.setWarnings([]);
                    }}
                    className="border-red-300 text-red-700 hover:bg-red-100"
                  >
                    Try Again
                  </Button>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Warning Display */}
        {batchTagEdit.warnings.length > 0 && (
          <div className="rounded-md border border-yellow-200 bg-yellow-50 p-4">
            <div className="flex">
              <div className="flex-shrink-0">
                <Tag className="h-5 w-5 text-yellow-400" />
              </div>
              <div className="ml-3 flex-1">
                <h3 className="text-sm font-medium text-yellow-800">Warning</h3>
                <div className="mt-2 text-sm text-yellow-700">
                  <ul className="list-inside list-disc space-y-1">
                    {batchTagEdit.warnings.map((warning, index) => (
                      <li key={index}>{warning}</li>
                    ))}
                  </ul>
                </div>
              </div>
              <div className="ml-4 flex-shrink-0">
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => batchTagEdit.setWarnings([])}
                  className="h-6 w-6 p-0 text-yellow-400 hover:bg-yellow-100 hover:text-yellow-600"
                >
                  <X className="h-4 w-4" />
                </Button>
              </div>
            </div>
          </div>
        )}

        {/* Progress Display */}
        {batchTagEdit.loading && batchTagEdit.progress.total > 0 && (
          <BatchOperationProgress
            completed={batchTagEdit.progress.completed}
            total={batchTagEdit.progress.total}
            successCount={batchTagEdit.progress.successCount}
            errorCount={batchTagEdit.progress.errorCount}
          />
        )}

        <DialogFooter className="border-t border-slate-200 pt-4">
          <div className="flex w-full items-center justify-between">
            <div className="text-sm text-slate-500">
              {batchTagEdit.error && (
                <span className="text-red-600">⚠️ Fix the error above and try again</span>
              )}
              {!batchTagEdit.error && batchTagEdit.warnings.length > 0 && (
                <span className="text-yellow-600">⚠️ Fix the warnings above to continue</span>
              )}
              {!batchTagEdit.error && batchTagEdit.warnings.length === 0 && !hasChanges && (
                <span>No changes to apply</span>
              )}
              {!batchTagEdit.error && batchTagEdit.warnings.length === 0 && hasChanges && (
                <span>
                  Ready to update {affectedTasksCount} task
                  {affectedTasksCount !== 1 ? 's' : ''} out of {selectedTaskIds.length} selected
                </span>
              )}
            </div>
            <div className="flex gap-2">
              <Button
                variant="outline"
                onClick={handleClose}
                disabled={batchTagEdit.loading}
                className="border-slate-300 text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </Button>
              <Button
                onClick={handleSubmitClick}
                disabled={!canSubmit}
                className="bg-excelgreen hover:bg-excelgreen/90 text-white disabled:cursor-not-allowed disabled:bg-gray-400"
              >
                {batchTagEdit.loading
                  ? 'Updating...'
                  : batchTagEdit.error
                    ? 'Fix Error to Continue'
                    : batchTagEdit.warnings.length > 0
                      ? 'Fix Warnings to Continue'
                      : 'Update Tags'}
              </Button>
            </div>
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
