import type { ProgrammaticScore } from '@/components/devtools/benchmark-types';
import { type ClassValue, clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';
import { UnifiedRun } from './types/unified-types';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/**
 * Compute average programmatic score from run data and programmatic scores.
 *
 * @param run - The unified run data
 * @param programmaticScores - Array of programmatic scores from API
 * @param options - Options for score calculation
 * @returns Object with average score and whether it's programmatic
 */
export function computeAverageProgrammaticScore(
  run: UnifiedRun,
  programmaticScores: ProgrammaticScore[] = [],
  options: { includeVerifications?: boolean; scaleFactor?: number } = {}
): { avgScore: number; isProgrammatic: boolean } {
  const { includeVerifications = false, scaleFactor = 1 } = options;
  const allScores: number[] = [];
  let isProgrammatic = false;

  // Add programmatic scores from fetched data (only valid scores from successful items)
  programmaticScores.forEach((ps) => {
    // Find the corresponding item to check if it's successful
    // Handle task ID matching - programmatic-scores endpoint uses base task ID without _run_N suffix
    const correspondingItem = run.groups
      .flatMap((group) => group.items)
      .find((item) => {
        const baseTaskId = item.id.replace(/_run_\d+$/, '');
        return item.id === ps.run_id || item.id.includes(ps.task_id) || baseTaskId === ps.task_id;
      });

    // Only include scores from successful items
    if (correspondingItem?.success === true) {
      isProgrammatic = true;
      // Only include valid scores (not null, undefined, or -1)
      if (ps.score !== null && ps.score !== undefined && ps.score !== -1 && ps.score >= 0) {
        allScores.push(ps.score);
      }
    }
  });

  // Add programmatic-details scores from items (only successful runs)
  run.groups.forEach((group) => {
    group.items.forEach((item) => {
      if (
        item.success === true &&
        item.programmatic_score &&
        item.programmatic_score.score !== null &&
        item.programmatic_score.score !== undefined &&
        item.programmatic_score.score !== -1 &&
        item.programmatic_score.score >= 0
      ) {
        isProgrammatic = true;
        allScores.push(item.programmatic_score.score);
      }

      // Include verification scores if requested (for legacy compatibility)
      if (includeVerifications && item.verifications) {
        item.verifications.forEach((v) => {
          if (v.programmatic) isProgrammatic = true;
          const score = v.score ?? v.golden_score;
          if (score !== undefined && score !== null) {
            allScores.push(score);
          }
        });
      }
    });
  });

  const avgScore =
    allScores.length > 0
      ? (allScores.reduce((sum, s) => sum + s, 0) / allScores.length) * scaleFactor
      : 0;

  return { avgScore, isProgrammatic };
}
