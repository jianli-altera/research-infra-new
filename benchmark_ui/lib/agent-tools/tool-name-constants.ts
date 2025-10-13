/**
 * Central collection of all tool name constants
 */
export const TOOL_NAMES = {
  ATTRIBUTE_REFERENCES: "attributeReferences",
  CLARIFY: "clarifyWithUser",
  DALOOPA_MCP: "daloopaFinancialData",
  DIFFERENCE_DETECTION: "differenceDetection",
  EDGAR_SEARCH: "edgarSearch",
  EXA_WEB_SEARCH: "exaWebSearch",
  FEATURIZATION: "featurization",
  FILE_PERCEPTION: "filePerception",
  FINISH_TASK: "finishTask",
  PDF_SEARCH: "semanticSearchAcrossPDFs",
  PLANNING: "planningAnalysis",
  RUN_CODE: "executeCode",
  RUN_CODE_READONLY: "executeCodeReadOnly",
  STYLE: "formatAnalysis",
  TODO_LIST: "todoList",
  VERIFICATION_ANALYSIS: "VerificationAnalysis",
  WEB_CRAWL: "webCrawl",
  WEB_SEARCH: "webSearch",
} as const;

/**
 * Array of all tool names for easy iteration
 */
export const ALL_TOOL_NAMES = Object.values(TOOL_NAMES);

/**
 * Tools that generate citations
 * These are the tools that produce citation IDs in their outputs
 */
export const CITATION_GENERATING_TOOL_NAMES: string[] = [
  TOOL_NAMES.FILE_PERCEPTION,
  TOOL_NAMES.WEB_SEARCH,
  TOOL_NAMES.DALOOPA_MCP,
];
