import React from 'react';
import { AgenticAnalysis } from './benchmark-types';

interface AgenticAnalysisDisplayProps {
  analyses: AgenticAnalysis[];
  taskId: string | null;
}

export const AgenticAnalysisDisplay: React.FC<AgenticAnalysisDisplayProps> = ({
  analyses,
  taskId
}) => {
  if (!analyses || analyses.length === 0) return null;

  // Filter analyses for this specific task
  const taskAnalyses = analyses.filter(
    (analysis) => analysis.task_id === taskId || analysis.task_id === taskId?.split('_run_')[0]
  );

  if (taskAnalyses.length === 0) return null;
  const analysis = taskAnalyses[0];

  return (
    <div className="mt-3 ml-6 rounded border border-green-200 bg-green-50 p-3">
      <div className="mb-2 flex items-center">
        <span className="text-xs font-semibold text-green-800">
          Agentic Benchmark {taskId ? 'Task ' : ' '}Analysis
        </span>
      </div>
      <div className="space-y-3">
        <div className="rounded border border-green-100 bg-white p-3">
          <div className="mb-2 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <span className="text-xs text-gray-500">Task: {analysis.task_id}</span>
              {analysis.trace_ids && analysis.trace_ids.length > 0 && (
                <span className="text-xs text-gray-400">
                  Traces: {analysis.trace_ids.map((id) => id.substring(0, 8)).join(', ')}...
                </span>
              )}
            </div>
            <span className="text-xs text-gray-500">
              {new Date(analysis.created_at).toLocaleString()}
            </span>
          </div>
          <div className="max-h-64 overflow-y-auto text-xs whitespace-pre-wrap text-gray-700">
            {analysis.analysis}
          </div>
        </div>
      </div>
    </div>
  );
};
