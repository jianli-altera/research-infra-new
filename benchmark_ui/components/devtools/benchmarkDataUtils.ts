/**
 * Data Fetching Utilities for Benchmark Dashboard
 * Contains helper functions for fetching Longcut details, programmatic scores, and full run data
 */

import { authenticatedFetch } from '@/lib/api-client';
import type { BenchmarkRun, LongcutBenchmarkRunHttp } from './benchmark-types';

/**
 * Type guard to check if a run is a Shortcut run
 */
export const isShortcutRun = (run: BenchmarkRun | LongcutBenchmarkRunHttp): run is BenchmarkRun => {
  return !(
    'benchmark_id' in run ||
    ('type' in run && (run as any).type === 'longcut') ||
    ('run_id' in run && typeof run.run_id === 'string' && run.run_id.includes('_longcut_'))
  );
};

/**
 * Fetch Longcut benchmark details including task groups
 */
export const fetchLongcutDetails = async (benchmarkId: string, apiUrl: string) => {
  try {
    const url = `${apiUrl}/runs/${benchmarkId}/longcut-details`;
    const response = await authenticatedFetch(url);

    if (response.ok) {
      const data = await response.json();
      return data;
    } else if (response.status === 404) {
      console.warn(`Longcut benchmark ${benchmarkId} not found (404)`);
    } else {
      console.error(`Failed to fetch Longcut details for ${benchmarkId}: ${response.status}`);
      const errorText = await response.text();
      console.error(`Error response: ${errorText}`);
    }
  } catch (e) {
    console.error('Failed to fetch Longcut details:', e);
  }
  return null;
};

/**
 * Fetch programmatic scores for a benchmark run
 */
export const fetchProgrammaticScores = async (benchmarkId: string, apiUrl: string) => {
  try {
    const url = `${apiUrl}/runs/${benchmarkId}/programmatic-scores`;
    const response = await authenticatedFetch(url);

    if (response.ok) {
      const data = await response.json();
      return data.programmatic_scores || [];
    } else {
      console.error(
        `Failed to fetch programmatic scores: ${response.status} ${response.statusText}`
      );
      const errorText = await response.text();
      console.error(`Error response: ${errorText}`);
    }
  } catch (e) {
    console.error('Failed to fetch programmatic scores:', e);
  }
  return [];
};

/**
 * Load full data for a run if needed (on-demand loading)
 * Handles both Shortcut and Longcut runs
 */
export const loadFullDataIfNeeded = async (
  runId: string,
  initialRuns: (BenchmarkRun | LongcutBenchmarkRunHttp)[],
  onFetchSpecificRun: (runId: string) => Promise<BenchmarkRun | LongcutBenchmarkRunHttp | null>,
  adaptRun: (run: BenchmarkRun | LongcutBenchmarkRunHttp, programmaticScores?: any[]) => any,
  apiUrl: string,
  currentRuns: any[],
  setRuns: React.Dispatch<React.SetStateAction<any[]>>
) => {
  const run = initialRuns.find((r) => {
    // Check both Shortcut (run_id) and Longcut (benchmark_id) runs
    return (
      ('run_id' in r && r.run_id === runId) || ('benchmark_id' in r && r.benchmark_id === runId)
    );
  });

  if (run) {
    // Check if run has full data - different for Shortcut vs Longcut runs
    const hasFullData =
      ('tasks' in run && run.tasks && run.tasks.length > 0) ||
      ('task_groups' in run && run.task_groups && run.task_groups.length > 0);

    if (!hasFullData) {
      if ('benchmark_id' in run) {
        // For longcut runs, use fetchLongcutDetails
        const longcutData = await fetchLongcutDetails(run.benchmark_id, apiUrl);
        if (longcutData && longcutData.task_groups && longcutData.task_groups.length > 0) {
          // Create updated run with task groups
          const updatedRun = {
            ...run,
            task_groups: longcutData.task_groups,
            average_programmatic_score: longcutData.average_programmatic_score
          };
          const adaptedRun = adaptRun(updatedRun);
          setRuns((prevRuns) => {
            const newRuns = prevRuns.map((r) => (r.id === runId ? adaptedRun : r));
            return newRuns;
          });
          return adaptedRun;
        } else {
          return null;
        }
      } else {
        // For shortcut runs, use the original method
        const updatedRun = await onFetchSpecificRun(runId);
        if (updatedRun) {
          const adaptedRun = adaptRun(updatedRun);
          setRuns((prevRuns) => prevRuns.map((r) => (r.id === runId ? adaptedRun : r)));
          return adaptedRun;
        }
        return null;
      }
    } else {
      return currentRuns.find((r) => r.id === runId) || null;
    }
  } else {
    const updatedRun = await onFetchSpecificRun(runId);
    if (updatedRun) {
      const adaptedRun = adaptRun(updatedRun);
      // Add the new run to the runs state
      setRuns((prevRuns) => {
        // Check if it already exists
        const exists = prevRuns.some((r) => r.id === adaptedRun.id);
        if (exists) {
          return prevRuns.map((r) => (r.id === adaptedRun.id ? adaptedRun : r));
        } else {
          return [...prevRuns, adaptedRun];
        }
      });
      return adaptedRun;
    }
    return null;
  }
};
