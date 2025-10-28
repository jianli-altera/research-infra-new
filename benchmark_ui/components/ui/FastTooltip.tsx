'use client';

/**
 * FastTooltip - A wrapper around Radix UI Tooltip with faster default delay
 * Default delay is 200ms instead of the browser default 1-2 seconds
 */

import { ReactNode } from 'react';
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from './tooltip';

interface FastTooltipProps {
  content: string | ReactNode;
  children: ReactNode;
  delayDuration?: number;
}

export function FastTooltip({ content, children, delayDuration = 200 }: FastTooltipProps) {
  return (
    <TooltipProvider>
      <Tooltip delayDuration={delayDuration}>
        <TooltipTrigger asChild>{children}</TooltipTrigger>
        <TooltipContent>{typeof content === 'string' ? <p>{content}</p> : content}</TooltipContent>
      </Tooltip>
    </TooltipProvider>
  );
}
