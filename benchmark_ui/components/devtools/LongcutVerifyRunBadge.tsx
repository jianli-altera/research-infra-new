import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip';
import { ExternalLink } from 'lucide-react';
import { LongcutVerifyHttp } from './benchmark-types';

interface LongcutVerifyRunBadgeProps {
  verification: LongcutVerifyHttp;
}

export function LongcutVerifyRunBadge({ verification }: LongcutVerifyRunBadgeProps) {
  const vf = verification;

  // Determine badge color based on score or state
  const getBadgeColor = () => {
    if (vf.score !== null && vf.score !== undefined) {
      if (vf.programmatic && vf.state === 'FAILED') return 'bg-red-100 text-red-800';
      if (vf.programmatic) return 'bg-purple-100 text-purple-800';

      if (vf.score >= 8) return 'bg-green-100 text-green-800';
      if (vf.score >= 5) return 'bg-yellow-100 text-yellow-800';
      return 'bg-red-100 text-red-800';
    }

    // Fallback to state-based coloring
    if (vf.state === 'SUCCESS') return 'bg-green-100 text-green-800';
    if (vf.state === 'FAILED') return 'bg-red-100 text-red-800';
    return 'bg-blue-100 text-blue-800'; // RUNNING
  };

  // Determine badge display text
  const getBadgeText = () => {
    if (vf.state === 'SUCCESS' && vf.score !== null && vf.score !== undefined) {
      return vf.score.toFixed(1) + (vf.programmatic ? '' : '');
    }
    if (vf.state === 'SUCCESS') return 'SUCCESS';
    if (vf.state === 'FAILED') return 'FAILED';
    return 'RUNNING';
  };

  // Check if we have content for tooltip
  const hasTooltipContent = vf.share_link || vf.reason;

  const BadgeContent = (
    <span className={`px-1 py-0.5 rounded text-xs ${getBadgeColor()}`}>{getBadgeText()}</span>
  );

  // If no tooltip content, just return the badge
  if (!hasTooltipContent) {
    return BadgeContent;
  }

  // Return badge with tooltip
  return (
    <TooltipProvider delayDuration={0} skipDelayDuration={0}>
      <Tooltip>
        <TooltipTrigger asChild>{BadgeContent}</TooltipTrigger>
        <TooltipContent className="max-w-sm p-3">
          <div className="space-y-2">
            {/* Reason */}
            {vf.reason && (
              <div className="text-xs text-gray-700">
                <p className="font-medium mb-1">Reason:</p>
                <p className="whitespace-pre-wrap break-words">{vf.reason}</p>
              </div>
            )}

            {/* Score info */}
            {vf.score !== null && vf.score !== undefined && (
              <div className="text-xs text-gray-600 pt-1 border-t">
                Score: {vf.score.toFixed(2)}/10
              </div>
            )}

            {/* Share link */}
            {vf.share_link && (
              <div className="flex items-center gap-1">
                <a
                  href={vf.share_link}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-blue-600 hover:text-blue-800 underline text-xs flex items-center gap-1"
                  onClick={(e) => e.stopPropagation()} // Prevent event bubbling
                >
                  <ExternalLink className="w-3 h-3" />
                  Share
                </a>
              </div>
            )}
          </div>
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  );
}
