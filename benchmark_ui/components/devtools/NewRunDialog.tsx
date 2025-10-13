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
import { AGENT_NAMES } from "@/lib/constants/agent-names";
import { MODEL_NAMES } from "@/lib/constants/models";
import {
  ChevronLeft,
  ChevronRight,
  Download,
  Edit,
  FileSearch,
  Play,
  RefreshCw,
  Search,
  Tag,
  Trash2,
  X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { TestCase } from "./benchmark-types";
import { MODAL_API_BASE_URL } from "./benchmark-types";

interface NewRunDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  availableTests: TestCase[];
  testsLoading: boolean;
  onLongcutTest: (
    tasks: Record<string, number>,
    vals: Record<string, number>,
    taskType: "name" | "tag",
    prLink: string,
    programmaticOnly?: boolean,
  ) => Promise<void>;
  onStartRun: (
    tests: Record<string, number>,
    targetUrl: string,
    prLink: string,
    model: string,
    numVerificationRuns: number,
    programmaticOnly?: boolean,
    agentMode?: string,
  ) => Promise<void>;
  onEditTest: (test: TestCase) => void;
  onDeleteTest: (taskId: string, silent?: boolean) => void | Promise<void>;
  onRefreshTests?: () => void;
  loading?: boolean;
  // Pagination props
  currentPage?: number;
  hasNext?: boolean;
  hasPrev?: boolean;
  onPageChange?: (page: number, tags?: string[], search?: string) => void;
  // Tags props
  allTags?: string[];
  onTagsUpdate?: () => void;
}

interface NewRunForm {
  targetUrl: string;
  prLink: string;
  selectedTests: Set<string>;
  selectedModel: string;
  selectedAgentMode: string;
  numVerificationRuns: number;
  trialsPerTest: number;
  programmaticOnly: boolean;
  runMode: "shortcut" | "longcut"; // Which mode to use
  runsPerTask?: { [key: string]: number };
  valsPerTask?: { [key: string]: number };
}

// Helper function to validate URL
const isValidUrl = (urlString: string): boolean => {
  const trimmed = urlString.trim();
  if (!trimmed) return false;

  if (!trimmed.startsWith("http://") && !trimmed.startsWith("https://")) {
    return false;
  }

  try {
    new URL(trimmed);
    return true;
  } catch {
    return false;
  }
};

const exportTest = async (taskId: string) => {
  const url = `${MODAL_API_BASE_URL}/export-test/${taskId}`;
  window.open(url, "_blank");
};

export function NewRunDialog({
  open,
  onOpenChange,
  availableTests,
  testsLoading,
  onStartRun,
  onLongcutTest,
  onEditTest,
  onDeleteTest,
  onRefreshTests,
  loading = false,
  currentPage = 1,
  hasNext = false,
  hasPrev = false,
  onPageChange,
  allTags = [],
  onTagsUpdate,
}: NewRunDialogProps) {
  const [newRun, setNewRun] = useState<NewRunForm>({
    targetUrl: "https://staging.tryshortcut.ai",
    prLink: "",
    selectedTests: new Set<string>(),
    selectedModel: MODEL_NAMES.SONNET45,
    selectedAgentMode: AGENT_NAMES.MEDIUM_ACTION,
    numVerificationRuns: 1,
    trialsPerTest: 1,
    programmaticOnly: true,
    runMode: "shortcut",
    runsPerTask: {},
    valsPerTask: {},
  });

  const [urlError, setUrlError] = useState("");
  const [selectedTagFilters, setSelectedTagFilters] = useState<Set<string>>(
    new Set(),
  );
  const [tagSearchText, setTagSearchText] = useState("");
  const [supplementaryFilesFilter, setSupplementaryFilesFilter] =
    useState<string>("all");
  const [goldenQueriesFilter, setGoldenQueriesFilter] = useState<string>("all");
  const [goldenDiffsFilter, setGoldenDiffsFilter] = useState<string>("all");
  const [isDeleting, setIsDeleting] = useState(false);
  const [isGeneratingDiffs, setIsGeneratingDiffs] = useState(false);
  const [bulkTagInput, setBulkTagInput] = useState("");
  const [bulkTagError, setBulkTagError] = useState("");
  const [isAddingTags, setIsAddingTags] = useState(false);
  const [searchText, setSearchText] = useState("");
  const searchDebounceTimer = useRef<NodeJS.Timeout | null>(null);

  // Filter tags based on search text
  const filteredTags = tagSearchText
    ? allTags.filter((tag) =>
        tag.toLowerCase().includes(tagSearchText.toLowerCase()),
      )
    : allTags;

  // Apply tag filters by refetching from server
  const applyTagFilters = () => {
    if (onPageChange) {
      const selectedTags = Array.from(selectedTagFilters);
      onPageChange(
        1,
        selectedTags.length > 0 ? selectedTags : undefined,
        searchText || undefined,
      );
    }
  };

  // Debounced search handler
  const handleSearchChange = (value: string) => {
    setSearchText(value);

    // Clear existing timer
    if (searchDebounceTimer.current) {
      clearTimeout(searchDebounceTimer.current);
    }

    // Set new timer to trigger search after 500ms
    searchDebounceTimer.current = setTimeout(() => {
      if (onPageChange) {
        const selectedTags = Array.from(selectedTagFilters);
        onPageChange(
          1,
          selectedTags.length > 0 ? selectedTags : undefined,
          value || undefined,
        );
      }
    }, 500);
  };

  // Cleanup debounce timer on unmount
  useEffect(() => {
    return () => {
      if (searchDebounceTimer.current) {
        clearTimeout(searchDebounceTimer.current);
      }
    };
  }, []);

  // Filter tests client-side (supplementary files, golden queries, golden diffs)
  // Tag filtering and search are done server-side
  const filteredTests = availableTests.filter((test) => {
    // Supplementary files filter
    if (
      supplementaryFilesFilter === "with" &&
      (!test.supplementary_files || test.supplementary_files.length === 0)
    ) {
      return false;
    }
    if (
      supplementaryFilesFilter === "without" &&
      test.supplementary_files &&
      test.supplementary_files.length > 0
    ) {
      return false;
    }

    // Golden queries filter
    if (goldenQueriesFilter === "with" && !test.golden_query) {
      return false;
    }
    if (goldenQueriesFilter === "without" && test.golden_query) {
      return false;
    }

    // Golden diffs filter
    if (goldenDiffsFilter === "with" && !test.golden_diff) {
      return false;
    }
    if (goldenDiffsFilter === "without" && test.golden_diff) {
      return false;
    }

    return true;
  });

  const handleStartRun = async () => {
    if (newRun.selectedTests.size === 0) {
      alert("Please select at least one test case");
      return;
    }

    if (newRun.runMode === "shortcut") {
      if (!isValidUrl(newRun.targetUrl)) {
        alert("Please enter a valid URL starting with http:// or https://");
        return;
      }

      const tests: Record<string, number> = {};
      newRun.selectedTests.forEach((testId) => {
        tests[testId] = newRun.trialsPerTest;
      });

      await onStartRun(
        tests,
        newRun.targetUrl,
        newRun.prLink,
        newRun.selectedModel,
        newRun.numVerificationRuns,
        newRun.programmaticOnly,
        newRun.selectedAgentMode,
      );
    } else {
      // Longcut mode
      const tasks = Array.from(newRun.selectedTests.values()).reduce(
        (acc, testId) => {
          acc[testId] = newRun.runsPerTask?.[testId] ?? newRun.trialsPerTest;
          return acc;
        },
        {} as Record<string, number>,
      );

      const vals = Array.from(newRun.selectedTests.values()).reduce(
        (acc, testId) => {
          acc[testId] =
            newRun.valsPerTask?.[testId] ?? newRun.numVerificationRuns;
          return acc;
        },
        {} as Record<string, number>,
      );

      await onLongcutTest(
        tasks,
        vals,
        "name",
        newRun.prLink,
        newRun.programmaticOnly,
      );
    }

    resetForm();
  };

  const resetForm = () => {
    setNewRun({
      targetUrl: "https://staging.tryshortcut.ai",
      prLink: "",
      selectedTests: new Set<string>(),
      selectedModel: MODEL_NAMES.SONNET45,
      selectedAgentMode: AGENT_NAMES.MEDIUM_ACTION,
      numVerificationRuns: 1,
      trialsPerTest: 1,
      programmaticOnly: true,
      runMode: "shortcut",
      runsPerTask: {},
      valsPerTask: {},
    });
    setSelectedTagFilters(new Set());
    setTagSearchText("");
    setSupplementaryFilesFilter("all");
    setGoldenQueriesFilter("all");
    setGoldenDiffsFilter("all");
    setBulkTagInput("");
    setBulkTagError("");
    setSearchText("");
    onOpenChange(false);
  };

  const handleDeleteByTag = async () => {
    if (selectedTagFilters.size === 0) return;

    const testsWithTags = availableTests.filter((test) => {
      const testTags = test.tags || [];
      // OR mode: test has ANY of the selected tags
      return Array.from(selectedTagFilters).some((tag) =>
        testTags.includes(tag),
      );
    });
    const testCount = testsWithTags.length;

    if (testCount === 0) return;

    const tagsStr = Array.from(selectedTagFilters).join(", ");
    const confirmMessage = `Are you sure you want to delete ALL ${testCount} test(s) with any of these tags: "${tagsStr}"?\n\nThis will delete:\n${testsWithTags
      .slice(0, 5)
      .map((t) => `• ${t.task_id}`)
      .join(
        "\n",
      )}${testCount > 5 ? `\n... and ${testCount - 5} more` : ""}\n\nThis action cannot be undone.`;

    if (!confirm(confirmMessage)) {
      return;
    }

    setIsDeleting(true);

    try {
      const formData = new FormData();
      Array.from(selectedTagFilters).forEach((tag) => {
        formData.append("tags", tag);
      });
      formData.append("require_all", "false"); // Always use OR mode

      const response = await fetch(
        `${MODAL_API_BASE_URL}/delete-tests-by-tags`,
        {
          method: "DELETE",
          body: formData,
        },
      );

      const data = await response.json();

      if (response.ok) {
        alert(
          `Successfully deleted ${data.deleted_count} test(s) with tags: "${tagsStr}"`,
        );

        setSelectedTagFilters(new Set());
        const deletedIds = new Set(
          data.deleted_tests.map((t: any) => t.task_id),
        );
        const newSelected = new Set(
          Array.from(newRun.selectedTests).filter((id) => !deletedIds.has(id)),
        );
        setNewRun({ ...newRun, selectedTests: newSelected });

        if (onRefreshTests) {
          onRefreshTests();
        }
      } else {
        throw new Error(data.error || "Failed to delete tests");
      }
    } catch (error) {
      console.error("Error deleting tests by tag:", error);
      alert(
        "Failed to delete tests: " +
          (error instanceof Error ? error.message : String(error)),
      );
    } finally {
      setIsDeleting(false);
    }
  };

  const handleGenerateGoldenDiffs = async () => {
    if (newRun.selectedTests.size === 0) return;

    const selectedTestsArray = Array.from(newRun.selectedTests);
    const testCount = selectedTestsArray.length;

    const confirmMessage = `Generate golden diffs for ${testCount} selected test(s)?\n\nThis will compare initial and reference files for:\n${selectedTestsArray
      .slice(0, 5)
      .join("\n• ")}${testCount > 5 ? `\n... and ${testCount - 5} more` : ""}`;

    if (!confirm(confirmMessage)) {
      return;
    }

    setIsGeneratingDiffs(true);

    try {
      const formData = new FormData();
      selectedTestsArray.forEach((testId) => {
        formData.append("test_ids", testId);
      });

      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 900000);

      const response = await fetch(
        `${MODAL_API_BASE_URL}/regenerate-golden-diffs`,
        {
          method: "POST",
          body: formData,
          signal: controller.signal,
        },
      );

      clearTimeout(timeoutId);

      const data = await response.json();

      if (response.ok) {
        const message = `Golden Diff Generation Results:\n\n✅ Updated: ${data.updated.length} tests\n❌ Failed: ${data.failed.length} tests\n⏭️ Skipped: ${data.skipped.length} tests\n\nTotal processed: ${data.total_processed}`;

        alert(message);

        if (onRefreshTests) {
          onRefreshTests();
        }
      } else {
        throw new Error(data.error || "Failed to generate golden diffs");
      }
    } catch (error) {
      console.error("Error generating golden diffs:", error);
      if (error instanceof Error && error.name === "AbortError") {
        alert(
          "Request timed out after 15 minutes. The golden diff generation may still be processing.",
        );
      } else {
        alert(
          "Failed to generate golden diffs: " +
            (error instanceof Error ? error.message : String(error)),
        );
      }
    } finally {
      setIsGeneratingDiffs(false);
    }
  };

  const handleDeleteSelected = async () => {
    if (newRun.selectedTests.size === 0) return;

    const selectedTestsArray = Array.from(newRun.selectedTests);
    const testCount = selectedTestsArray.length;

    const confirmMessage = `Are you sure you want to delete ${testCount} selected test(s)?\n\nThis will delete:\n${selectedTestsArray
      .slice(0, 5)
      .join(
        "\n• ",
      )}${testCount > 5 ? `\n... and ${testCount - 5} more` : ""}\n\nThis action cannot be undone.`;

    if (!confirm(confirmMessage)) {
      return;
    }

    setIsDeleting(true);

    try {
      const response = await fetch(`${MODAL_API_BASE_URL}/delete-tests-batch`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ task_ids: selectedTestsArray }),
      });

      const data = await response.json();

      if (response.ok && data.success) {
        setNewRun({ ...newRun, selectedTests: new Set() });

        alert(`Successfully deleted ${data.deleted_count} test(s)`);

        if (onRefreshTests) {
          onRefreshTests();
        }
      } else {
        throw new Error(data.error || "Failed to delete tests");
      }
    } catch (error) {
      console.error("Error deleting selected tests:", error);
      alert(
        "Failed to delete tests: " +
          (error instanceof Error ? error.message : String(error)),
      );
    } finally {
      setIsDeleting(false);
    }
  };

  const handleAddTagToSelected = async () => {
    if (newRun.selectedTests.size === 0) return;

    const cleanedTag = bulkTagInput.toLowerCase().replace(/\s+/g, "");
    if (!cleanedTag) {
      setBulkTagError("Tag cannot be empty");
      return;
    }

    const selectedTestsArray = Array.from(newRun.selectedTests);
    const testCount = selectedTestsArray.length;

    const confirmMessage = `Add tag "${cleanedTag}" to ${testCount} selected test(s)?`;

    if (!confirm(confirmMessage)) {
      return;
    }

    setIsAddingTags(true);
    let successCount = 0;
    const failedTests = [];

    try {
      for (const testId of selectedTestsArray) {
        try {
          const test = availableTests.find((t) => t.task_id === testId);
          if (!test) continue;

          const currentTags = test.tags || [];
          if (currentTags.includes(cleanedTag)) {
            continue;
          }

          const updatedTags = [...currentTags, cleanedTag];

          const formData = new FormData();
          formData.append("user_query", test.user_query);
          formData.append("golden_query", test.golden_query || "");

          updatedTags.forEach((tag) => {
            formData.append("tags", tag);
          });

          const response = await fetch(
            `${MODAL_API_BASE_URL}/update-test/${testId}`,
            {
              method: "PUT",
              body: formData,
            },
          );

          if (response.ok) {
            successCount++;
          } else {
            throw new Error(`HTTP ${response.status}`);
          }
        } catch (error) {
          console.error(`Failed to add tag to test ${testId}:`, error);
          failedTests.push(testId);
        }
      }

      if (successCount > 0) {
        setBulkTagInput("");
        setBulkTagError("");

        if (failedTests.length > 0) {
          alert(
            `Successfully added tag "${cleanedTag}" to ${successCount} test(s).\nFailed to update: ${failedTests.join(", ")}`,
          );
        } else {
          alert(
            `Successfully added tag "${cleanedTag}" to ${successCount} test(s)`,
          );
        }

        if (onRefreshTests) {
          onRefreshTests();
        }
        // Refresh tags list to include newly added tag
        if (onTagsUpdate) {
          onTagsUpdate();
        }
      } else {
        throw new Error("Failed to add tag to any tests");
      }
    } catch (error) {
      console.error("Error adding tags to selected tests:", error);
      alert(
        "Failed to add tags: " +
          (error instanceof Error ? error.message : String(error)),
      );
    } finally {
      setIsAddingTags(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className="max-h-[90vh]"
        style={{ maxWidth: "1400px", width: "100%" }}
      >
        <DialogHeader>
          <DialogTitle>Start New Benchmark Run</DialogTitle>
        </DialogHeader>

        <div
          className="space-y-4 overflow-y-auto"
          style={{ maxHeight: "calc(90vh - 200px)" }}
        >
          {/* Run Configuration */}
          <div
            className="rounded-lg border bg-gray-50 p-4"
            style={{ minHeight: "280px" }}
          >
            <h3 className="mb-3 text-sm font-semibold">Run Configuration</h3>

            {/* Mode Selection */}
            <div className="mb-3">
              <Label>Run Mode</Label>
              <div className="mt-1 flex gap-2">
                <button
                  onClick={() => setNewRun({ ...newRun, runMode: "shortcut" })}
                  className={`rounded px-4 py-2 text-sm ${
                    newRun.runMode === "shortcut"
                      ? "bg-blue-500 text-white"
                      : "border bg-white hover:bg-gray-50"
                  }`}
                >
                  Shortcut
                </button>
                <button
                  onClick={() => setNewRun({ ...newRun, runMode: "longcut" })}
                  className={`rounded px-4 py-2 text-sm ${
                    newRun.runMode === "longcut"
                      ? "bg-blue-500 text-white"
                      : "border bg-white hover:bg-gray-50"
                  }`}
                >
                  Longcut
                </button>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              {/* Environment URL - always rendered but hidden for longcut mode */}
              <div
                style={{
                  visibility:
                    newRun.runMode === "shortcut" ? "visible" : "hidden",
                }}
              >
                <Label htmlFor="targetUrl">
                  Environment URL (Previously Target URL)
                </Label>
                <Input
                  id="targetUrl"
                  value={newRun.targetUrl}
                  onChange={(e) => {
                    const value = e.target.value;
                    setNewRun({ ...newRun, targetUrl: value });
                    if (value && !isValidUrl(value)) {
                      setUrlError("Please enter a valid URL");
                    } else {
                      setUrlError("");
                    }
                  }}
                  placeholder="https://staging.tryshortcut.ai"
                  className={urlError ? "border-red-500" : ""}
                  disabled={newRun.runMode !== "shortcut"}
                />
                {urlError && (
                  <p className="mt-1 text-xs text-red-500">{urlError}</p>
                )}
              </div>

              {/* PR Link (optional) - always rendered but hidden for longcut mode */}
              <div
                style={{
                  visibility:
                    newRun.runMode === "shortcut" ? "visible" : "hidden",
                }}
              >
                <Label htmlFor="prLink">PR Link (optional)</Label>
                <Input
                  id="prLink"
                  value={newRun.prLink}
                  onChange={(e) =>
                    setNewRun({ ...newRun, prLink: e.target.value })
                  }
                  placeholder="https://github.com/lyfegame/shortcut/pull/123"
                  disabled={newRun.runMode !== "shortcut"}
                />
              </div>

              {/* AI Model (shortcut) / Agent URL (longcut) - same position, different controls */}
              <div>
                <Label
                  htmlFor={newRun.runMode === "shortcut" ? "model" : "agentUrl"}
                >
                  {newRun.runMode === "shortcut" ? "AI Model" : "Agent URL"}
                </Label>
                {newRun.runMode === "shortcut" ? (
                  <select
                    id="model"
                    value={newRun.selectedModel}
                    onChange={(e) =>
                      setNewRun({ ...newRun, selectedModel: e.target.value })
                    }
                    className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
                  >
                    {Object.entries(MODEL_NAMES).map(([_key, value]) => (
                      <option key={value} value={value}>
                        {value}
                      </option>
                    ))}
                  </select>
                ) : (
                  <Input
                    id="agentUrl"
                    value={newRun.prLink}
                    onChange={(e) =>
                      setNewRun({ ...newRun, prLink: e.target.value })
                    }
                    placeholder="https://pr-xyz.shortcut.ai..."
                  />
                )}
              </div>

              {/* Agent Mode - always rendered but hidden for longcut mode */}
              <div
                style={{
                  visibility:
                    newRun.runMode === "shortcut" ? "visible" : "hidden",
                }}
              >
                <Label htmlFor="agentMode">Agent Mode</Label>
                <select
                  id="agentMode"
                  value={newRun.selectedAgentMode}
                  onChange={(e) =>
                    setNewRun({ ...newRun, selectedAgentMode: e.target.value })
                  }
                  className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
                  disabled={newRun.runMode !== "shortcut"}
                >
                  {Object.entries(AGENT_NAMES).map(([key, value]) => (
                    <option key={key} value={value}>
                      {value}
                    </option>
                  ))}
                </select>
              </div>

              {/* Trials per Test */}
              <div>
                <Label htmlFor="trialsPerTest">Trials per Test</Label>
                <Input
                  id="trialsPerTest"
                  type="number"
                  min="1"
                  max="10"
                  value={newRun.trialsPerTest}
                  onChange={(e) => {
                    const value = parseInt(e.target.value) || 1;
                    const clampedValue = Math.min(10, Math.max(1, value));
                    setNewRun({ ...newRun, trialsPerTest: clampedValue });
                  }}
                />
              </div>

              {/* Verifications per Trial */}
              <div>
                <Label htmlFor="numVerifications">
                  Verifications per Trial
                </Label>
                <Input
                  id="numVerifications"
                  type="number"
                  min="0"
                  max="10"
                  value={newRun.numVerificationRuns}
                  onChange={(e) => {
                    const value = parseInt(e.target.value) || 0;
                    const clampedValue = Math.min(10, Math.max(0, value));
                    setNewRun({ ...newRun, numVerificationRuns: clampedValue });
                  }}
                  disabled={newRun.programmaticOnly}
                />
              </div>
            </div>

            {/* Programmatic Only Checkbox */}
            <div className="mt-3 flex items-center space-x-2">
              <input
                type="checkbox"
                id="programmaticOnly"
                checked={newRun.programmaticOnly}
                onChange={(e) =>
                  setNewRun({ ...newRun, programmaticOnly: e.target.checked })
                }
                className="h-4 w-4 rounded border-gray-300"
              />
              <Label htmlFor="programmaticOnly" className="text-sm font-normal">
                Programmatic verification only (skip agentic verification)
              </Label>
            </div>
          </div>

          {/* Filters and Test Selection */}
          <div className="grid grid-cols-3 gap-4">
            {/* Left Column - Filters */}
            <div className="col-span-1 space-y-3">
              <h3 className="text-sm font-semibold">Filters</h3>

              {/* Search */}
              <div>
                <Label>Search</Label>
                <div className="relative">
                  <Search className="absolute top-1/2 left-2 h-4 w-4 -translate-y-1/2 transform text-gray-400" />
                  <Input
                    type="text"
                    value={searchText}
                    onChange={(e) => handleSearchChange(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Escape") {
                        handleSearchChange("");
                      }
                    }}
                    placeholder="Search tests..."
                    className="h-8 pr-8 pl-8"
                  />
                  {searchText && (
                    <button
                      onClick={() => handleSearchChange("")}
                      className="absolute top-1/2 right-2 -translate-y-1/2 transform text-gray-400 hover:text-gray-600"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  )}
                </div>
              </div>

              {/* Filter by Tags */}
              <div>
                <div className="mb-1 flex items-center justify-between">
                  <Label>Filter by Tags</Label>
                  {selectedTagFilters.size > 0 && (
                    <button
                      onClick={() => {
                        setSelectedTagFilters(new Set());
                        // Clear tag filters on server
                        if (onPageChange) {
                          onPageChange(1, undefined, searchText || undefined);
                        }
                      }}
                      className="text-xs text-red-600 hover:text-red-700"
                    >
                      Clear
                    </button>
                  )}
                </div>
                <div className="relative mb-1">
                  <Input
                    type="text"
                    value={tagSearchText}
                    onChange={(e) => setTagSearchText(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Escape") {
                        setTagSearchText("");
                      }
                    }}
                    placeholder="Search tags..."
                    className="h-7 w-full pr-6 text-xs"
                  />
                  {tagSearchText && (
                    <button
                      onClick={() => setTagSearchText("")}
                      className="absolute top-1/2 right-1.5 -translate-y-1/2 transform text-gray-400 hover:text-gray-600"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  )}
                </div>
                <div className="max-h-32 overflow-y-auto rounded-md border bg-white p-2">
                  <div className="flex flex-wrap gap-1">
                    {filteredTags.length === 0 ? (
                      <div className="py-1 text-xs text-gray-500">
                        No tags found
                      </div>
                    ) : (
                      filteredTags.map((tag) => {
                        const isSelected = selectedTagFilters.has(tag);
                        return (
                          <button
                            key={tag}
                            onClick={() => {
                              const newFilters = new Set(selectedTagFilters);
                              if (isSelected) {
                                newFilters.delete(tag);
                              } else {
                                newFilters.add(tag);
                              }
                              setSelectedTagFilters(newFilters);
                              // Apply tag filter server-side (OR mode)
                              if (onPageChange) {
                                const filterArray = Array.from(newFilters);
                                onPageChange(
                                  1,
                                  filterArray.length > 0
                                    ? filterArray
                                    : undefined,
                                  searchText || undefined,
                                );
                              }
                            }}
                            className={`rounded px-2 py-1 text-xs ${
                              isSelected
                                ? "bg-blue-500 text-white"
                                : "bg-gray-100 text-gray-700 hover:bg-gray-200"
                            }`}
                          >
                            {tag}
                          </button>
                        );
                      })
                    )}
                  </div>
                </div>
              </div>

              {/* Three Filters in Grid */}
              <div className="grid grid-cols-1 gap-2">
                <div>
                  <Label htmlFor="supplementaryFilesFilter" className="text-xs">
                    Supplementary Files
                  </Label>
                  <select
                    id="supplementaryFilesFilter"
                    value={supplementaryFilesFilter}
                    onChange={(e) =>
                      setSupplementaryFilesFilter(e.target.value)
                    }
                    className="w-full rounded-md border border-gray-300 px-2 py-1 text-xs"
                  >
                    <option value="all">All tests</option>
                    <option value="with">With files</option>
                    <option value="without">Without files</option>
                  </select>
                </div>

                <div>
                  <Label htmlFor="goldenQueriesFilter" className="text-xs">
                    Golden Queries
                  </Label>
                  <select
                    id="goldenQueriesFilter"
                    value={goldenQueriesFilter}
                    onChange={(e) => setGoldenQueriesFilter(e.target.value)}
                    className="w-full rounded-md border border-gray-300 px-2 py-1 text-xs"
                  >
                    <option value="all">All tests</option>
                    <option value="with">With queries</option>
                    <option value="without">Without queries</option>
                  </select>
                </div>

                <div>
                  <Label htmlFor="goldenDiffsFilter" className="text-xs">
                    Golden Diffs
                  </Label>
                  <select
                    id="goldenDiffsFilter"
                    value={goldenDiffsFilter}
                    onChange={(e) => setGoldenDiffsFilter(e.target.value)}
                    className="w-full rounded-md border border-gray-300 px-2 py-1 text-xs"
                  >
                    <option value="all">All tests</option>
                    <option value="with">With diffs</option>
                    <option value="without">Without diffs</option>
                  </select>
                </div>
              </div>

              {/* Filter Summary */}
              <div className="border-t pt-2 text-xs text-gray-500">
                Showing {filteredTests.length} tests on this page
                {newRun.selectedTests.size > 0 && (
                  <div className="mt-1 font-semibold text-blue-600">
                    ✓ {newRun.selectedTests.size} total selected
                  </div>
                )}
              </div>
            </div>

            {/* Middle Column - Test List */}
            <div className="col-span-2 space-y-2">
              {/* All Selected Tests (Cross-Page) */}
              {newRun.selectedTests.size > 0 && (
                <div className="rounded-lg border bg-blue-50 p-3">
                  <div className="mb-2 flex items-center justify-between">
                    <h4 className="text-xs font-semibold text-blue-900">
                      Selected Tests Across All Pages (
                      {newRun.selectedTests.size})
                    </h4>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() =>
                        setNewRun({ ...newRun, selectedTests: new Set() })
                      }
                      className="h-6 text-xs text-red-600 hover:bg-red-100 hover:text-red-700"
                    >
                      Clear All
                    </Button>
                  </div>
                  <div className="max-h-24 overflow-y-auto">
                    <div className="flex flex-wrap gap-1">
                      {Array.from(newRun.selectedTests).map((testId) => (
                        <span
                          key={testId}
                          className="inline-flex items-center gap-1 rounded bg-blue-100 px-2 py-1 text-xs text-blue-900"
                        >
                          {testId}
                          <button
                            onClick={() => {
                              const newSelected = new Set(newRun.selectedTests);
                              newSelected.delete(testId);
                              const newRunsPerTask = { ...newRun.runsPerTask };
                              const newValsPerTask = { ...newRun.valsPerTask };
                              delete newRunsPerTask[testId];
                              delete newValsPerTask[testId];
                              setNewRun({
                                ...newRun,
                                selectedTests: newSelected,
                                runsPerTask: newRunsPerTask,
                                valsPerTask: newValsPerTask,
                              });
                            }}
                            className="hover:text-red-600"
                          >
                            <X className="h-3 w-3" />
                          </button>
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-semibold">
                    Test Cases (Current Page)
                  </h3>
                  {(() => {
                    const selectedOnPage = filteredTests.filter((t) =>
                      newRun.selectedTests.has(t.task_id),
                    ).length;
                    if (selectedOnPage > 0) {
                      return (
                        <span className="text-xs font-medium text-blue-600">
                          {selectedOnPage}/{filteredTests.length} selected
                        </span>
                      );
                    }
                    return null;
                  })()}
                </div>
                {/* Pagination Controls */}
                {(hasNext || hasPrev) && (
                  <div className="flex items-center gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        if (onPageChange) {
                          const selectedTags = Array.from(selectedTagFilters);
                          onPageChange(
                            currentPage - 1,
                            selectedTags.length > 0 ? selectedTags : undefined,
                            searchText || undefined,
                          );
                        }
                      }}
                      disabled={!hasPrev || testsLoading}
                    >
                      <ChevronLeft className="h-4 w-4" />
                    </Button>
                    <span className="text-xs text-gray-600">
                      Page {currentPage}
                    </span>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        if (onPageChange) {
                          const selectedTags = Array.from(selectedTagFilters);
                          onPageChange(
                            currentPage + 1,
                            selectedTags.length > 0 ? selectedTags : undefined,
                            searchText || undefined,
                          );
                        }
                      }}
                      disabled={!hasNext || testsLoading}
                    >
                      <ChevronRight className="h-4 w-4" />
                    </Button>
                  </div>
                )}
              </div>

              {/* Test Grid */}
              <div
                className="overflow-y-auto rounded-lg border bg-white"
                style={{ height: "calc(90vh - 500px)" }}
              >
                {testsLoading ? (
                  <div className="p-4 text-center text-sm text-gray-500">
                    Loading tests...
                  </div>
                ) : filteredTests.length === 0 ? (
                  <div className="p-4 text-center text-sm text-gray-500">
                    {selectedTagFilters.size > 0 || searchText
                      ? "No tests found matching filters"
                      : "No tests available"}
                  </div>
                ) : (
                  <div className="grid grid-cols-2 gap-2 p-2">
                    {filteredTests.map((test) => (
                      <div
                        key={test.task_id}
                        className="flex items-start rounded border p-2 hover:bg-gray-50"
                      >
                        <label className="flex flex-1 cursor-pointer items-start space-x-2">
                          <input
                            type="checkbox"
                            className="mt-1"
                            checked={newRun.selectedTests.has(test.task_id)}
                            onChange={(e) => {
                              const newSelected = new Set(newRun.selectedTests);
                              const newRunsPerTask = { ...newRun.runsPerTask };
                              const newValsPerTask = { ...newRun.valsPerTask };

                              if (e.target.checked) {
                                newSelected.add(test.task_id);
                                if (newRun.runMode === "longcut") {
                                  if (!(test.task_id in newRunsPerTask)) {
                                    newRunsPerTask[test.task_id] =
                                      newRun.trialsPerTest;
                                  }
                                  if (!(test.task_id in newValsPerTask)) {
                                    newValsPerTask[test.task_id] =
                                      newRun.numVerificationRuns;
                                  }
                                }
                              } else {
                                newSelected.delete(test.task_id);
                                delete newRunsPerTask[test.task_id];
                                delete newValsPerTask[test.task_id];
                              }

                              setNewRun({
                                ...newRun,
                                selectedTests: newSelected,
                                runsPerTask: newRunsPerTask,
                                valsPerTask: newValsPerTask,
                              });
                            }}
                          />
                          <div className="min-w-0 flex-1">
                            <div
                              className="truncate text-xs font-medium"
                              title={test.task_id}
                            >
                              {test.task_id}
                            </div>
                            <div
                              className="mt-1 line-clamp-2 text-xs text-gray-600"
                              title={test.user_query}
                            >
                              {test.user_query}
                            </div>
                            {test.tags && test.tags.length > 0 && (
                              <div className="mt-1 flex flex-wrap gap-1">
                                {test.tags.slice(0, 3).map((tag, idx) => (
                                  <span
                                    key={idx}
                                    className="inline-flex items-center rounded bg-gray-100 px-1.5 py-0.5 text-xs"
                                  >
                                    {tag}
                                  </span>
                                ))}
                                {test.tags.length > 3 && (
                                  <span className="text-xs text-gray-500">
                                    +{test.tags.length - 3}
                                  </span>
                                )}
                              </div>
                            )}
                          </div>
                        </label>
                        <div className="flex gap-1">
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-6 w-6 p-0"
                            onClick={() => exportTest(test.task_id)}
                          >
                            <Download className="h-3 w-3 text-green-500" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-6 w-6 p-0"
                            onClick={() => onEditTest(test)}
                            disabled={loading}
                          >
                            <Edit className="h-3 w-3 text-blue-500" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-6 w-6 p-0"
                            onClick={() => onDeleteTest(test.task_id, false)}
                            disabled={loading}
                          >
                            <Trash2 className="h-3 w-3 text-red-500" />
                          </Button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Selected Tests in Longcut Mode */}
              {newRun.runMode === "longcut" &&
                newRun.selectedTests.size > 0 && (
                  <div className="rounded-lg border bg-white p-2">
                    <div className="mb-2 text-xs font-semibold">
                      Selected Tests - Customize Runs/Vals
                    </div>
                    <div className="max-h-32 space-y-1 overflow-y-auto">
                      {Array.from(newRun.selectedTests).map((testId) => (
                        <div
                          key={testId}
                          className="flex items-center justify-between rounded p-1 text-xs hover:bg-gray-50"
                        >
                          <span className="flex-1 truncate" title={testId}>
                            {testId}
                          </span>
                          <div className="flex items-center gap-1">
                            <input
                              type="number"
                              min="1"
                              max="10"
                              value={
                                newRun.runsPerTask?.[testId] ??
                                newRun.trialsPerTest
                              }
                              onChange={(e) => {
                                const value = Math.max(
                                  1,
                                  Math.min(10, parseInt(e.target.value) || 1),
                                );
                                setNewRun({
                                  ...newRun,
                                  runsPerTask: {
                                    ...newRun.runsPerTask,
                                    [testId]: value,
                                  },
                                });
                              }}
                              className="h-5 w-10 rounded border px-0.5 text-center text-xs"
                            />
                            <span className="text-gray-500">×</span>
                            <input
                              type="number"
                              min="0"
                              max="10"
                              value={
                                newRun.valsPerTask?.[testId] ??
                                newRun.numVerificationRuns
                              }
                              onChange={(e) => {
                                const value = Math.max(
                                  0,
                                  Math.min(10, parseInt(e.target.value) || 0),
                                );
                                setNewRun({
                                  ...newRun,
                                  valsPerTask: {
                                    ...newRun.valsPerTask,
                                    [testId]: value,
                                  },
                                });
                              }}
                              className="h-5 w-10 rounded border px-0.5 text-center text-xs"
                              disabled={newRun.programmaticOnly}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
            </div>
          </div>
        </div>

        {/* Footer Actions */}
        <div className="flex items-center justify-between border-t pt-4">
          <div className="flex flex-wrap gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                const newSelected = new Set(newRun.selectedTests);
                filteredTests.forEach((t) => newSelected.add(t.task_id));
                setNewRun({ ...newRun, selectedTests: newSelected });
              }}
            >
              Select Page ({filteredTests.length})
            </Button>
            {newRun.selectedTests.size > 0 && (
              <>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    const newSelected = new Set(newRun.selectedTests);
                    filteredTests.forEach((t) => newSelected.delete(t.task_id));
                    setNewRun({ ...newRun, selectedTests: newSelected });
                  }}
                >
                  Deselect Page
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() =>
                    setNewRun({ ...newRun, selectedTests: new Set() })
                  }
                  className="border-red-300 text-red-600"
                >
                  Clear All ({newRun.selectedTests.size})
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={handleGenerateGoldenDiffs}
                  disabled={isGeneratingDiffs || loading}
                  className="border-blue-300 text-blue-600"
                >
                  {isGeneratingDiffs ? (
                    <RefreshCw className="mr-2 h-4 w-4 animate-spin" />
                  ) : (
                    <FileSearch className="mr-2 h-4 w-4" />
                  )}
                  Golden Diffs
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={handleDeleteSelected}
                  disabled={isDeleting || loading}
                  className="border-red-300 text-red-600"
                >
                  {isDeleting ? (
                    <RefreshCw className="mr-2 h-4 w-4 animate-spin" />
                  ) : (
                    <Trash2 className="mr-2 h-4 w-4" />
                  )}
                  Delete
                </Button>
                <div className="flex items-center gap-2">
                  <Input
                    value={bulkTagInput}
                    onChange={(e) => {
                      const value = e.target.value;
                      const validTag = value.toLowerCase().replace(/\s+/g, "");
                      if (value !== validTag) {
                        setBulkTagError(
                          "Tags must be lowercase with no spaces",
                        );
                      } else {
                        setBulkTagError("");
                      }
                      setBulkTagInput(value);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        handleAddTagToSelected();
                      }
                    }}
                    placeholder="Add tag"
                    className={`h-8 w-32 ${bulkTagError ? "border-red-500" : ""}`}
                    disabled={isAddingTags || loading}
                  />
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={handleAddTagToSelected}
                    disabled={
                      isAddingTags || loading || !bulkTagInput || !!bulkTagError
                    }
                    className="border-purple-300 text-purple-600"
                  >
                    {isAddingTags ? (
                      <RefreshCw className="mr-2 h-4 w-4 animate-spin" />
                    ) : (
                      <Tag className="mr-2 h-4 w-4" />
                    )}
                    Tag
                  </Button>
                </div>
              </>
            )}
            {selectedTagFilters.size > 0 && filteredTests.length > 0 && (
              <>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    const url = `${MODAL_API_BASE_URL}/export-tests-by-tags`;
                    const form = document.createElement("form");
                    form.method = "POST";
                    form.action = url;
                    form.target = "_blank";
                    Array.from(selectedTagFilters).forEach((tag) => {
                      const input = document.createElement("input");
                      input.name = "tags";
                      input.value = tag;
                      form.appendChild(input);
                    });
                    document.body.appendChild(form);
                    form.submit();
                    document.body.removeChild(form);
                  }}
                  className="border-green-300 text-green-600"
                >
                  <Download className="mr-2 h-4 w-4" />
                  Export by Tags
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={handleDeleteByTag}
                  disabled={isDeleting || loading}
                  className="border-red-300 text-red-600"
                >
                  {isDeleting ? (
                    <RefreshCw className="mr-2 h-4 w-4 animate-spin" />
                  ) : (
                    <Trash2 className="mr-2 h-4 w-4" />
                  )}
                  Delete by Tags
                </Button>
              </>
            )}
          </div>

          <div className="flex items-center gap-2">
            {newRun.selectedTests.size > 0 && (
              <div className="text-xs whitespace-nowrap text-gray-500">
                {(() => {
                  let totalRuns = 0;
                  let totalVals = 0;

                  if (newRun.runMode === "shortcut") {
                    const numTests = newRun.selectedTests.size;
                    totalRuns = numTests * newRun.trialsPerTest;
                    totalVals = totalRuns * newRun.numVerificationRuns;
                  } else {
                    Array.from(newRun.selectedTests).forEach((testId) => {
                      const runs =
                        newRun.runsPerTask?.[testId] ?? newRun.trialsPerTest;
                      const vals =
                        newRun.valsPerTask?.[testId] ??
                        newRun.numVerificationRuns;
                      totalRuns += runs;
                      totalVals += runs * vals;
                    });
                  }

                  return `${totalRuns} runs, ${totalVals} vals`;
                })()}
              </div>
            )}
            <Button variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button
              onClick={handleStartRun}
              disabled={
                loading || !!urlError || newRun.selectedTests.size === 0
              }
            >
              {loading ? (
                <RefreshCw className="mr-2 h-4 w-4 animate-spin" />
              ) : (
                <Play className="mr-2 h-4 w-4" />
              )}
              Start Benchmark ({newRun.selectedTests.size})
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
