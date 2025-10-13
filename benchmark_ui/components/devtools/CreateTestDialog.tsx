"use client";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  File,
  FileSpreadsheet,
  FolderOpen,
  Plus,
  RefreshCw,
  X,
} from "lucide-react";
import { useCallback, useState } from "react";
import { processTestFiles, TestCaseData } from "./utils";

interface CreateTestDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSave: (formData: FormData) => Promise<void>;
  loading?: boolean;
}

// Validation function for task ID
const validateTaskId = (value: string): boolean => {
  // Only allow letters, numbers, and underscores
  const validPattern = /^[a-zA-Z0-9_]*$/;
  return validPattern.test(value);
};

// Helper component for file display
const FileDisplay = ({
  file,
  onRemove,
  icon: Icon = File,
}: {
  file: File | null;
  onRemove: () => void;
  icon?: any;
}) => {
  if (!file) return null;

  return (
    <div className="mt-2 flex items-center justify-between rounded-md border bg-gray-50 p-2">
      <div className="flex items-center gap-2">
        <Icon className="h-4 w-4 text-gray-500" />
        <span className="text-sm text-gray-700">{file.name}</span>
        <span className="text-xs text-gray-500">
          ({(file.size / 1024).toFixed(1)} KB)
        </span>
      </div>
      <button
        type="button"
        onClick={onRemove}
        className="text-gray-500 transition-colors hover:text-red-500"
      >
        <X className="h-4 w-4" />
      </button>
    </div>
  );
};

export function CreateTestDialog({
  open,
  onOpenChange,
  onSave,
  loading = false,
}: CreateTestDialogProps) {
  const [newTest, setNewTest] = useState<TestCaseData>({
    taskId: "",
    userQuery: "",
    initialFile: null,
    supplementaryFiles: [],
    goldenFile: null,
    goldenQuery: "",
    tags: [],
  });

  const [taskIdError, setTaskIdError] = useState("");
  const [tagInput, setTagInput] = useState("");
  const [tagError, setTagError] = useState("");
  const [isDragging, setIsDragging] = useState(false);

  // Simplified drag-drop handler
  const processFolderDrop = useCallback(async (items: DataTransferItemList) => {
    const files: File[] = [];
    let folderName = "";

    const processEntry = async (entry: any): Promise<void> => {
      if (entry.isFile) {
        const file = await new Promise<File>((resolve) => {
          entry.file(resolve);
        });
        files.push(file);
      } else if (entry.isDirectory) {
        const reader = entry.createReader();
        const entries = await new Promise<any[]>((resolve) => {
          reader.readEntries(resolve);
        });
        for (const childEntry of entries) {
          await processEntry(childEntry);
        }
      }
    };

    for (let i = 0; i < items.length; i++) {
      const item = items[i];
      if (item.kind === "file") {
        const entry = item.webkitGetAsEntry();
        if (entry) {
          if (entry.isDirectory) {
            folderName = entry.name;
          }
          await processEntry(entry);
        }
      }
    }

    // Inline the processFiles logic here
    const updatedTest = await processTestFiles(files, folderName);
    if (!updatedTest) {
      throw new Error("No valid test found in the dropped folder.");
    }
    // Update form state
    setNewTest((prev) => ({ ...prev, ...updatedTest }));
    setTaskIdError("");
  }, []);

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
      await processFolderDrop(e.dataTransfer.items);
    }
  };

  const handleSave = async () => {
    if (!newTest.taskId || !newTest.userQuery) {
      alert("Task ID and Query are required");
      return;
    }

    // Validate task ID format
    if (!validateTaskId(newTest.taskId)) {
      alert("Task ID can only contain letters, numbers, and underscores");
      return;
    }

    const formData = new FormData();
    formData.append("task_id", newTest.taskId);
    formData.append("user_query", newTest.userQuery);

    if (newTest.initialFile) {
      formData.append("initial_file", newTest.initialFile);
    }

    newTest.supplementaryFiles.forEach((file) => {
      formData.append("supplementary_files", file);
    });

    if (newTest.goldenFile) {
      formData.append("golden_file", newTest.goldenFile);
    }

    if (newTest.goldenQuery) {
      formData.append("golden_query", newTest.goldenQuery);
    }

    // Add tags to form data
    newTest.tags.forEach((tag) => {
      formData.append("tags", tag);
    });

    await onSave(formData);

    // Reset form
    setNewTest({
      taskId: "",
      userQuery: "",
      initialFile: null,
      supplementaryFiles: [],
      goldenFile: null,
      goldenQuery: "",
      tags: [],
    });
    setTaskIdError("");
    setTagInput("");
    setTagError("");
    onOpenChange(false);
  };

  // Add a clear/reset function
  const handleClear = () => {
    setNewTest({
      taskId: "",
      userQuery: "",
      initialFile: null,
      supplementaryFiles: [],
      goldenFile: null,
      goldenQuery: "",
      tags: [],
    });
    setTaskIdError("");
    setTagInput("");
    setTagError("");
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(newOpen) => {
        // If closing the dialog, clear the form
        if (!newOpen) {
          handleClear();
        }
        // Call the parent's onOpenChange
        onOpenChange(newOpen);
      }}
    >
      <DialogContent
        className="max-h-[90vh]"
        style={{ maxWidth: "1024px", width: "100%" }}
      >
        <DialogHeader>
          <DialogTitle>Create New Test Case</DialogTitle>
        </DialogHeader>

        <div
          className="space-y-4 overflow-y-auto py-4"
          style={{ maxHeight: "calc(90vh - 200px)" }}
        >
          {/* Drag and Drop Zone */}
          <div
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            className={`rounded-lg border-2 border-dashed p-6 text-center transition-colors ${
              isDragging ? "border-blue-500 bg-blue-50" : "border-gray-300"
            }`}
          >
            <FolderOpen className="mx-auto mb-3 h-12 w-12 text-gray-400" />
            <p className="text-sm text-gray-600">
              Drag and drop a test folder here to auto-populate fields
            </p>
            <p className="mt-2 text-xs text-gray-500">
              Expected: prompt.txt, init/blank Excel, golden Excel, tags.txt,
              etc.
            </p>

            {/* Show import status if files were loaded */}
            {(newTest.initialFile ||
              newTest.goldenFile ||
              newTest.userQuery) && (
              <div className="mt-4 rounded-md border border-green-200 bg-green-50 p-3">
                <p className="mb-1 text-xs font-medium text-green-800">
                  ✓ Imported from folder
                </p>
                <div className="space-y-0.5 text-left text-xs text-green-700">
                  {newTest.userQuery && <div>• Query loaded</div>}
                  {newTest.initialFile && (
                    <div>• Initial file: {newTest.initialFile.name}</div>
                  )}
                  {newTest.goldenFile && (
                    <div>• Golden file: {newTest.goldenFile.name}</div>
                  )}
                  {newTest.supplementaryFiles.length > 0 && (
                    <div>
                      • {newTest.supplementaryFiles.length} supplementary files
                    </div>
                  )}
                  {newTest.tags.length > 0 && (
                    <div>• {newTest.tags.length} tags</div>
                  )}
                </div>
              </div>
            )}
          </div>

          <div>
            <Label htmlFor="taskId">Task ID</Label>
            <Input
              id="taskId"
              value={newTest.taskId}
              onChange={(e) => {
                const value = e.target.value;

                // Check if value is valid
                if (validateTaskId(value)) {
                  setNewTest({ ...newTest, taskId: value });
                  setTaskIdError("");
                } else {
                  // Still update the value but show error
                  setNewTest({ ...newTest, taskId: value });
                  setTaskIdError(
                    "Only letters, numbers, and underscores allowed",
                  );
                }
              }}
              placeholder="test_11"
              className={taskIdError ? "border-red-500" : ""}
            />
            {taskIdError && (
              <p className="mt-1 text-xs text-red-500">{taskIdError}</p>
            )}
          </div>

          <div>
            <Label htmlFor="userQuery">User Query</Label>
            <textarea
              id="userQuery"
              className="min-h-[100px] w-full rounded-md border px-3 py-2"
              value={newTest.userQuery}
              onChange={(e) =>
                setNewTest({ ...newTest, userQuery: e.target.value })
              }
              placeholder="Describe what the test should do..."
            />
          </div>

          {/* Initial Excel File */}
          <div>
            <Label htmlFor="initialFile">
              Initial File (Optional - Excel or JSON snapshot)
            </Label>
            {newTest.initialFile ? (
              <FileDisplay
                file={newTest.initialFile}
                onRemove={() => setNewTest({ ...newTest, initialFile: null })}
                icon={FileSpreadsheet}
              />
            ) : (
              <Input
                id="initialFile"
                type="file"
                accept=".xlsx,.xls,.json" // Add .json support
                onChange={(e) => {
                  const file = e.target.files?.[0] || null;
                  setNewTest({ ...newTest, initialFile: file });
                }}
              />
            )}
          </div>

          {/* Supplementary Files */}
          <div>
            <Label htmlFor="supplementaryFiles">
              Supplementary Files (Optional)
            </Label>
            {newTest.supplementaryFiles.length > 0 ? (
              <div className="mt-2 space-y-2">
                {newTest.supplementaryFiles.map((file, index) => (
                  <FileDisplay
                    key={index}
                    file={file}
                    onRemove={() => {
                      setNewTest({
                        ...newTest,
                        supplementaryFiles: newTest.supplementaryFiles.filter(
                          (_, i) => i !== index,
                        ),
                      });
                    }}
                  />
                ))}
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    const input = document.createElement("input");
                    input.type = "file";
                    input.multiple = true;
                    input.onchange = (e) => {
                      const files = Array.from(
                        (e.target as HTMLInputElement).files || [],
                      );
                      setNewTest({
                        ...newTest,
                        supplementaryFiles: [
                          ...newTest.supplementaryFiles,
                          ...files,
                        ],
                      });
                    };
                    input.click();
                  }}
                >
                  <Plus className="mr-2 h-4 w-4" />
                  Add More Files
                </Button>
              </div>
            ) : (
              <Input
                id="supplementaryFiles"
                type="file"
                multiple
                onChange={(e) => {
                  const files = Array.from(e.target.files || []);
                  setNewTest({ ...newTest, supplementaryFiles: files });
                }}
              />
            )}
          </div>

          {/* Golden File */}
          <div>
            <Label htmlFor="goldenFile">
              Golden File (Optional - Excel file for validation)
            </Label>
            {newTest.goldenFile ? (
              <FileDisplay
                file={newTest.goldenFile}
                onRemove={() => setNewTest({ ...newTest, goldenFile: null })}
                icon={FileSpreadsheet}
              />
            ) : (
              <Input
                id="goldenFile"
                type="file"
                accept=".xlsx,.xls"
                onChange={(e) => {
                  const file = e.target.files?.[0] || null;
                  setNewTest({ ...newTest, goldenFile: file });
                }}
              />
            )}
          </div>

          <div>
            <Label htmlFor="goldenQuery">
              Golden Validation Query (Optional)
            </Label>
            <textarea
              id="goldenQuery"
              className="min-h-[60px] w-full rounded-md border px-3 py-2 text-sm"
              value={newTest.goldenQuery}
              onChange={(e) =>
                setNewTest({ ...newTest, goldenQuery: e.target.value })
              }
              placeholder="If provided with a golden file, will run a second validation stage in ASK mode (e.g., 'Compare the output against the golden file and identify any discrepancies')"
            />
          </div>

          <div>
            <Label htmlFor="tags">Tags (Optional)</Label>
            <div className="space-y-2">
              <div className="flex gap-2">
                <Input
                  id="tags"
                  value={tagInput}
                  onChange={(e) => {
                    const value = e.target.value;
                    // Validate: lowercase, no spaces
                    const validTag = value.toLowerCase().replace(/\s+/g, "");
                    if (value !== validTag) {
                      setTagError("Tags must be lowercase with no spaces");
                    } else {
                      setTagError("");
                    }
                    setTagInput(value);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      const cleanedTag = tagInput
                        .toLowerCase()
                        .replace(/\s+/g, "");
                      if (cleanedTag && !newTest.tags.includes(cleanedTag)) {
                        setNewTest({
                          ...newTest,
                          tags: [...newTest.tags, cleanedTag],
                        });
                        setTagInput("");
                        setTagError("");
                      }
                    }
                  }}
                  placeholder="Add a tag (lowercase, no spaces)"
                  className={tagError ? "border-red-500" : ""}
                />
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    const cleanedTag = tagInput
                      .toLowerCase()
                      .replace(/\s+/g, "");
                    if (cleanedTag && !newTest.tags.includes(cleanedTag)) {
                      setNewTest({
                        ...newTest,
                        tags: [...newTest.tags, cleanedTag],
                      });
                      setTagInput("");
                      setTagError("");
                    }
                  }}
                  disabled={!tagInput || !!tagError}
                >
                  <Plus className="h-4 w-4" />
                  Add
                </Button>
              </div>
              {tagError && <p className="text-xs text-red-500">{tagError}</p>}
              {newTest.tags.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {newTest.tags.map((tag, index) => (
                    <div
                      key={index}
                      className="inline-flex items-center gap-1 rounded-md bg-gray-100 px-2 py-1 text-sm"
                    >
                      <span>{tag}</span>
                      <button
                        type="button"
                        onClick={() => {
                          setNewTest({
                            ...newTest,
                            tags: newTest.tags.filter((_, i) => i !== index),
                          });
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
        </div>

        <div className="flex justify-between">
          <Button
            type="button"
            variant="ghost"
            onClick={handleClear}
            disabled={loading}
          >
            Clear All
          </Button>

          <div className="flex gap-2">
            <Button
              variant="outline"
              onClick={() => {
                handleClear();
                onOpenChange(false);
              }}
            >
              Cancel
            </Button>
            <Button
              onClick={handleSave}
              disabled={
                loading ||
                !newTest.taskId ||
                !newTest.userQuery ||
                !!taskIdError
              }
            >
              {loading ? (
                <RefreshCw className="mr-2 h-4 w-4 animate-spin" />
              ) : (
                <Plus className="mr-2 h-4 w-4" />
              )}
              Create Test
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
