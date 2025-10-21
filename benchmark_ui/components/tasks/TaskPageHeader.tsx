/**
 * Task page header component
 * Contains title, description, and action buttons
 */

import { Button } from '@/components/ui/button';
import { FolderOpen, Plus } from 'lucide-react';

interface TaskPageHeaderProps {
  onBatchImport: () => void;
  onCreateTask: () => void;
}

export function TaskPageHeader({ onBatchImport, onCreateTask }: TaskPageHeaderProps) {
  return (
    <div className="flex items-center justify-between">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Manage Tasks</h2>
        <p className="text-sm font-medium text-slate-600">
          Create, edit, and organize your benchmark tasks
        </p>
      </div>
      <div className="flex gap-1">
        <Button
          onClick={onBatchImport}
          variant="outline"
          size="sm"
          className="flex h-9 items-center gap-2 border-slate-200 px-4 text-sm font-medium text-slate-700 transition-all duration-200 hover:border-slate-300 hover:bg-slate-50"
        >
          <FolderOpen className="h-4 w-4" />
          Batch Import
        </Button>
        <Button
          onClick={onCreateTask}
          size="sm"
          className="bg-excelgreen hover:bg-excelgreen/90 flex h-9 items-center gap-2 px-4 text-sm font-medium text-white shadow-sm transition-all duration-200"
        >
          <Plus className="h-4 w-4" />
          Create Task
        </Button>
      </div>
    </div>
  );
}
