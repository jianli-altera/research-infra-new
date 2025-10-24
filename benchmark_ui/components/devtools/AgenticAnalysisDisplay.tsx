import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { AgenticAnalysis } from './benchmark-types';

interface AgenticAnalysisDisplayProps {
  analyses: AgenticAnalysis[];
  taskId: string | null;
  runIndex?: number;
}

export const AgenticAnalysisDisplay: React.FC<AgenticAnalysisDisplayProps> = ({
  analyses,
  taskId,
  runIndex = 0
}) => {
  if (!analyses || analyses.length === 0) return null;

  // Filter trace-level analyses for this specific task
  const traceAnalyses = analyses.filter(
    (analysis) =>
      (analysis.task_id === taskId || analysis.task_id === taskId?.split('_run_')[0]) &&
      analysis.trace_ids &&
      analysis.trace_ids.length > 0
  );

  // If we have trace-level analyses, use them in order by runIndex
  let analysis: AgenticAnalysis | null = null;
  let analysisUnavailable = false;

  if (traceAnalyses.length > 0) {
    // Check if we have an analysis for this specific runIndex
    if (runIndex < traceAnalyses.length) {
      analysis = traceAnalyses[runIndex];
    } else {
      // No analysis available for this runIndex
      analysisUnavailable = true;
    }
  } else {
    // No trace-level analyses available
    analysisUnavailable = true;
  }

  if (!analysis && !analysisUnavailable) return null;

  // Show message when analysis is not available for this run
  if (analysisUnavailable) {
    return (
      <div className="mt-3 ml-6 rounded border border-purple-200 bg-purple-50 p-3">
        <div className="mb-2 flex items-center">
          <span className="text-xs font-semibold text-purple-800">Trace-Level Analysis</span>
        </div>
        <div className="space-y-3">
          <div className="rounded border border-purple-100 bg-white p-3">
            <div className="py-2 text-center text-xs text-gray-500">
              Analysis not available for run {runIndex + 1}
            </div>
          </div>
        </div>
      </div>
    );
  }

  // Determine if this is a trace-level or task-level analysis
  const isTraceLevel = analysis!.trace_ids && analysis!.trace_ids.length > 0;

  return (
    <div className="mt-3 ml-6 rounded border border-purple-200 bg-purple-50 p-3">
      <div className="mb-2 flex items-center">
        <span className="text-xs font-semibold text-purple-800">Trace-Level Analysis</span>
      </div>
      <div className="space-y-3">
        <div className="rounded border border-purple-100 bg-white p-3">
          <div className="mb-2 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <span className="text-xs text-gray-500">Task: {analysis!.task_id}</span>
              {analysis!.trace_ids && analysis!.trace_ids.length > 0 && (
                <span className="text-xs text-gray-400">
                  Traces:{' '}
                  {analysis!.trace_ids
                    .filter((id) => id)
                    .map((id) => id.substring(0, 8))
                    .join(', ')}
                  ...
                </span>
              )}
            </div>
            <span className="text-xs text-gray-500">
              {analysis!.created_at ? new Date(analysis!.created_at).toLocaleString() : 'N/A'}
            </span>
          </div>
          <div className="prose prose-sm max-h-64 max-w-none overflow-y-auto text-xs text-gray-700">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {analysis!.analysis || 'No analysis available'}
            </ReactMarkdown>
          </div>
        </div>
      </div>
    </div>
  );
};
