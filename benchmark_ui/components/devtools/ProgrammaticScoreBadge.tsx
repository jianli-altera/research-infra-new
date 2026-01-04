'use client';

/**
 * Verification Score Badge Components
 * - VerificationTypeBadge: Individual badge for a specific verification type (A, P, O, H)
 * - AllVerificationBadges: Renders all available verification badges from scoreStatsByType
 * - ExecutionVerificationBadges: Renders badges from an execution's verifications array
 */

import { FastTooltip } from '@/components/ui/FastTooltip';

export interface ScoreStats {
  avg: number;
  min: number;
  max: number;
  count: number;
}

/**
 * Verification type configuration
 */
export type VerificationType = 'accuracy' | 'placement' | 'overwriting' | 'hardcoding';

export const VERIFICATION_CONFIG: Record<
  VerificationType,
  { prefix: string; label: string; apiKey: string }
> = {
  accuracy: { prefix: 'A', label: 'Accuracy', apiKey: 'accuracy_verification' },
  placement: { prefix: 'P', label: 'Placement', apiKey: 'placement_verification' },
  overwriting: { prefix: 'O', label: 'Overwriting', apiKey: 'overwriting_verification' },
  hardcoding: { prefix: 'H', label: 'Hardcoding', apiKey: 'hardcodes_verification' }
};

/**
 * Get color class based on score value (0-10 scale)
 * - 8-10: Green (excellent)
 * - 5-8: Yellow (moderate)
 * - 0-5: Red (poor)
 */
function getScoreColor(score: number): string {
  if (score >= 8) return 'bg-green-100 text-green-800 border-green-300';
  if (score >= 5) return 'bg-yellow-100 text-yellow-800 border-yellow-300';
  return 'bg-red-100 text-red-800 border-red-300';
}

/**
 * Format score to 2 decimal places
 */
function formatScore(score: number): string {
  return score.toFixed(2);
}

/**
 * Individual badge for a specific verification type
 */
interface VerificationTypeBadgeProps {
  type: VerificationType;
  score?: number | null;
  size?: 'sm' | 'md' | 'lg';
  /** Optional full stats to show in tooltip */
  stats?: ScoreStats | null;
}

export function VerificationTypeBadge({
  type,
  score,
  size = 'md',
  stats
}: VerificationTypeBadgeProps) {
  if (score === null || score === undefined) {
    return null;
  }

  const config = VERIFICATION_CONFIG[type];
  const sizeClasses = {
    sm: 'text-xs px-1.5 py-0.5',
    md: 'text-sm px-2 py-1',
    lg: 'text-base px-3 py-1.5'
  };

  const colorClass = getScoreColor(score);
  const sizeClass = sizeClasses[size];

  // Build tooltip content
  let tooltipContent = `${config.label} Score: ${formatScore(score)}`;
  if (stats) {
    tooltipContent += `\nMin: ${formatScore(stats.min)}, Max: ${formatScore(stats.max)}\nCount: ${stats.count}`;
  }

  return (
    <FastTooltip content={<pre className="text-xs whitespace-pre">{tooltipContent}</pre>}>
      <span
        className={`inline-flex items-center rounded border font-medium ${colorClass} ${sizeClass}`}
      >
        {config.prefix}:{formatScore(score)}
      </span>
    </FastTooltip>
  );
}

/**
 * Renders all available verification badges from scoreStatsByType
 */
interface AllVerificationBadgesProps {
  scoreStatsByType?: { [key: string]: ScoreStats } | null;
  size?: 'sm' | 'md' | 'lg';
}

export function AllVerificationBadges({
  scoreStatsByType,
  size = 'md'
}: AllVerificationBadgesProps) {
  if (!scoreStatsByType || Object.keys(scoreStatsByType).length === 0) {
    return null;
  }

  return (
    <>
      {Object.entries(VERIFICATION_CONFIG).map(([type, config]) => {
        const stats = scoreStatsByType[config.apiKey];
        if (!stats) return null;
        return (
          <VerificationTypeBadge
            key={type}
            type={type as VerificationType}
            score={stats.avg}
            stats={stats}
            size={size}
          />
        );
      })}
    </>
  );
}

/**
 * Renders verification badges from an execution's verifications array
 */
interface ExecutionVerificationBadgesProps {
  verifications?: Array<{ type: string; score?: number | null }> | null;
  size?: 'sm' | 'md' | 'lg';
}

export function ExecutionVerificationBadges({
  verifications,
  size = 'md'
}: ExecutionVerificationBadgesProps) {
  if (!verifications || verifications.length === 0) {
    return null;
  }

  // Iterate in VERIFICATION_CONFIG order (A, P, O, H) for consistency
  return (
    <>
      {Object.entries(VERIFICATION_CONFIG).map(([type, config]) => {
        const verification = verifications.find((v) => v.type === config.apiKey);
        if (!verification || verification.score === null || verification.score === undefined) {
          return null;
        }
        return (
          <VerificationTypeBadge
            key={type}
            type={type as VerificationType}
            score={verification.score}
            size={size}
          />
        );
      })}
    </>
  );
}
