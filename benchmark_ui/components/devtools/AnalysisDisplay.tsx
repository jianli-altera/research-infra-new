import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

interface AnalysisDisplayProps {
  analysis: string | null | undefined;
  title?: string;
  className?: string;
  maxHeight?: string;
}

/**
 * Reusable component for displaying markdown-formatted analysis text.
 *
 * This component renders analysis content with proper markdown formatting,
 * including support for GitHub Flavored Markdown (tables, strikethrough, etc.)
 *
 * @param analysis - The markdown content to display
 * @param title - Optional title for the analysis section
 * @param className - Additional CSS classes for the container
 * @param maxHeight - Maximum height for the scrollable content area (default: 'max-h-64')
 */
export const AnalysisDisplay: React.FC<AnalysisDisplayProps> = ({
  analysis,
  title = 'Analysis',
  className = '',
  maxHeight = 'max-h-64'
}) => {
  // Don't render if no analysis is available
  if (!analysis || analysis.trim() === '') {
    return null;
  }

  return (
    <div className={`rounded border border-blue-200 bg-blue-50 p-3 ${className}`}>
      <div className="mb-2 flex items-center">
        <span className="text-xs font-semibold text-blue-800">{title}</span>
      </div>
      <div className="space-y-2">
        <div className="rounded border border-blue-100 bg-white p-3">
          <div
            className={`prose prose-sm max-w-none overflow-y-auto text-xs text-gray-700 ${maxHeight}`}
          >
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{analysis}</ReactMarkdown>
          </div>
        </div>
      </div>
    </div>
  );
};
