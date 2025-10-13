import { AgenticAnalysis, MODAL_API_BASE_URL } from "./benchmark-types";

/**
 * Fetches agentic analyses for a given run ID
 * @param runId - The benchmark run ID to fetch analyses for
 * @returns Promise<AgenticAnalysis[]> - Array of agentic analyses
 */
export const fetchAgenticAnalyses = async (
  runId: string,
): Promise<AgenticAnalysis[]> => {
  try {
    const response = await fetch(
      `${MODAL_API_BASE_URL}/runs/${runId}/agentic-analyses`,
    );
    if (response.ok) {
      const data = await response.json();
      console.log("Agentic analyses fetched:", data);
      console.log(
        "Agentic analyses count:",
        data.agentic_analyses?.length || 0,
      );
      if (data.agentic_analyses && data.agentic_analyses.length > 0) {
        return data.agentic_analyses;
      }
    }
    return [];
  } catch (error) {
    console.error("Error fetching agentic analyses:", error);
    return [];
  }
};
