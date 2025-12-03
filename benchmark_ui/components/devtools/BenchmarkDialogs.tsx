/**
 * BenchmarkDialogs Component
 * Groups all dialog components used in the Benchmark Dashboard
 */

import { BatchImportDialog } from './BatchImportDialog';
import { CreateTestDialog } from './CreateTestDialog';
import { EditTestDialog } from './EditTestDialog';
import { NewRunDialog } from './NewRunDialog';
import type { TestCase } from './benchmark-types';

interface BenchmarkDialogsProps {
  // Batch Import Dialog
  showBatchImportDialog: boolean;
  onBatchImportOpenChange: (open: boolean) => void;
  onBatchImportSave: (formData: FormData) => Promise<any>;
  onBatchImportSuccess: () => void;

  // Create Test Dialog
  showCreateTestDialog: boolean;
  onCreateTestOpenChange: (open: boolean) => void;
  onCreateTestSave: (formData: FormData, showSuccessDialog?: boolean) => Promise<any>;

  // Edit Test Dialog
  editingTest: TestCase | null;
  onEditTestOpenChange: (open: boolean) => void;
  onEditTestSave: (taskId: string, formData: FormData) => Promise<any>;
  canEdit: boolean;

  // New Run Dialog
  showNewRunDialog: boolean;
  onNewRunOpenChange: (open: boolean) => void;
  availableTests: TestCase[];
  testsLoading: boolean;
  onStartRun: (
    tests: Record<string, number>,
    targetUrl: string,
    prLink: string,
    model: string,
    agentMode?: string,
    triggerAnalysis?: boolean,
    runMode?: 'v1-sdk',
    customAgentUrl?: string,
    maxConcurrentSessions?: number,
    timeoutMinutes?: number
  ) => Promise<any>;
  onLongcutTest: (
    tasks: Record<string, number>,
    taskType: 'name' | 'tag',
    agentUrl: string,
    triggerAnalysis?: boolean
  ) => Promise<any>;
  allTags: string[];
  testsPagination?: {
    currentPage: number;
    hasNext: boolean;
    hasPrev: boolean;
    pageSize: number;
  };
  onTestsPageChange?: (page: number, tags?: string[], search?: string) => void;

  // Shared loading state
  loading: boolean;
}

export const BenchmarkDialogs = ({
  showBatchImportDialog,
  onBatchImportOpenChange,
  onBatchImportSave,
  onBatchImportSuccess,
  showCreateTestDialog,
  onCreateTestOpenChange,
  onCreateTestSave,
  editingTest,
  onEditTestOpenChange,
  onEditTestSave,
  canEdit,
  showNewRunDialog,
  onNewRunOpenChange,
  availableTests,
  testsLoading,
  onStartRun,
  onLongcutTest,
  allTags,
  testsPagination,
  onTestsPageChange,
  loading
}: BenchmarkDialogsProps) => {
  return (
    <>
      {/* Batch Import Dialog */}
      <BatchImportDialog
        open={showBatchImportDialog}
        onOpenChange={onBatchImportOpenChange}
        onSave={onBatchImportSave}
        onSuccess={onBatchImportSuccess}
      />

      {/* Create Test Dialog */}
      <CreateTestDialog
        open={showCreateTestDialog}
        onOpenChange={onCreateTestOpenChange}
        onSave={onCreateTestSave}
        loading={loading}
      />

      {/* Edit Test Dialog */}
      <EditTestDialog
        test={editingTest}
        open={!!editingTest}
        onOpenChange={(open) => onEditTestOpenChange(open)}
        onSave={onEditTestSave}
        loading={loading}
        canEdit={canEdit}
      />

      {/* New Run Dialog */}
      <NewRunDialog
        open={showNewRunDialog}
        onOpenChange={onNewRunOpenChange}
        availableTests={availableTests}
        testsLoading={testsLoading}
        onStartRun={onStartRun}
        onLongcutTest={onLongcutTest}
        loading={loading}
        allTags={allTags}
        currentPage={testsPagination?.currentPage}
        hasNext={testsPagination?.hasNext}
        hasPrev={testsPagination?.hasPrev}
        onPageChange={onTestsPageChange}
      />
    </>
  );
};
