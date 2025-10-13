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
    <div className="mt-3 p-3 bg-green-50 border border-green-200 rounded">
      <div className="flex items-center mb-2">
        <span className="text-xs font-semibold text-green-800">
          Agentic Benchmark {taskId ? 'Task ' : ' '}Analysis
        </span>
      </div>
      <div className="space-y-3">
        <div className="p-3 bg-white rounded border border-green-100">
          <div className="flex justify-between items-center mb-2">
            <div className="flex items-center gap-3">
              <span className="text-xs text-gray-500">
                Task: {analysis.task_id}
              </span>
              {analysis.trace_id && (
                <span className="text-xs text-gray-400">
                  Trace: {analysis.trace_id.substring(0, 8)}...
                </span>
              )}
            </div>
            <span className="text-xs text-gray-500">
              {new Date(analysis.created_at).toLocaleString()}
            </span>
          </div>
          <div className="text-xs text-gray-700 whitespace-pre-wrap max-h-64 overflow-y-auto">
            {analysis.analysis}
          </div>
        </div>
      </div>
    </div>
  );
};
