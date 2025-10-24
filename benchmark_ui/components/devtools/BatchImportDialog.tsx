'use client';

import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Plus, RefreshCw, X } from 'lucide-react';
import { useCallback, useState } from 'react';
import { TestCaseData, processTestFiles } from './utils';

interface BatchImportDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSave: (formData: FormData) => Promise<void>; // For each test
  onSuccess?: () => void; // After batch completes
}

export function BatchImportDialog({
  open,
  onOpenChange,
  onSave,
  onSuccess
}: BatchImportDialogProps) {
  const [testCases, setTestCases] = useState<TestCaseData[]>([]);
  const [commonTags, setCommonTags] = useState<string[]>([]);
  const [tagInput, setTagInput] = useState('');
  const [isDragging, setIsDragging] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [loading, setLoading] = useState(false);
  // Add new state for upload progress
  const [uploadProgress, setUploadProgress] = useState({
    current: 0,
    total: 0,
    taskId: ''
  });
  const [requireGoldenQuery, setRequireGoldenQuery] = useState(true);
  const [totalSubdirectories, setTotalSubdirectories] = useState(0);
  const [validationErrors, setValidationErrors] = useState<string[]>([]);
  const [rejectedFolders, setRejectedFolders] = useState<Array<{ name: string; reason: string }>>(
    []
  );

  // Process dropped folder containing multiple test folders
  const processBatchDrop = useCallback(
    async (items: DataTransferItemList) => {
      console.log('Starting batch import processing...');
      setIsProcessing(true);

      const filesByFolder = new Map<string, File[]>();

      // Track if we're processing a batch (folder of folders) or single folder
      let isBatchMode = false;

      // Collect all files organized by subfolder
      const processEntry = async (
        entry: any,
        path: string[] = [],
        depth: number = 0
      ): Promise<void> => {
        if (entry.isFile) {
          const file = await new Promise<File>((resolve) => {
            entry.file(resolve);
          });

          // Determine which folder this file belongs to
          let folderName = '';

          if (isBatchMode && path.length >= 2) {
            // In batch mode: root -> test folder -> files
            // Use the second level folder as the test folder name
            folderName = path[1];
          } else if (!isBatchMode && path.length >= 1) {
            // In single mode: test folder -> files
            // Use the first level folder as the test folder name
            folderName = path[0];
          }

          if (folderName) {
            if (!filesByFolder.has(folderName)) {
              filesByFolder.set(folderName, []);
            }
            filesByFolder.get(folderName)!.push(file);
          }
        } else if (entry.isDirectory) {
          console.log(`${'  '.repeat(depth)}Processing directory: ${entry.name}`);
          const reader = entry.createReader();

          // Read all entries - readEntries() may return max 100 at a time
          let allEntries: any[] = [];
          let batch: any[];

          do {
            batch = await new Promise<any[]>((resolve) => {
              reader.readEntries(resolve);
            });
            allEntries = allEntries.concat(batch);
          } while (batch.length > 0);

          const entries = allEntries;

          // At depth 0 (root), check if we have subdirectories (batch mode)
          if (depth === 0 && entries.some((e: any) => e.isDirectory)) {
            isBatchMode = true;
            console.log('  Detected batch mode (folder contains subfolders)', entries.length);
          }

          for (const childEntry of entries) {
            await processEntry(childEntry, [...path, entry.name], depth + 1);
          }
        }
      };

      // Process all dropped items
      for (let i = 0; i < items.length; i++) {
        const item = items[i];
        if (item.kind === 'file') {
          const entry = item.webkitGetAsEntry();
          if (entry) {
            console.log(`Root entry: ${entry.name} (${entry.isDirectory ? 'directory' : 'file'})`);
            await processEntry(entry, [], 0);
          }
        }
      }

      // Process the collected files into test cases (inline the logic)
      setTotalSubdirectories(filesByFolder.size);

      const cases: TestCaseData[] = [];
      const rejected: Array<{ name: string; reason: string }> = [];
      const errors: string[] = [];

      for (const [folderName, folderFiles] of filesByFolder.entries()) {
        console.log(`Processing test folder: ${folderName} (${folderFiles.length} files)`);

        // Check for required files first
        const hasPrompt = folderFiles.some(
          (f) => f.name.toLowerCase().includes('prompt') && f.name.endsWith('.txt')
        );
        const hasGolden = folderFiles.some(
          (f) =>
            (f.name.toLowerCase().includes('golden') ||
              f.name.toLowerCase().includes('complete')) &&
            (f.name.endsWith('.xlsx') || f.name.endsWith('.xls'))
        );
        const hasTags = folderFiles.some(
          (f) => f.name.toLowerCase().includes('tags') && f.name.endsWith('.txt')
        );

        if (!hasPrompt) {
          rejected.push({ name: folderName, reason: 'Missing prompt.txt file' });
          continue;
        }
        if (!hasGolden) {
          rejected.push({ name: folderName, reason: 'Missing golden file (.xlsx/.xls)' });
          continue;
        }
        if (!hasTags) {
          rejected.push({ name: folderName, reason: 'Missing tags.txt file' });
          continue;
        }

        const testCase = await processTestFiles(folderFiles, folderName);
        if (testCase) {
          // Check if golden query is required
          if (!requireGoldenQuery || testCase.goldenQuery) {
            console.log(`  ✓ Valid test case: ${testCase.taskId}`, testCase);
            cases.push(testCase);
          } else {
            rejected.push({ name: folderName, reason: 'Missing golden_query.txt file' });
          }
        } else {
          rejected.push({ name: folderName, reason: 'Failed to process files' });
        }
      }

      // Set validation results
      setRejectedFolders(rejected);
      if (rejected.length > 0) {
        errors.push(`${rejected.length} folder(s) were rejected due to missing required files`);
      }
      if (cases.length === 0) {
        errors.push(
          'No valid test cases found. Each folder must contain: prompt.txt, golden file, and tags.txt'
        );
      }
      setValidationErrors(errors);

      console.log(`Successfully processed ${cases.length} test cases`);
      setTestCases(cases);
      setIsProcessing(false);
    },
    [requireGoldenQuery] // Add requireGoldenQuery to dependency array
  );

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = async (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);

    if (e.dataTransfer.items) {
      await processBatchDrop(e.dataTransfer.items);
    }
  };

  const handleSave = async () => {
    setLoading(true);
    setUploadProgress({ current: 0, total: testCases.length, taskId: '' });

    try {
      // Use batch processor for parallel uploads with controlled concurrency
      const { createBatchProcessor } = await import('@/lib/utils/batchProcessor');

      const result = await createBatchProcessor({
        items: testCases,
        concurrency: 5, // Limit concurrent uploads to avoid server overload
        processor: async (testCase) => {
          const formData = new FormData();
          formData.append('task_id', testCase.taskId);
          formData.append('user_query', testCase.userQuery);

          if (testCase.initialFile) {
            formData.append('initial_file', testCase.initialFile);
          }

          testCase.supplementaryFiles.forEach((file) => {
            formData.append('supplementary_files', file);
          });

          if (testCase.goldenFile) {
            formData.append('golden_file', testCase.goldenFile);
          }

          if (testCase.goldenQuery) {
            formData.append('golden_query', testCase.goldenQuery);
          }

          // Add test-specific tags plus common tags
          const allTags = [...testCase.tags, ...commonTags];
          allTags.forEach((tag) => {
            formData.append('tags', tag);
          });

          // Use onSave for consistency with CreateTestDialog
          await onSave(formData);
          return { taskId: testCase.taskId };
        },
        onItemStart: (testCase, index) => {
          setUploadProgress((prev) => ({
            ...prev,
            taskId: testCase.taskId
          }));
        },
        onProgress: (completed, total) => {
          setUploadProgress({
            current: completed,
            total,
            taskId: '' // Don't overwrite the taskId set by onItemStart
          });
        }
      });

      // Show summary
      const successful = result.successCount;
      const failed = result.errorCount;

      let message = `Batch import complete: ${successful} succeeded`;
      if (failed > 0) {
        message += `, ${failed} failed`;

        // Show detailed error info
        const errorDetails = result.results
          .filter((r) => r && !r.success)
          .map((r) => {
            const testCase = testCases[r.index];
            const taskId = testCase?.taskId || `Unknown (index ${r.index})`;
            const errorMessage = r.error?.message || 'Unknown error';
            return `${taskId}: ${errorMessage}`;
          })
          .join('\n');
        message += `\n\nFailed tasks:\n${errorDetails}`;
      }
      alert(message);

      // Call onSuccess after batch completes
      if (onSuccess) {
        onSuccess();
      }

      // Reset and close
      handleClear();
      onOpenChange(false);
    } catch (error) {
      console.error('Error in batch import:', error);
      alert('Batch import failed: ' + (error instanceof Error ? error.message : String(error)));
    } finally {
      setLoading(false);
    }
  };

  const handleClear = () => {
    setTestCases([]);
    setCommonTags([]);
    setTagInput('');
    setTotalSubdirectories(0);
    setValidationErrors([]);
    setRejectedFolders([]);
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(newOpen) => {
        if (!newOpen) {
          handleClear();
        }
        onOpenChange(newOpen);
      }}
    >
      <DialogContent className="max-h-[90vh]" style={{ maxWidth: '1024px', width: '100%' }}>
        <DialogHeader>
          <DialogTitle>Batch Import Test Cases</DialogTitle>
        </DialogHeader>

        <div className="space-y-4 overflow-y-auto py-4" style={{ maxHeight: 'calc(90vh - 200px)' }}>
          {/* Drag and Drop Zone */}
          <div
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            className={`rounded-lg border-2 border-dashed p-6 text-center transition-colors ${
              isDragging ? 'border-blue-500 bg-blue-50' : 'border-gray-300'
            }`}
          >
            <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center text-gray-400">
              {/* Simple folder icon using emojis or text */}
              <span className="text-3xl">📁</span>
            </div>
            <p className="text-sm text-gray-600">Drop a folder containing multiple test folders</p>
            <p className="mt-2 text-xs text-gray-400">
              Each subfolder must contain: <strong>prompt.txt</strong>,{' '}
              <strong>golden file (.xlsx/.xls)</strong>, and <strong>tags.txt</strong>
            </p>
          </div>

          {/* Processing indicator */}
          {isProcessing && (
            <div className="py-4 text-center">
              <RefreshCw className="mx-auto mb-2 h-6 w-6 animate-spin" />
              <p className="text-sm text-gray-600">Processing folders...</p>
            </div>
          )}

          {/* Validation errors */}
          {validationErrors.length > 0 && (
            <div className="rounded-md border border-red-200 bg-red-50 p-3">
              <h4 className="mb-2 text-sm font-medium text-red-800">Validation Issues:</h4>
              <ul className="space-y-1 text-sm text-red-700">
                {validationErrors.map((error, index) => (
                  <li key={index}>• {error}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Rejected folders */}
          {rejectedFolders.length > 0 && (
            <div className="rounded-md border border-orange-200 bg-orange-50 p-3">
              <h4 className="mb-2 text-sm font-medium text-orange-800">Rejected Folders:</h4>
              <div className="space-y-1">
                {rejectedFolders.map((folder, index) => (
                  <div key={index} className="text-sm text-orange-700">
                    <span className="font-medium">{folder.name}:</span> {folder.reason}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Test cases found */}
          {testCases.length > 0 && (
            <div>
              <div className="mb-2 flex items-center justify-between">
                <Label>
                  Found {testCases.length} valid test case(s) out of {totalSubdirectories}{' '}
                  subdirectories
                </Label>
                <div className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    id="requireGoldenQuery"
                    checked={requireGoldenQuery}
                    onChange={(e) => setRequireGoldenQuery(e.target.checked)}
                    className="h-4 w-4"
                  />
                  <label htmlFor="requireGoldenQuery" className="text-sm">
                    Require golden query
                  </label>
                </div>
              </div>
              <div className="mt-2 max-h-48 space-y-2 overflow-y-auto rounded-md border p-3">
                {testCases.map((testCase, index) => (
                  <div
                    key={index}
                    className="flex items-center justify-between rounded bg-gray-50 p-2"
                  >
                    <div className="flex-1">
                      <div className="text-sm font-medium">{testCase.taskId}</div>
                      <div className="truncate text-xs text-gray-500">
                        {testCase.userQuery.substring(0, 100)}...
                      </div>
                      <div className="mt-1 text-xs text-gray-400">
                        {testCase.initialFile && '📊 Init'}
                        {testCase.goldenFile && ' 🏆 Golden'}
                        {testCase.goldenQuery ? ' ✓ Golden Query' : ' ⚠️ No Golden Query'}
                        {testCase.supplementaryFiles.length > 0 &&
                          ` 📎 ${testCase.supplementaryFiles.length} files`}
                        {testCase.tags.length > 0 && ` 🏷️ ${testCase.tags.length} tags`}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setTestCases(testCases.filter((_, i) => i !== index));
                      }}
                      className="ml-2 text-gray-500 hover:text-red-500"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Common tags to apply to all */}
          {testCases.length > 0 && (
            <div>
              <Label>Common Tags (will be added to all test cases)</Label>
              <div className="space-y-2">
                <div className="flex gap-2">
                  <Input
                    value={tagInput}
                    onChange={(e) => setTagInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        const cleanedTag = tagInput.toLowerCase().replace(/\s+/g, '_');
                        if (cleanedTag && !commonTags.includes(cleanedTag)) {
                          setCommonTags([...commonTags, cleanedTag]);
                          setTagInput('');
                        }
                      }
                    }}
                    placeholder="Add a tag to all imports (lowercase, no spaces)"
                  />
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => {
                      const cleanedTag = tagInput.toLowerCase().replace(/\s+/g, '_');
                      if (cleanedTag && !commonTags.includes(cleanedTag)) {
                        setCommonTags([...commonTags, cleanedTag]);
                        setTagInput('');
                      }
                    }}
                    disabled={!tagInput}
                  >
                    <Plus className="h-4 w-4" />
                    Add
                  </Button>
                </div>
                {commonTags.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {commonTags.map((tag, index) => (
                      <div
                        key={index}
                        className="inline-flex items-center gap-1 rounded-md bg-blue-100 px-2 py-1 text-sm"
                      >
                        <span>{tag}</span>
                        <button
                          type="button"
                          onClick={() => {
                            setCommonTags(commonTags.filter((_, i) => i !== index));
                          }}
                          className="text-gray-500 hover:text-red-500"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Simple Upload Progress */}
          {uploadProgress.total > 0 && (
            <div className="space-y-2">
              <div className="flex items-center justify-between text-sm">
                <span className="font-medium">
                  Uploading: {uploadProgress.current} of {uploadProgress.total}
                </span>
                <span className="text-gray-500">
                  {Math.round((uploadProgress.current / uploadProgress.total) * 100)}%
                </span>
              </div>
              <div className="h-2.5 w-full rounded-full bg-gray-200">
                <div
                  className="bg-excelgreen h-2.5 rounded-full transition-all duration-300"
                  style={{
                    width: `${(uploadProgress.current / uploadProgress.total) * 100}%`
                  }}
                />
              </div>
              {uploadProgress.taskId && (
                <p className="text-xs text-gray-600">Processing: {uploadProgress.taskId}</p>
              )}
            </div>
          )}
        </div>

        <div className="flex justify-between">
          <Button type="button" variant="ghost" onClick={handleClear} disabled={loading}>
            Clear All
          </Button>

          <div className="flex gap-2">
            <Button variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button onClick={handleSave} disabled={loading || testCases.length === 0}>
              {loading ? (
                <RefreshCw className="mr-2 h-4 w-4 animate-spin" />
              ) : (
                <Plus className="mr-2 h-4 w-4" />
              )}
              Import {testCases.length} Test{testCases.length !== 1 ? 's' : ''}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
