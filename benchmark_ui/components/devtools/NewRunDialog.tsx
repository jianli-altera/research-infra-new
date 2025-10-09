'use client';

import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { AGENT_NAMES } from '@/lib/constants/agent-names';
import { MODEL_NAMES } from '@/lib/constants/models';
import { Download, Edit, FileSearch, Play, RefreshCw, Search, Tag, Trash2, X } from 'lucide-react';
import { useState } from 'react';
import type { TestCase } from './benchmark-types';
import { MODAL_API_BASE_URL } from './benchmark-types';

interface NewRunDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  availableTests: TestCase[];
  testsLoading: boolean;
  onLongcutTest: (
    tasks: Record<string, number>,
    vals: Record<string, number>,
    taskType: 'name' | 'tag',
    prLink: string,
    programmaticOnly?: boolean
  ) => Promise<void>;
  onStartRun: (
    tests: Record<string, number>,
    targetUrl: string,
    prLink: string,
    model: string,
    numVerificationRuns: number,
    programmaticOnly?: boolean,
    agentMode?: string
  ) => Promise<void>;
  onEditTest: (test: TestCase) => void;
  onDeleteTest: (taskId: string, silent?: boolean) => void | Promise<void>;
  onRefreshTests?: () => void; // Add this prop
  loading?: boolean;
}

interface NewRunForm {
  targetUrl: string;
  prLink: string;
  selectedTests: Set<string>; // Just track which tests are selected
  selectedModel: string;
  selectedAgentMode: string; // Agent mode for benchmark testing
  numVerificationRuns: number; // Default number of verifications per trial
  trialsPerTest: number; // Default number of trials per test
  programmaticOnly: boolean; // If true, run only programmatic verification
  runsPerTask?: { [key: string]: number }; // Optional runs per specific task
  valsPerTask?: { [key: string]: number }; // Optional validations per specific task
}

// Helper function to validate URL
const isValidUrl = (urlString: string): boolean => {
  const trimmed = urlString.trim();
  if (!trimmed) return false;

  if (!trimmed.startsWith('http://') && !trimmed.startsWith('https://')) {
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
  window.open(url, '_blank');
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
  loading = false
}: NewRunDialogProps) {
  const [newRun, setNewRun] = useState<NewRunForm>({
    targetUrl: 'https://staging.tryshortcut.ai',
    prLink: '',
    selectedTests: new Set<string>(),
    selectedModel: MODEL_NAMES.SONNET45, // Default to Sonnet 4.5
    selectedAgentMode: AGENT_NAMES.MEDIUM_ACTION, // what we use for power mode
    numVerificationRuns: 1, // Default to 1 verification per trial
    trialsPerTest: 1, // Default to 1 trial per test
    programmaticOnly: true, // Default to programmatic only
    runsPerTask: {},
    valsPerTask: {}
  });

  const [urlError, setUrlError] = useState('');
  const [selectedTagFilters, setSelectedTagFilters] = useState<Set<string>>(new Set());
  const [tagFilterMode, setTagFilterMode] = useState<'AND' | 'OR'>('OR'); // AND = all tags must match, OR = any tag matches
  const [tagSearchText, setTagSearchText] = useState(''); // Search text for filtering available tags
  const [supplementaryFilesFilter, setSupplementaryFilesFilter] = useState<string>('all');
  const [goldenQueriesFilter, setGoldenQueriesFilter] = useState<string>('all');
  const [goldenDiffsFilter, setGoldenDiffsFilter] = useState<string>('all');
  const [isDeleting, setIsDeleting] = useState(false); // Add state for deletion loading
  const [isGeneratingDiffs, setIsGeneratingDiffs] = useState(false); // Add state for golden diff generation
  const [bulkTagInput, setBulkTagInput] = useState('');
  const [bulkTagError, setBulkTagError] = useState('');
  const [isAddingTags, setIsAddingTags] = useState(false); // Add state for bulk tagging
  const [activeTab, setActiveTab] = useState('shortcut'); // Track active tab
  const [longcutSearchText, setLongcutSearchText] = useState(''); // Search for longcut tests

  // Extract all unique tags from available tests
  const allTags = Array.from(
    new Set(availableTests.flatMap((test) => test.tags || []).filter(Boolean))
  ).sort();

  // Filter tags based on search text
  const filteredTags = tagSearchText
    ? allTags.filter((tag) => tag.toLowerCase().includes(tagSearchText.toLowerCase()))
    : allTags;

  // Filter tests based on tag, supplementary files, and golden queries
  const filteredTests = availableTests.filter((test) => {
    // Search filter (only for longcut tab)
    if (activeTab === 'longcut' && longcutSearchText) {
      const searchLower = longcutSearchText.toLowerCase();
      const matchesTaskId = test.task_id.toLowerCase().includes(searchLower);
      const matchesTags = test.tags?.some((tag) => tag.toLowerCase().includes(searchLower));
      const matchesQuery = test.user_query?.toLowerCase().includes(searchLower);

      if (!matchesTaskId && !matchesTags && !matchesQuery) {
        return false;
      }
    }

    // Multi-tag filter with AND/OR mode
    if (selectedTagFilters.size > 0) {
      const testTags = test.tags || [];
      if (tagFilterMode === 'AND') {
        // ALL selected tags must be present in the test
        const hasAllTags = Array.from(selectedTagFilters).every((tag) => testTags.includes(tag));
        if (!hasAllTags) return false;
      } else {
        // ANY selected tag must be present in the test (OR mode)
        const hasAnyTag = Array.from(selectedTagFilters).some((tag) => testTags.includes(tag));
        if (!hasAnyTag) return false;
      }
    }

    // Supplementary files filter
    if (
      supplementaryFilesFilter === 'with' &&
      (!test.supplementary_files || test.supplementary_files.length === 0)
    ) {
      return false;
    }
    if (
      supplementaryFilesFilter === 'without' &&
      test.supplementary_files &&
      test.supplementary_files.length > 0
    ) {
      return false;
    }

    // Golden queries filter
    if (goldenQueriesFilter === 'with' && !test.golden_query) {
      return false;
    }
    if (goldenQueriesFilter === 'without' && test.golden_query) {
      return false;
    }

    // Golden diffs filter
    if (goldenDiffsFilter === 'with' && !test.golden_diff) {
      return false;
    }
    if (goldenDiffsFilter === 'without' && test.golden_diff) {
      return false;
    }

    return true;
  });

  const handleStartRun = async () => {
    if (newRun.selectedTests.size === 0) {
      alert('Please select at least one test case');
      return;
    }

    if (!isValidUrl(newRun.targetUrl)) {
      alert('Please enter a valid URL starting with http:// or https://');
      return;
    }

    // Convert Set to Record with trials count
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
      newRun.selectedAgentMode
    );

    // Reset form
    resetForm();
  };

  const resetForm = () => {
    setNewRun({
      targetUrl: 'https://staging.tryshortcut.ai',
      prLink: '',
      selectedTests: new Set<string>(),
      selectedModel: MODEL_NAMES.OPUS41,
      selectedAgentMode: AGENT_NAMES.MEDIUM_ACTION, // what we use for power mode
      numVerificationRuns: 1,
      trialsPerTest: 1,
      programmaticOnly: true,
      runsPerTask: {},
      valsPerTask: {}
    });
    setSelectedTagFilters(new Set());
    setTagFilterMode('OR');
    setTagSearchText('');
    setSupplementaryFilesFilter('all');
    setGoldenQueriesFilter('all');
    setBulkTagInput('');
    setBulkTagError('');
    setLongcutSearchText(''); // Clear search text
    setActiveTab('shortcut'); // Reset to default tab
    onOpenChange(false);
  };

  const handleLongcutRun = async () => {
    if (newRun.selectedTests.size === 0) {
      alert('Please select at least one test case');
      return;
    }

    const tasks = Array.from(newRun.selectedTests.values()).reduce(
      (acc, testId) => {
        acc[testId] = newRun.runsPerTask?.[testId] ?? newRun.trialsPerTest;
        return acc;
      },
      {} as Record<string, number>
    );

    const vals = Array.from(newRun.selectedTests.values()).reduce(
      (acc, testId) => {
        acc[testId] = newRun.valsPerTask?.[testId] ?? newRun.numVerificationRuns;
        return acc;
      },
      {} as Record<string, number>
    );

    await onLongcutTest(tasks, vals, 'name', newRun.prLink, newRun.programmaticOnly);

    resetForm();
  };

  // Add function to handle bulk delete by selected tags
  const handleDeleteByTag = async () => {
    if (selectedTagFilters.size === 0) return;

    // Filter tests based on AND/OR mode
    const testsWithTags = availableTests.filter((test) => {
      const testTags = test.tags || [];
      if (tagFilterMode === 'AND') {
        return Array.from(selectedTagFilters).every((tag) => testTags.includes(tag));
      } else {
        return Array.from(selectedTagFilters).some((tag) => testTags.includes(tag));
      }
    });
    const testCount = testsWithTags.length;

    if (testCount === 0) return;

    const tagsStr = Array.from(selectedTagFilters).join(', ');
    const confirmMessage = `Are you sure you want to delete ALL ${testCount} test(s) matching tags (${tagFilterMode}): "${tagsStr}"?\n\nThis will delete:\n${testsWithTags
      .slice(0, 5)
      .map((t) => `• ${t.task_id}`)
      .join(
        '\n'
      )}${testCount > 5 ? `\n... and ${testCount - 5} more` : ''}\n\nThis action cannot be undone.`;

    if (!confirm(confirmMessage)) {
      return;
    }

    setIsDeleting(true);

    try {
      const formData = new FormData();
      Array.from(selectedTagFilters).forEach((tag) => {
        formData.append('tags', tag);
      });
      formData.append('require_all', tagFilterMode === 'AND' ? 'true' : 'false');

      const response = await fetch(`${MODAL_API_BASE_URL}/delete-tests-by-tags`, {
        method: 'DELETE',
        body: formData
      });

      const data = await response.json();

      if (response.ok) {
        alert(
          `Successfully deleted ${data.deleted_count} test(s) with tags (${tagFilterMode}): "${tagsStr}"`
        );

        // Clear tag filters since we deleted all tests with these tags
        setSelectedTagFilters(new Set());

        // Clear selected tests if any were deleted
        const deletedIds = new Set(data.deleted_tests.map((t: any) => t.task_id));
        const newSelected = new Set(
          Array.from(newRun.selectedTests).filter((id) => !deletedIds.has(id))
        );
        setNewRun({ ...newRun, selectedTests: newSelected });

        // Refresh the test list
        if (onRefreshTests) {
          onRefreshTests();
        }
      } else {
        throw new Error(data.error || 'Failed to delete tests');
      }
    } catch (error) {
      console.error('Error deleting tests by tag:', error);
      alert('Failed to delete tests: ' + (error instanceof Error ? error.message : String(error)));
    } finally {
      setIsDeleting(false);
    }
  };

  // Add function to handle generating golden diffs for selected tests
  const handleGenerateGoldenDiffs = async () => {
    if (newRun.selectedTests.size === 0) return;

    const selectedTestsArray = Array.from(newRun.selectedTests);
    const testCount = selectedTestsArray.length;

    const confirmMessage = `Generate golden diffs for ${testCount} selected test(s)?\n\nThis will compare initial and reference files for:\n${selectedTestsArray
      .slice(0, 5)
      .join('\n• ')}${testCount > 5 ? `\n... and ${testCount - 5} more` : ''}`;

    if (!confirm(confirmMessage)) {
      return;
    }

    setIsGeneratingDiffs(true);

    try {
      const formData = new FormData();
      selectedTestsArray.forEach((testId) => {
        formData.append('test_ids', testId);
      });

      // Create AbortController with 15-minute timeout for golden diff generation
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 900000); // 15 minutes

      const response = await fetch(`${MODAL_API_BASE_URL}/regenerate-golden-diffs`, {
        method: 'POST',
        body: formData,
        signal: controller.signal
      });

      clearTimeout(timeoutId);

      const data = await response.json();

      if (response.ok) {
        const message = `Golden Diff Generation Results:\n\n✅ Updated: ${data.updated.length} tests\n❌ Failed: ${data.failed.length} tests\n⏭️ Skipped: ${data.skipped.length} tests\n\nTotal processed: ${data.total_processed}`;

        alert(message);

        // Refresh the test list to show updated golden diffs
        if (onRefreshTests) {
          onRefreshTests();
        }
      } else {
        throw new Error(data.error || 'Failed to generate golden diffs');
      }
    } catch (error) {
      console.error('Error generating golden diffs:', error);
      if (error instanceof Error && error.name === 'AbortError') {
        alert(
          'Request timed out after 15 minutes. The golden diff generation may still be processing.'
        );
      } else {
        alert(
          'Failed to generate golden diffs: ' +
            (error instanceof Error ? error.message : String(error))
        );
      }
    } finally {
      setIsGeneratingDiffs(false);
    }
  };

  // Add function to handle deleting selected tests
  const handleDeleteSelected = async () => {
    if (newRun.selectedTests.size === 0) return;

    const selectedTestsArray = Array.from(newRun.selectedTests);
    const testCount = selectedTestsArray.length;

    const confirmMessage = `Are you sure you want to delete ${testCount} selected test(s)?\n\nThis will delete:\n${selectedTestsArray
      .slice(0, 5)
      .join(
        '\n• '
      )}${testCount > 5 ? `\n... and ${testCount - 5} more` : ''}\n\nThis action cannot be undone.`;

    if (!confirm(confirmMessage)) {
      return;
    }

    setIsDeleting(true);

    try {
      // Delete tests one by one (could be optimized with a batch endpoint if available)
      let successCount = 0;
      const failedTests = [];

      for (const testId of selectedTestsArray) {
        try {
          await onDeleteTest(testId, true); // Pass true for silent mode
          successCount++;
        } catch (error) {
          console.error(`Failed to delete test ${testId}:`, error);
          failedTests.push(testId);
        }
      }

      if (successCount > 0) {
        // Clear selected tests after successful deletion
        setNewRun({ ...newRun, selectedTests: new Set() });

        if (failedTests.length > 0) {
          alert(
            `Successfully deleted ${successCount} test(s).\nFailed to delete: ${failedTests.join(', ')}`
          );
        } else {
          alert(`Successfully deleted ${successCount} test(s)`);
        }

        // Refresh the test list
        if (onRefreshTests) {
          onRefreshTests();
        }
      } else {
        throw new Error('Failed to delete any tests');
      }
    } catch (error) {
      console.error('Error deleting selected tests:', error);
      alert('Failed to delete tests: ' + (error instanceof Error ? error.message : String(error)));
    } finally {
      setIsDeleting(false);
    }
  };

  // Add function to handle adding tags to selected tests
  const handleAddTagToSelected = async () => {
    if (newRun.selectedTests.size === 0) return;

    // Validate tag format (same as EditTestDialog)
    const cleanedTag = bulkTagInput.toLowerCase().replace(/\s+/g, '');
    if (!cleanedTag) {
      setBulkTagError('Tag cannot be empty');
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
      // Add tag to each selected test using individual API calls
      for (const testId of selectedTestsArray) {
        try {
          const test = availableTests.find((t) => t.task_id === testId);
          if (!test) continue;

          // Get current tags and add the new one if not already present
          const currentTags = test.tags || [];
          if (currentTags.includes(cleanedTag)) {
            continue; // Skip if tag already exists
          }

          const updatedTags = [...currentTags, cleanedTag];

          // Create FormData with updated tags
          const formData = new FormData();
          formData.append('user_query', test.user_query);
          formData.append('golden_query', test.golden_query || '');

          // Add all tags to form data
          updatedTags.forEach((tag) => {
            formData.append('tags', tag);
          });

          const response = await fetch(`${MODAL_API_BASE_URL}/update-test/${testId}`, {
            method: 'PUT',
            body: formData
          });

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
        // Clear tag input after successful operation
        setBulkTagInput('');
        setBulkTagError('');

        if (failedTests.length > 0) {
          alert(
            `Successfully added tag "${cleanedTag}" to ${successCount} test(s).\nFailed to update: ${failedTests.join(', ')}`
          );
        } else {
          alert(`Successfully added tag "${cleanedTag}" to ${successCount} test(s)`);
        }

        // Refresh the test list to show updated tags
        if (onRefreshTests) {
          onRefreshTests();
        }
      } else {
        throw new Error('Failed to add tag to any tests');
      }
    } catch (error) {
      console.error('Error adding tags to selected tests:', error);
      alert('Failed to add tags: ' + (error instanceof Error ? error.message : String(error)));
    } finally {
      setIsAddingTags(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh]" style={{ maxWidth: '1200px', width: '100%' }}>
        <DialogHeader>
          <DialogTitle>Start New Benchmark Run</DialogTitle>
        </DialogHeader>

        <Tabs
          value={activeTab}
          onValueChange={(value) => {
            setActiveTab(value);
            // Clear search when switching to shortcut tab
            if (value === 'shortcut') {
              setLongcutSearchText('');
            }
          }}
          className="w-full"
        >
          <TabsList className="grid w-full grid-cols-2">
            <TabsTrigger value="shortcut">Shortcut</TabsTrigger>
            <TabsTrigger value="longcut">Longcut</TabsTrigger>
          </TabsList>

          <TabsContent
            value="shortcut"
            className="space-y-4 py-4 overflow-y-auto overflow-x-visible"
            style={{ maxHeight: 'calc(90vh - 250px)' }}
          >
            <div className="flex gap-2">
              <div className="flex-1">
                <Label htmlFor="targetUrl">Target URL</Label>
                <Input
                  id="targetUrl"
                  value={newRun.targetUrl}
                  onChange={(e) => {
                    const value = e.target.value;
                    setNewRun({ ...newRun, targetUrl: value });

                    // Validate URL
                    if (value && !isValidUrl(value)) {
                      setUrlError('Please enter a valid URL');
                    } else {
                      setUrlError('');
                    }
                  }}
                  placeholder="https://staging.tryshortcut.ai"
                  className={urlError ? 'border-red-500' : ''}
                />
                {urlError && <p className="text-xs text-red-500 mt-1">{urlError}</p>}
              </div>

              <div className="flex-1">
                <Label htmlFor="prLink">PR Link (optional)</Label>
                <Input
                  id="prLink"
                  value={newRun.prLink}
                  onChange={(e) => setNewRun({ ...newRun, prLink: e.target.value })}
                  placeholder="https://github.com/lyfegame/shortcut/pull/123"
                />
              </div>
            </div>

            {/* Model Selection, Agent Mode, Trials, and Verification Runs */}
            <div className="flex gap-4">
              <div className="flex-1">
                <Label htmlFor="model">AI Model</Label>
                <select
                  id="model"
                  value={newRun.selectedModel}
                  onChange={(e) => setNewRun({ ...newRun, selectedModel: e.target.value })}
                  className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  {Object.entries(MODEL_NAMES).map(([_key, value]) => (
                    <option key={value} value={value}>
                      {value}
                    </option>
                  ))}
                </select>
                <p className="text-xs text-gray-500 mt-1">
                  Select the AI model for this benchmark run
                </p>
              </div>

              <div className="flex-1">
                <Label htmlFor="agentMode">Agent Mode</Label>
                <select
                  id="agentMode"
                  value={newRun.selectedAgentMode}
                  onChange={(e) => setNewRun({ ...newRun, selectedAgentMode: e.target.value })}
                  className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  {Object.entries(AGENT_NAMES).map(([key, value]) => (
                    <option key={key} value={value}>
                      {value}
                    </option>
                  ))}
                </select>
                <p className="text-xs text-gray-500 mt-1">
                  Select the agent mode for this benchmark run
                </p>
              </div>

              <div className="w-32">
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
                  className="w-full"
                />
                <p className="text-xs text-gray-500 mt-1">Times to run each test</p>
              </div>

              <div className="w-48">
                <Label htmlFor="numVerifications">Verifications per Trial</Label>
                <Input
                  id="numVerifications"
                  type="number"
                  min="1"
                  max="10"
                  value={newRun.numVerificationRuns}
                  onChange={(e) => {
                    const value = parseInt(e.target.value) || 1;
                    const clampedValue = Math.min(10, Math.max(1, value));
                    setNewRun({ ...newRun, numVerificationRuns: clampedValue });
                  }}
                  className="w-full"
                  disabled={newRun.programmaticOnly}
                />
                <p className="text-xs text-gray-500 mt-1">Verification runs per trial</p>
              </div>
            </div>

            {/* Programmatic Only Checkbox */}
            <div className="flex items-center space-x-2 mt-4">
              <input
                type="checkbox"
                id="programmaticOnly"
                checked={newRun.programmaticOnly}
                onChange={(e) => {
                  setNewRun({ ...newRun, programmaticOnly: e.target.checked });
                }}
                className="h-4 w-4 rounded border-gray-300"
              />
              <Label htmlFor="programmaticOnly" className="text-sm font-normal">
                Programmatic verification only (skip agentic verification)
              </Label>
            </div>

            {/* Filters and Selected Tests - Side by Side */}
            <div className="flex gap-4">
              {/* Left Column - All Filters */}
              <div className="w-1/2 flex flex-col gap-3">
                {/* Filter by Tags */}
                <div>
                  <div className="flex items-center justify-between mb-1">
                    <Label>Filter by Tags</Label>
                    {selectedTagFilters.size > 0 && (
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => setTagFilterMode(tagFilterMode === 'AND' ? 'OR' : 'AND')}
                          className="text-xs px-2 py-0.5 rounded border border-gray-300 hover:bg-gray-100"
                          title="Toggle between AND/OR mode"
                        >
                          {tagFilterMode}
                        </button>
                        <button
                          onClick={() => setSelectedTagFilters(new Set())}
                          className="text-xs text-red-600 hover:text-red-700"
                        >
                          Clear
                        </button>
                      </div>
                    )}
                  </div>
                  {/* Tag search bar */}
                  <div className="relative mb-1">
                    <Input
                      type="text"
                      value={tagSearchText}
                      onChange={(e) => setTagSearchText(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Escape') {
                          setTagSearchText('');
                        }
                      }}
                      placeholder="Search tags..."
                      className="w-full h-7 text-xs pr-6"
                    />
                    {tagSearchText && (
                      <button
                        onClick={() => setTagSearchText('')}
                        className="absolute right-1.5 top-1/2 transform -translate-y-1/2 text-gray-400 hover:text-gray-600"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    )}
                  </div>
                  <div className="border rounded-md p-2 max-h-20 overflow-y-auto">
                    <div className="flex flex-wrap gap-1">
                      {filteredTags.length === 0 ? (
                        <div className="text-xs text-gray-500 py-1">No tags found</div>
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
                              }}
                              className={`text-xs px-2 py-1 rounded ${
                                isSelected
                                  ? 'bg-blue-500 text-white'
                                  : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
                              }`}
                            >
                              {tag} ({availableTests.filter((t) => t.tags?.includes(tag)).length})
                            </button>
                          );
                        })
                      )}
                    </div>
                  </div>
                </div>

                {/* Three dropdowns in same row */}
                <div className="grid grid-cols-3 gap-2">
                  {/* Supplementary Files Filter */}
                  <div>
                    <Label htmlFor="supplementaryFilesFilter" className="text-xs">Supplementary Files</Label>
                    <select
                      id="supplementaryFilesFilter"
                      value={supplementaryFilesFilter}
                      onChange={(e) => setSupplementaryFilesFilter(e.target.value)}
                      className="w-full rounded-md border border-gray-300 px-2 py-1 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500"
                    >
                      <option value="all">All tests</option>
                      <option value="with">
                        With files (
                        {
                          availableTests.filter(
                            (t) => t.supplementary_files && t.supplementary_files.length > 0
                          ).length
                        }{' '}
                        tests)
                      </option>
                      <option value="without">
                        Without files (
                        {
                          availableTests.filter(
                            (t) => !t.supplementary_files || t.supplementary_files.length === 0
                          ).length
                        }{' '}
                        tests)
                      </option>
                    </select>
                  </div>

                  {/* Golden Queries Filter */}
                  <div>
                    <Label htmlFor="goldenQueriesFilter" className="text-xs">Golden Queries</Label>
                    <select
                      id="goldenQueriesFilter"
                      value={goldenQueriesFilter}
                      onChange={(e) => setGoldenQueriesFilter(e.target.value)}
                      className="w-full rounded-md border border-gray-300 px-2 py-1 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500"
                    >
                      <option value="all">All tests</option>
                      <option value="with">
                        With queries ({availableTests.filter((t) => t.golden_query).length} tests)
                      </option>
                      <option value="without">
                        Without queries ({availableTests.filter((t) => !t.golden_query).length} tests)
                      </option>
                    </select>
                  </div>

                  {/* Golden Diffs Filter */}
                  <div>
                    <Label htmlFor="goldenDiffsFilter" className="text-xs">Golden Diffs</Label>
                    <select
                      id="goldenDiffsFilter"
                      value={goldenDiffsFilter}
                      onChange={(e) => setGoldenDiffsFilter(e.target.value)}
                      className="w-full rounded-md border border-gray-300 px-2 py-1 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500"
                    >
                      <option value="all">All tests</option>
                      <option value="with">
                        With diffs ({availableTests.filter((t) => t.golden_diff).length} tests)
                      </option>
                      <option value="without">
                        Without diffs ({availableTests.filter((t) => !t.golden_diff).length} tests)
                      </option>
                    </select>
                  </div>
                </div>
              </div>

              {/* Right Column - Selected Test Cases */}
              <div className="w-1/2">
                <div className="text-sm font-medium mb-2">
                  Selected Test Cases {newRun.selectedTests.size > 0 && `(${newRun.selectedTests.size})`}
                </div>
                <div className="border rounded bg-white" style={{ overflowY: 'auto', height: '140px' }}>
                  {newRun.selectedTests.size > 0 ? (
                    <div className="flex flex-col">
                      {Array.from(newRun.selectedTests).map((testId, index) => (
                        <div key={testId} className="border-b border-gray-200">
                          <div className="px-2 py-1.5 flex items-center justify-between hover:bg-gray-50">
                            {/* Remove button */}
                            <button
                              onClick={() => {
                                const newSelected = new Set(newRun.selectedTests);
                                newSelected.delete(testId);
                                setNewRun({
                                  ...newRun,
                                  selectedTests: newSelected
                                });
                              }}
                              className="ml-1 mr-2 text-gray-400 hover:text-red-500 transition-colors cursor-pointer"
                              title={`Remove ${testId}`}
                            >
                              <X className="w-4 h-4" />
                            </button>
                            <span
                              className="text-xs text-gray-700 truncate flex-1 mr-2"
                              title={testId}
                            >
                              {testId}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="text-sm text-gray-500 py-4 text-center h-full flex items-center justify-center">
                      No tests selected
                    </div>
                  )}
                </div>
                
                {/* Filter Summary - right under selected test cases */}
                <div className="text-xs text-gray-500 mt-2">
                  {(() => {
                    const filters = [];
                    if (selectedTagFilters.size > 0) {
                      const tagsList = Array.from(selectedTagFilters).join(', ');
                      filters.push(`tags (${tagFilterMode}): ${tagsList}`);
                    }
                    if (supplementaryFilesFilter !== 'all')
                      filters.push(`${supplementaryFilesFilter} supplementary files`);
                    if (goldenQueriesFilter !== 'all')
                      filters.push(`${goldenQueriesFilter} golden queries`);
                    if (goldenDiffsFilter !== 'all') filters.push(`${goldenDiffsFilter} golden diffs`);

                    if (filters.length === 0) {
                      return `Showing all ${availableTests.length} tests`;
                    } else {
                      return `Showing ${filteredTests.length} tests with ${filters.join(', ')}`;
                    }
                  })()}
                  {newRun.selectedTests.size > 0 && ` • ${newRun.selectedTests.size} selected`}
                </div>
              </div>
            </div>



            <div>
              <Label>Test Cases</Label>
              {testsLoading ? (
                <div className="text-sm text-gray-500">Loading tests...</div>
              ) : filteredTests.length === 0 ? (
                <div className="text-sm text-gray-500 py-4 text-center">
                  {selectedTagFilters.size > 0
                    ? `No tests found with selected tags`
                    : 'No tests available'}
                </div>
              ) : (
                <>
                  <div className="grid grid-cols-2 gap-3 mt-2">
                    {filteredTests.map((test) => (
                      <div
                        key={test.task_id}
                        className="border rounded p-3 hover:bg-gray-50 flex items-start"
                      >
                        <label className="flex items-start space-x-2 cursor-pointer flex-1">
                          <input
                            type="checkbox"
                            className="mt-1"
                            checked={newRun.selectedTests.has(test.task_id)}
                            onChange={(e) => {
                              const newSelected = new Set(newRun.selectedTests);
                              if (e.target.checked) {
                                newSelected.add(test.task_id);
                              } else {
                                newSelected.delete(test.task_id);
                              }
                              setNewRun({
                                ...newRun,
                                selectedTests: newSelected
                              });
                            }}
                          />
                          <div className="flex-1">
                            <div className="font-medium text-sm">{test.task_id}</div>

                            {/* User Query */}
                            <div className="text-xs text-gray-600 mt-1" title={test.user_query}>
                              <span className="font-medium">Query:</span>{' '}
                              {test.user_query.length > 100
                                ? test.user_query.substring(0, 100) + '...'
                                : test.user_query}
                            </div>

                            {/* Initial File */}
                            {test.initial_file && (
                              <div className="text-xs text-gray-500 mt-1">
                                <span className="font-medium">Initial:</span>{' '}
                                <a
                                  href={`${MODAL_API_BASE_URL}/files/${test.initial_file}`}
                                  className="text-blue-600 hover:underline"
                                  target="_blank"
                                  rel="noopener noreferrer"
                                >
                                  {test.initial_file.split('/').pop()}
                                </a>
                              </div>
                            )}

                            {/* Supplementary Files */}
                            {test.supplementary_files && test.supplementary_files.length > 0 && (
                              <div className="text-xs text-gray-500 mt-1">
                                <span className="font-medium">Files:</span>{' '}
                                {test.supplementary_files.map((file, idx) => (
                                  <span key={idx}>
                                    <a
                                      href={`${MODAL_API_BASE_URL}/files/${file}`}
                                      className="text-blue-600 hover:underline"
                                      target="_blank"
                                      rel="noopener noreferrer"
                                    >
                                      {file.split('/').pop()}
                                    </a>
                                    {idx < test.supplementary_files!.length - 1 && ', '}
                                  </span>
                                ))}
                              </div>
                            )}

                            {/* Golden File */}
                            {test.reference_file && (
                              <div className="text-xs text-amber-600 mt-1">
                                <span className="font-medium">Golden:</span>{' '}
                                <a
                                  href={`${MODAL_API_BASE_URL}/files/${test.reference_file}`}
                                  className="text-amber-600 hover:underline"
                                  target="_blank"
                                  rel="noopener noreferrer"
                                >
                                  ✨ {test.reference_file.split('/').pop()}
                                </a>
                              </div>
                            )}

                            {/* Golden Query */}
                            {test.golden_query && (
                              <div
                                className="text-xs text-amber-600 mt-1"
                                title={test.golden_query}
                              >
                                <span className="font-medium">Golden Query:</span>{' '}
                                {test.golden_query.length > 80
                                  ? test.golden_query.substring(0, 80) + '...'
                                  : test.golden_query}
                              </div>
                            )}

                            {/* Golden Diff */}
                            {test.golden_diff && (
                              <div className="text-xs text-blue-600 mt-1" title={test.golden_diff}>
                                <span className="font-medium">Expected:</span>{' '}
                                {test.golden_diff.length > 100
                                  ? test.golden_diff.substring(0, 100) + '...'
                                  : test.golden_diff}
                              </div>
                            )}

                            {/* Tags */}
                            {test.tags && test.tags.length > 0 && (
                              <div className="text-xs text-gray-500 mt-1">
                                <span className="font-medium">Tags:</span>{' '}
                                <span className="inline-flex flex-wrap gap-1">
                                  {test.tags.map((tag, idx) => (
                                    <span
                                      key={idx}
                                      className="inline-flex items-center px-1.5 py-0.5 bg-gray-100 rounded text-xs"
                                    >
                                      {tag}
                                    </span>
                                  ))}
                                </span>
                              </div>
                            )}
                          </div>
                        </label>
                        <Button
                          variant="ghost"
                          size="sm"
                          className="ml-2"
                          onClick={() => exportTest(test.task_id)}
                          title={`Export ${test.task_id}`}
                        >
                          <Download className="w-4 h-4 text-green-500" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          className="ml-2"
                          onClick={() => onEditTest(test)}
                          disabled={loading}
                          title={`Edit ${test.task_id}`}
                        >
                          <Edit className="w-4 h-4 text-blue-500" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          className="ml-2"
                          onClick={() => onDeleteTest(test.task_id, false)}
                          disabled={loading}
                          title={`Delete ${test.task_id}`}
                        >
                          <Trash2 className="w-4 h-4 text-red-500" />
                        </Button>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </div>
          </TabsContent>

          {/* Longcut Tests Tab */}
          <TabsContent
            value="longcut"
            className="space-y-4 pt-4"
            style={{ height: 'calc(90vh - 250px)' }}
          >
            <div className="flex flex-col items-center">
              <div className="flex w-full gap-4" style={{ height: 'calc(60vh)' }}>
                <div className="w-2/3 h-full flex flex-col gap-2">
                  <div className="h-10 flex items-center gap-2">
                    <Search className="text-gray-400 w-4 h-4" />
                    <div className="relative flex-1">
                      <Input
                        type="text"
                        value={longcutSearchText}
                        onChange={(e) => setLongcutSearchText(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === 'Escape') {
                            setLongcutSearchText('');
                          }
                        }}
                        placeholder="Search by test ID, tags, or user query..."
                        className="w-full h-8 pl-14 pr-8"
                      />
                      {longcutSearchText && (
                        <button
                          onClick={() => setLongcutSearchText('')}
                          className="absolute right-2 top-1/2 transform -translate-y-1/2 text-gray-400 hover:text-gray-600"
                        >
                          <X className="w-4 h-4" />
                        </button>
                      )}
                    </div>
                  </div>
                  <div className="overflow-y-auto flex-1">
                    {filteredTests.map((test) => (
                      <div
                        key={test.task_id}
                        className="border rounded p-3 hover:bg-gray-50 flex items-start"
                      >
                        <label className="flex items-start space-x-2 cursor-pointer flex-1">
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
                                // Initialize with defaults if not already set
                                if (!(test.task_id in newRunsPerTask)) {
                                  newRunsPerTask[test.task_id] = newRun.trialsPerTest;
                                }
                                if (!(test.task_id in newValsPerTask)) {
                                  newValsPerTask[test.task_id] = newRun.numVerificationRuns;
                                }
                              } else {
                                newSelected.delete(test.task_id);
                                // Clean up per-task settings when unchecked
                                delete newRunsPerTask[test.task_id];
                                delete newValsPerTask[test.task_id];
                              }

                              setNewRun({
                                ...newRun,
                                selectedTests: newSelected,
                                runsPerTask: newRunsPerTask,
                                valsPerTask: newValsPerTask
                              });
                            }}
                          />
                          <div className="flex-1">
                            <div className="flex flex-row items-center justify-between gap-1">
                              <div className="font-medium text-sm">{test.task_id}</div>
                              <div className="flex flex-row items-center gap-1">
                                {test.golden_query && (
                                  <span className="inline-flex items-center px-1.5 py-0.5 bg-gray-100 text-amber-600 rounded text-xs">
                                    Query ✓
                                  </span>
                                )}

                                {test.golden_diff && (
                                  <span className="inline-flex items-center px-1.5 py-0.5 bg-gray-100 text-amber-600 rounded text-xs">
                                    Diff ✓
                                  </span>
                                )}
                              </div>
                            </div>

                            {((test.tags && test.tags.length > 0) ||
                              (test.supplementary_files &&
                                test.supplementary_files.length > 0)) && (
                              <div className="text-xs text-gray-500 mt-1 items-center">
                                <span className="inline-flex flex-wrap gap-1">
                                  {test.tags &&
                                    test.tags.length > 0 &&
                                    test.tags.map((tag, idx) => (
                                      <span
                                        key={idx}
                                        className="inline-flex items-center px-1.5 py-0.5 bg-gray-100 rounded text-xs"
                                      >
                                        {tag}
                                      </span>
                                    ))}
                                </span>
                                {test.supplementary_files &&
                                  test.supplementary_files.length > 0 && (
                                    <span className="inline-flex items-center px-1.5 py-0.5 bg-gray-100 rounded text-xs">
                                      {test.supplementary_files.length} file(s)
                                    </span>
                                  )}
                              </div>
                            )}

                            {/* User Query */}
                            <div className="text-xs text-gray-600 mt-1" title={test.user_query}>
                              {test.user_query.length > 100
                                ? test.user_query.substring(0, 100) + '...'
                                : test.user_query}
                            </div>
                          </div>
                        </label>
                        <Button
                          variant="ghost"
                          size="sm"
                          className="ml-2"
                          onClick={() => exportTest(test.task_id)}
                          title={`Export ${test.task_id}`}
                        >
                          <Download className="w-4 h-4 text-green-500" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          className="ml-2"
                          onClick={() => onEditTest(test)}
                          disabled={loading}
                          title={`Edit ${test.task_id}`}
                        >
                          <Edit className="w-4 h-4 text-blue-500" />
                        </Button>
                      </div>
                    ))}
                  </div>
                </div>
                <div className="w-1/3 h-full flex flex-col gap-3">
                  {/* Compact filter panel */}
                  <div className="border rounded-lg p-3 bg-gray-50">
                    {/* Filters grid */}
                    <div className="flex flex-col gap-2">
                      {/* PR Link field for Longcut tests */}
                      <div className="flex flex-row gap-2 items-center">
                        <Label htmlFor="longcut-apiUrl" className="text-xs">
                          API URL
                        </Label>
                        <Input
                          id="longcut-apiUrl"
                          value={newRun.prLink}
                          onChange={(e) => setNewRun({ ...newRun, prLink: e.target.value })}
                          placeholder="https://pr-xyz.shortcut.ai..."
                          className="h-8 text-xs flex-1"
                        />
                      </div>
                      {/* Horizontal layout: Filter by tags on left, dropdowns on right */}
                      <div className="flex gap-3 mt-2">
                        {/* Multi-Tag filter - left side */}
                        <div className="flex-1 flex flex-col gap-1">
                          <div className="flex items-center justify-between">
                            <label className="text-xs font-medium text-gray-700">
                              Filter by tags
                            </label>
                            {selectedTagFilters.size > 0 && (
                              <div className="flex items-center gap-1">
                                <button
                                  onClick={() =>
                                    setTagFilterMode(tagFilterMode === 'AND' ? 'OR' : 'AND')
                                  }
                                  className="text-xs px-1.5 py-0.5 rounded border border-gray-300 hover:bg-gray-100"
                                  title="Toggle between AND/OR mode"
                                >
                                  {tagFilterMode}
                                </button>
                                <button
                                  onClick={() => setSelectedTagFilters(new Set())}
                                  className="text-xs text-red-600 hover:text-red-700"
                                >
                                  Clear
                                </button>
                              </div>
                            )}
                          </div>
                          {/* Tag search bar */}
                          <div className="relative">
                            <Input
                              type="text"
                              value={tagSearchText}
                              onChange={(e) => setTagSearchText(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === 'Escape') {
                                  setTagSearchText('');
                                }
                              }}
                              placeholder="Search tags..."
                              className="w-full h-6 text-xs pr-6"
                            />
                            {tagSearchText && (
                              <button
                                onClick={() => setTagSearchText('')}
                                className="absolute right-1 top-1/2 transform -translate-y-1/2 text-gray-400 hover:text-gray-600"
                              >
                                <X className="w-3 h-3" />
                              </button>
                            )}
                          </div>
                          <div className="border rounded p-1.5 max-h-16 overflow-y-auto bg-white">
                            <div className="flex flex-wrap gap-1">
                              {filteredTags.length === 0 ? (
                                <div className="text-xs text-gray-500 py-0.5">No tags found</div>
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
                                      }}
                                      className={`text-xs px-1.5 py-0.5 rounded ${
                                        isSelected
                                          ? 'bg-blue-500 text-white'
                                          : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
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

                        {/* Three compact dropdowns - right side */}
                        <div className="flex flex-col gap-1">
                          {/* Supplementary Files */}
                          <div>
                            <label className="text-xs font-medium text-gray-700">Has files</label>
                            <select
                              value={supplementaryFilesFilter}
                              onChange={(e) => setSupplementaryFilesFilter(e.target.value)}
                              className="w-full h-7 text-xs rounded border border-gray-300 px-1"
                            >
                              <option value="all">All</option>
                              <option value="with">✓</option>
                              <option value="without">✗</option>
                            </select>
                          </div>

                          {/* Golden Query */}
                          <div>
                            <label className="text-xs font-medium text-gray-700">
                              Has golden query
                            </label>
                            <select
                              value={goldenQueriesFilter}
                              onChange={(e) => setGoldenQueriesFilter(e.target.value)}
                              className="w-full h-7 text-xs rounded border border-gray-300 px-1"
                            >
                              <option value="all">All</option>
                              <option value="with">✓</option>
                              <option value="without">✗</option>
                            </select>
                          </div>

                          {/* Golden Diffs */}
                          <div>
                            <label className="text-xs font-medium text-gray-700">
                              Has golden diff
                            </label>
                            <select
                              value={goldenDiffsFilter}
                              onChange={(e) => setGoldenDiffsFilter(e.target.value)}
                              className="w-full h-7 text-xs rounded border border-gray-300 px-1"
                            >
                              <option value="all">All</option>
                              <option value="with">✓</option>
                              <option value="without">✗</option>
                            </select>
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                  {/* Compact summary and controls */}
                  <div className="flex items-center justify-between text-xs text-gray-500 px-1">
                    <span>Showing {filteredTests.length} tests</span>
                    <div className="flex items-center gap-2">
                      <span>Default:</span>
                      <input
                        type="number"
                        min="1"
                        max="10"
                        value={newRun.trialsPerTest}
                        onChange={(e) => {
                          const value = Math.max(1, Math.min(10, parseInt(e.target.value) || 1));
                          setNewRun({ ...newRun, trialsPerTest: value });
                        }}
                        className="w-8 h-5 text-xs text-center border rounded px-0.5"
                        title="Default runs per test"
                      />
                      <span>runs ×</span>
                      <input
                        type="number"
                        min="0"
                        max="10"
                        value={newRun.numVerificationRuns}
                        onChange={(e) => {
                          const value = Math.max(0, Math.min(10, parseInt(e.target.value) || 0));
                          setNewRun({ ...newRun, numVerificationRuns: value });
                        }}
                        className="w-8 h-5 text-xs text-center border rounded px-0.5"
                        title="Default validations per run"
                        disabled={newRun.programmaticOnly}
                      />
                      <span>vals</span>
                      <input
                        type="checkbox"
                        id="programmaticOnlyLongcut"
                        checked={newRun.programmaticOnly}
                        onChange={(e) => setNewRun({ ...newRun, programmaticOnly: e.target.checked })}
                        className="h-3 w-3 rounded border-gray-300"
                        title="Programmatic verification only"
                      />
                    </div>
                  </div>
                  {/* Selected tests */}
                  {newRun.selectedTests.size > 0 && (
                    <div className="border rounded bg-white" style={{ overflowY: 'auto' }}>
                      <div className="flex flex-col divide-y divide-gray-200">
                        {Array.from(newRun.selectedTests).map((testId) => (
                          <div
                            key={testId}
                            className="px-2 py-1.5 flex items-center justify-between hover:bg-gray-50"
                          >
                            {/* Remove button */}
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
                                  valsPerTask: newValsPerTask
                                });
                              }}
                              className="ml-1 mr-2 text-gray-400 hover:text-red-500 transition-colors cursor-pointer"
                              title={`Remove ${testId}`}
                            >
                              <X className="w-4 h-4" />
                            </button>
                            <span
                              className="text-xs text-gray-700 truncate flex-1 mr-2"
                              title={testId}
                            >
                              {testId}
                            </span>
                            <div className="flex items-center gap-1">
                              {/* Runs input */}
                              <input
                                type="number"
                                min="1"
                                max="10"
                                value={newRun.runsPerTask?.[testId] ?? newRun.trialsPerTest}
                                onChange={(e) => {
                                  const value = Math.max(
                                    1,
                                    Math.min(10, parseInt(e.target.value) || 1)
                                  );
                                  setNewRun({
                                    ...newRun,
                                    runsPerTask: {
                                      ...newRun.runsPerTask,
                                      [testId]: value
                                    }
                                  });
                                }}
                                className="w-10 h-6 text-xs text-center border rounded px-0.5"
                                title="Number of runs"
                              />
                              <span className="text-xs text-gray-500">runs ×</span>
                              {/* Validations input */}
                              <input
                                type="number"
                                min="0"
                                max="10"
                                value={newRun.valsPerTask?.[testId] ?? newRun.numVerificationRuns}
                                onChange={(e) => {
                                  const value = Math.max(
                                    0,
                                    Math.min(10, parseInt(e.target.value) || 0)
                                  );
                                  setNewRun({
                                    ...newRun,
                                    valsPerTask: {
                                      ...newRun.valsPerTask,
                                      [testId]: value
                                    }
                                  });
                                }}
                                className="w-10 h-6 text-xs text-center border rounded px-0.5"
                                title="Validations per run"
                                disabled={newRun.programmaticOnly}
                              />
                              <span className="text-xs text-gray-400 ml-1">vals</span>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </TabsContent>
        </Tabs>

        {/* Footer buttons - outside of tabs */}
        <div className="flex justify-between items-start mt-4 w-full">
          <div className="flex flex-wrap gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                const allTestIds = new Set(filteredTests.map((t) => t.task_id));
                setNewRun({ ...newRun, selectedTests: allTestIds });
              }}
            >
              Select All {selectedTagFilters.size > 0 ? `(${filteredTests.length})` : ''}
            </Button>
            {newRun.selectedTests.size > 0 && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setNewRun({ ...newRun, selectedTests: new Set() })}
              >
                Clear All
              </Button>
            )}
            {newRun.selectedTests.size > 0 && activeTab === 'shortcut' && (
              <Button
                variant="outline"
                size="sm"
                onClick={handleGenerateGoldenDiffs}
                disabled={isGeneratingDiffs || loading}
                className="text-blue-600 hover:text-blue-700 border-blue-300 hover:border-blue-400"
              >
                {isGeneratingDiffs ? (
                  <RefreshCw className="w-4 h-4 mr-2 animate-spin" />
                ) : (
                  <FileSearch className="w-4 h-4 mr-2" />
                )}
                Generate Golden Diffs ({newRun.selectedTests.size})
              </Button>
            )}
            {newRun.selectedTests.size > 0 && (
              <Button
                variant="outline"
                size="sm"
                onClick={handleDeleteSelected}
                disabled={isDeleting || loading}
                className="text-red-600 hover:text-red-700 border-red-300 hover:border-red-400"
              >
                {isDeleting ? (
                  <RefreshCw className="w-4 h-4 mr-2 animate-spin" />
                ) : (
                  <Trash2 className="w-4 h-4 mr-2" />
                )}
                Delete Selected ({newRun.selectedTests.size})
              </Button>
            )}
            {newRun.selectedTests.size > 0 && (
              <div className="flex items-center gap-2">
                <div className="flex flex-col">
                  <Input
                    value={bulkTagInput}
                    onChange={(e) => {
                      const value = e.target.value;
                      // Validate: lowercase, no spaces (same as EditTestDialog)
                      const validTag = value.toLowerCase().replace(/\s+/g, '');
                      if (value !== validTag) {
                        setBulkTagError('Tags must be lowercase with no spaces');
                      } else {
                        setBulkTagError('');
                      }
                      setBulkTagInput(value);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        handleAddTagToSelected();
                      }
                    }}
                    placeholder="Add tag to selected"
                    className={`w-40 h-8 ${bulkTagError ? 'border-red-500' : ''}`}
                    disabled={isAddingTags || loading}
                  />
                  {bulkTagError && <p className="text-xs text-red-500 mt-1">{bulkTagError}</p>}
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={handleAddTagToSelected}
                  disabled={isAddingTags || loading || !bulkTagInput || !!bulkTagError}
                  className="text-purple-600 hover:text-purple-700 border-purple-300 hover:border-purple-400"
                >
                  {isAddingTags ? (
                    <RefreshCw className="w-4 h-4 mr-2 animate-spin" />
                  ) : (
                    <Tag className="w-4 h-4 mr-2" />
                  )}
                  Tag Selected ({newRun.selectedTests.size})
                </Button>
              </div>
            )}
            {selectedTagFilters.size > 0 && filteredTests.length > 0 && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  const url = `${MODAL_API_BASE_URL}/export-tests-by-tags`;
                  const form = document.createElement('form');
                  form.method = 'POST';
                  form.action = url;
                  form.target = '_blank';
                  Array.from(selectedTagFilters).forEach((tag) => {
                    const input = document.createElement('input');
                    input.name = 'tags';
                    input.value = tag;
                    form.appendChild(input);
                  });
                  document.body.appendChild(form);
                  form.submit();
                  document.body.removeChild(form);
                }}
                className="text-green-600 hover:text-green-700 border-green-300 hover:border-green-400"
              >
                <Download className="w-4 h-4 mr-2" />
                Export by Tags ({filteredTests.length})
              </Button>
            )}
            {selectedTagFilters.size > 0 && filteredTests.length > 0 && (
              <Button
                variant="outline"
                size="sm"
                onClick={handleDeleteByTag}
                disabled={isDeleting || loading}
                className="text-red-600 hover:text-red-700 border-red-300 hover:border-red-400"
              >
                {isDeleting ? (
                  <RefreshCw className="w-4 h-4 mr-2 animate-spin" />
                ) : (
                  <Trash2 className="w-4 h-4 mr-2" />
                )}
                Delete All {filteredTests.length} by Tags
              </Button>
            )}
          </div>

          <div className="flex h-full items-end flex-shrink-0">
            <div className="flex items-center gap-2">
              {newRun.selectedTests.size > 0 && (
                <div className="text-xs text-gray-500 whitespace-nowrap">
                  {(() => {
                    let totalRuns = 0;
                    let totalVals = 0;

                    if (activeTab === 'shortcut') {
                      // Shortcut: each selected test uses global settings
                      const numTests = newRun.selectedTests.size;
                      totalRuns = numTests * newRun.trialsPerTest;
                      totalVals = totalRuns * newRun.numVerificationRuns;
                    } else {
                      // Longcut: sum up individual test configurations
                      Array.from(newRun.selectedTests).forEach((testId) => {
                        const runs = newRun.runsPerTask?.[testId] ?? newRun.trialsPerTest;
                        const vals = newRun.valsPerTask?.[testId] ?? newRun.numVerificationRuns;
                        totalRuns += runs;
                        totalVals += runs * vals;
                      });
                    }

                    return `${totalRuns} runs, ${totalVals} vals, ${totalRuns + totalVals} total`;
                  })()}
                </div>
              )}
              <Button variant="outline" onClick={() => onOpenChange(false)}>
                Cancel
              </Button>
              <Button
                onClick={() => {
                  if (activeTab === 'shortcut') {
                    handleStartRun();
                  } else {
                    // TODO: once longcut is scaled out, turn this back on
                    handleLongcutRun();
                    // alert('Longcut is getting scaled out, please hold for the full release!');
                  }
                }}
                disabled={loading || !!urlError || newRun.selectedTests.size === 0}
              >
                {loading ? (
                  <RefreshCw className="w-4 h-4 mr-2 animate-spin" />
                ) : (
                  <Play className="w-4 h-4 mr-2" />
                )}
                Start Benchmark ({newRun.selectedTests.size} selected)
              </Button>
            </div>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
