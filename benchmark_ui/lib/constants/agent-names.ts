/**
 * Agent names used throughout the system
 * This is a separate file to avoid circular dependencies
 */
export const AGENT_NAMES = {
  ASK: "ask-agent", // agent used just for asking questions
  SPEED_ACTION: "speed-action-agent", // agent used for speed mode action
  SIMPLE_ACTION: "simple-action-agent",
  MEDIUM_ACTION: "medium-action-agent", // agent used for power action
  HARD_ACTION: "hard-action-agent", // not being used right now
  PLANNING: "planning-agent",
  VERIFICATION: "verification-agent",
  BENCHMARK_VERIFICATION: "benchmark-verification-agent",
  SPREADSHEETBENCH: "spreadsheetbench-agent", // agent used for SpreadsheetBench
  STYLE: "style-agent",
  PROOFREAD: "proofread-agent",
  DATA_VERIFICATION: "data-verification-agent",
  COMPLETENESS_VERIFICATION: "completeness-verification-agent",
  STYLE_VERIFICATION: "style-verification-agent",
  HARDCODES_VERIFICATION: "hardcodes-verification-agent",
  BALANCES_VERIFICATION: "balances-verification-agent",
  FEATURIZE_MARK_CELLS: "featurize-mark-cells-agent",
  FORMULA_DIFFERENCES: "formula-differences-agent",
  VALUE_DIFFERENCES: "value-differences-agent",
  STRUCTURE_DIFFERENCES: "structure-differences-agent",
  CITATION_AUDITING: "citation-auditing-agent",
} as const;

export const VERIFICATION_AGENT_NAMES = [
  AGENT_NAMES.DATA_VERIFICATION,
  AGENT_NAMES.COMPLETENESS_VERIFICATION,
  AGENT_NAMES.STYLE_VERIFICATION,
  AGENT_NAMES.HARDCODES_VERIFICATION,
  AGENT_NAMES.BALANCES_VERIFICATION,
  AGENT_NAMES.CITATION_AUDITING,
];

export type AgentName = (typeof AGENT_NAMES)[keyof typeof AGENT_NAMES];
