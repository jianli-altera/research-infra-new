'use client';

/**
 * Programmatic Score Badge Component
 * Displays average programmatic score with color coding
 * Shows detailed stats (min, max, count) on hover
 */

import { FastTooltip } from '@/components/ui/FastTooltip';

interface ScoreStats {
  avg: number;
  min: number;
  max: number;
  count: number;
}

interface ProgrammaticScoreBadgeProps {
  avgScore?: number | null;
  scoreStatsByType?: { [key: string]: ScoreStats } | null;
  size?: 'sm' | 'md' | 'lg';
  showLabel?: boolean;
}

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
 * Build tooltip content showing detailed score stats
 */
function buildTooltipContent(
  avgScore: number,
  scoreStatsByType?: { [key: string]: ScoreStats } | null
): string {
  const lines: string[] = [`Average Score: ${formatScore(avgScore)}`];

  if (scoreStatsByType && Object.keys(scoreStatsByType).length > 0) {
    lines.push(''); // Empty line for spacing
    lines.push('By Verification Type:');

    Object.entries(scoreStatsByType).forEach(([type, stats]) => {
      const typeName = type.replace(/_/g, ' ').replace(/\b\w/g, (l) => l.toUpperCase());
      lines.push(`  ${typeName}:`);
      lines.push(`    Avg: ${formatScore(stats.avg)}`);
      lines.push(`    Min: ${formatScore(stats.min)}, Max: ${formatScore(stats.max)}`);
      lines.push(`    Count: ${stats.count}`);
    });
  }

  return lines.join('\n');
}

export function ProgrammaticScoreBadge({
  avgScore,
  scoreStatsByType,
  size = 'md',
  showLabel = false
}: ProgrammaticScoreBadgeProps) {
  // Don't render if no score available
  if (avgScore === null || avgScore === undefined) {
    return null;
  }

  // Size classes
  const sizeClasses = {
    sm: 'text-xs px-1.5 py-0.5',
    md: 'text-sm px-2 py-1',
    lg: 'text-base px-3 py-1.5'
  };

  const colorClass = getScoreColor(avgScore);
  const sizeClass = sizeClasses[size];

  const badge = (
    <span
      className={`inline-flex items-center rounded border font-medium ${colorClass} ${sizeClass}`}
    >
      {showLabel && <span className="mr-1">Score:</span>}
      {formatScore(avgScore)}
    </span>
  );

  // Wrap in tooltip if we have detailed stats
  if (scoreStatsByType && Object.keys(scoreStatsByType).length > 0) {
    return (
      <FastTooltip
        content={
          <pre className="text-xs whitespace-pre">
            {buildTooltipContent(avgScore, scoreStatsByType)}
          </pre>
        }
      >
        {badge}
      </FastTooltip>
    );
  }

  // Simple tooltip with just the average
  return (
    <FastTooltip content={`Average Programmatic Score: ${formatScore(avgScore)}`}>
      {badge}
    </FastTooltip>
  );
}
