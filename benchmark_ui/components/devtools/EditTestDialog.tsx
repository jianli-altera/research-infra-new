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
import { Plus, RefreshCw, Save, X } from "lucide-react";
import { useEffect, useState } from "react";
import type { EditFormData, TestCase } from "./benchmark-types";

interface EditTestDialogProps {
  test: TestCase | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSave: (taskId: string, formData: FormData) => Promise<void>;
  loading?: boolean;
  canEdit?: boolean;
}

export function EditTestDialog({
  test,
  open,
  onOpenChange,
  onSave,
  loading = false,
  canEdit = true,
}: EditTestDialogProps) {
  const [editForm, setEditForm] = useState<EditFormData>({
    userQuery: "",
    goldenQuery: "",
    initialFile: null,
    supplementaryFiles: [],
    goldenFile: null,
    tags: [],
  });
  const [tagInput, setTagInput] = useState("");
  const [tagError, setTagError] = useState("");

  // Update form when test changes
  useEffect(() => {
    if (test) {
      setEditForm({
        userQuery: test.user_query,
        goldenQuery: test.golden_query || "",
        initialFile: null,
        supplementaryFiles: [],
        goldenFile: null,
        tags: test.tags || [],
      });
      setTagInput("");
      setTagError("");
    }
  }, [test]);

  const handleSave = async () => {
    if (!test) return;

    const formData = new FormData();

    // Always send text fields (empty string will clear)
    formData.append("user_query", editForm.userQuery);
    formData.append("golden_query", editForm.goldenQuery);

    // Only send files if user selected new ones
    if (editForm.initialFile) {
      formData.append("initial_file", editForm.initialFile);
    }

    if (editForm.supplementaryFiles.length > 0) {
      editForm.supplementaryFiles.forEach((file) => {
        formData.append("supplementary_files", file);
      });
    }

    if (editForm.goldenFile) {
      formData.append("golden_file", editForm.goldenFile);
    }

    // Add tags to form data
    editForm.tags.forEach((tag) => {
      formData.append("tags", tag);
    });

    await onSave(test.task_id, formData);
    onOpenChange(false);
  };

  if (!test) return null;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className="max-h-[90vh]"
        style={{ maxWidth: "1024px", width: "100%" }}
      >
        <DialogHeader>
          <DialogTitle>Edit Test: {test.task_id}</DialogTitle>
        </DialogHeader>

        <div
          className="space-y-4 overflow-y-auto py-4"
          style={{ maxHeight: "calc(90vh - 200px)" }}
        >
          {/* User Query - always editable */}
          <div>
            <Label htmlFor="editUserQuery">User Query</Label>
            <textarea
              id="editUserQuery"
              className="min-h-[100px] w-full rounded-md border px-3 py-2"
              value={editForm.userQuery}
              onChange={(e) =>
                setEditForm({ ...editForm, userQuery: e.target.value })
              }
              placeholder="Enter the test query..."
            />
          </div>

          {/* Initial File - show current, option to replace */}
          <div>
            <Label>Initial File</Label>
            <div className="mb-2 text-sm text-gray-600">
              Current:{" "}
              {test.initial_file ? test.initial_file.split("/").pop() : "None"}
            </div>
            <Input
              type="file"
              accept=".xlsx,.xls"
              onChange={(e) => {
                const file = e.target.files?.[0] || null;
                setEditForm({ ...editForm, initialFile: file });
              }}
            />
            <p className="mt-1 text-xs text-gray-500">
              Leave empty to keep current file
            </p>
          </div>

          {/* Supplementary Files - show current, option to replace ALL */}
          <div>
            <Label>Supplementary Files</Label>
            <div className="mb-2 text-sm text-gray-600">
              Current:{" "}
              {test.supplementary_files?.length
                ? test.supplementary_files
                    .map((f) => f.split("/").pop())
                    .join(", ")
                : "None"}
            </div>
            <Input
              type="file"
              multiple
              onChange={(e) => {
                const files = Array.from(e.target.files || []);
                setEditForm({ ...editForm, supplementaryFiles: files });
              }}
            />
            <p className="mt-1 text-xs text-gray-500">
              Selecting files here will replace ALL current files
            </p>
          </div>

          {/* Golden File - show current, option to replace */}
          <div>
            <Label>Golden File</Label>
            <div className="mb-2 text-sm text-amber-600">
              Current:{" "}
              {test.reference_file
                ? "✨ " + test.reference_file.split("/").pop()
                : "None"}
            </div>
            <Input
              type="file"
              accept=".xlsx,.xls"
              onChange={(e) => {
                const file = e.target.files?.[0] || null;
                setEditForm({ ...editForm, goldenFile: file });
              }}
            />
            <p className="mt-1 text-xs text-gray-500">
              Leave empty to keep current file
            </p>
          </div>

          {/* Golden Query - always editable */}
          <div>
            <Label htmlFor="editGoldenQuery">Golden Validation Query</Label>
            <textarea
              id="editGoldenQuery"
              className="min-h-[60px] w-full rounded-md border px-3 py-2 text-sm"
              value={editForm.goldenQuery}
              onChange={(e) =>
                setEditForm({ ...editForm, goldenQuery: e.target.value })
              }
              placeholder="Optional validation query..."
            />
          </div>

          {/* Golden Diff - Read Only */}
          {test.golden_diff && (
            <div>
              <Label>Expected Changes (Auto-generated)</Label>
              <div className="rounded-md border bg-gray-50 p-3 text-sm text-gray-700">
                {test.golden_diff}
              </div>
            </div>
          )}

          {/* Tags */}
          <div>
            <Label htmlFor="tags">Tags</Label>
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
                      if (cleanedTag && !editForm.tags.includes(cleanedTag)) {
                        setEditForm({
                          ...editForm,
                          tags: [...editForm.tags, cleanedTag],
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
                    if (cleanedTag && !editForm.tags.includes(cleanedTag)) {
                      setEditForm({
                        ...editForm,
                        tags: [...editForm.tags, cleanedTag],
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
              {editForm.tags.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {editForm.tags.map((tag, index) => (
                    <div
                      key={index}
                      className="inline-flex items-center gap-1 rounded-md bg-gray-100 px-2 py-1 text-sm"
                    >
                      <span>{tag}</span>
                      <button
                        type="button"
                        onClick={() => {
                          setEditForm({
                            ...editForm,
                            tags: editForm.tags.filter((_, i) => i !== index),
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

        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button onClick={handleSave} disabled={loading || !canEdit}>
            {loading ? (
              <RefreshCw className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <Save className="mr-2 h-4 w-4" />
            )}
            Save Changes
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
