/**
 * Custom hook for managing unified runs state
 * Handles transformation of initial runs to UnifiedRun format
 */

import { UnifiedRun } from '@/lib/types/unified-types';
import { useEffect, useMemo, useState } from 'react';
import type { BenchmarkRun, LongcutBenchmarkRunHttp } from './benchmark-types';
import { isShortcutRun } from './benchmarkDataUtils';
import { adaptRun } from './unified-adapter';

interface UseUnifiedRunsProps {
  initialRuns: (BenchmarkRun | LongcutBenchmarkRunHttp)[];
}

export const useUnifiedRuns = ({ initialRuns }: UseUnifiedRunsProps) => {
  const [runs, setRuns] = useState<UnifiedRun[]>([]);
  const [loading, setLoading] = useState(false);

  // Create a stable reference for initialRuns that changes when content changes
  const initialRunsKey = useMemo(() => {
    return initialRuns
      .map((run) => {
        const id =
          'run_id' in run ? run.run_id : 'benchmark_id' in run ? run.benchmark_id : 'unknown';
        // Track both tasks (Shortcut) and task_groups (Longcut) to detect full data loading
        const hasTasks = 'tasks' in run && run.tasks && run.tasks.length > 0;
        const hasTaskGroups = 'task_groups' in run && run.task_groups && run.task_groups.length > 0;
        return `${id}-${hasTasks}-${hasTaskGroups}`;
      })
      .join('|');
  }, [initialRuns]);

  // Convert initial runs to unified format on mount and when they change
  useEffect(() => {
    let cancelled = false;

    const convertRuns = async () => {
      setLoading(true);
      const unifiedRuns: UnifiedRun[] = [];

      for (const run of initialRuns) {
        if (!isShortcutRun(run)) {
          const longcutRun = run as LongcutBenchmarkRunHttp;

          // Check if this Longcut run already has full data (task_groups)
          const hasFullData = longcutRun.task_groups && longcutRun.task_groups.length > 0;

          if (hasFullData) {
            // Full data available
          } else {
            // Light data only
          }

          // Only skip runs that we know have no data at all
          if (longcutRun.total_runs === 0 && longcutRun.total_vals === 0) {
            continue;
          }

          unifiedRuns.push(adaptRun(longcutRun));
        } else {
          const shortcutRun = run as BenchmarkRun;

          // Check if this Shortcut run already has full data (tasks)
          const hasFullData = shortcutRun.tasks && shortcutRun.tasks.length > 0;

          if (hasFullData) {
            // Full data available
          } else {
            // Light data only
          }

          unifiedRuns.push(adaptRun(shortcutRun));
        }
      }

      // Sort by timestamp (newest first)
      unifiedRuns.sort((a, b) => {
        const aTime = a.timestamp ? new Date(a.timestamp).getTime() : 0;
        const bTime = b.timestamp ? new Date(b.timestamp).getTime() : 0;
        return bTime - aTime;
      });

      // Deduplicate runs by ID to prevent React key warnings
      const uniqueRuns = unifiedRuns.filter(
        (run, index, self) => index === self.findIndex((r) => r.id === run.id)
      );

      // Only update state if this effect hasn't been cancelled
      if (!cancelled) {
        setRuns(uniqueRuns);
        setLoading(false);
      }
    };

    convertRuns();

    // Cleanup function to prevent race conditions
    return () => {
      cancelled = true;
    };
  }, [initialRunsKey]);

  return {
    runs,
    loading,
    setRuns
  };
};
