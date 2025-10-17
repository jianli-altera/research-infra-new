/**
 * Unified data structure for both Shortcut and Longcut benchmarks
 * Agnostic naming that preserves hierarchical structure
 */

// ---- Supporting Types ----

export interface ProgrammaticScore {
  run_id: string;
  original_item_id: string;
  item_id: string;
  trial_number: number;
  score: number;
  timestamp: string;
  execution_time_ms?: number;
  verification_type: string;
  ranges_compared?: any[];
  metadata?: {
    output_file?: string;
    input_file?: string;
    verification_method?: string;
    test_id?: string;
    [key: string]: any;
  };
}

export interface ModelMessage {
  role: 'system' | 'user' | 'assistant' | string;
  content: string;
  timestamp?: string;
}

export interface NetworkTraceEntry {
  request_url: string;
  method: string;
  status: number;
  duration_ms: number;
  payload?: any;
  response?: any;
}

// ---- Core Unified Types ----

/**
 * UnifiedVerification - Represents a single verification attempt
 * Maps to: Shortcut VerificationResult | Longcut LongcutVerifyHttp
 */
export interface UnifiedVerification {
  id: string; // verify_id or derived key
  index?: number; // verification_number or verify_index
  timestamp?: string;
  modal_url?: string | null;
  share_link?: string | null;
  output_file?: string | null;
  metadata_file?: string | null;

  // ---- State ----
  state?:
    | 'RUNNING'
    | 'SUCCESS'
    | 'FAILED'
    | 'CRASHED'
    | 'running'
    | 'completed'
    | 'error'
    | 'verifying'
    | 'cancelled';
  success?: boolean | null;

  // ---- Scoring ----
  score?: number | null; // programmatic
  reason?: string | null;
  programmatic?: boolean | null;
  golden_score?: number | null; // manual
  golden_reason?: string | null;
  console_errors?: string[] | null;
  metadata?: Record<string, any>; // Additional metadata
}

/**
 * UnifiedItem - Represents a single execution/trial
 * Maps to: Shortcut TaskResult | Longcut LongcutRunHttp
 */
export interface UnifiedItem {
  id: string; // task_id, run_id, etc.
  index?: number; // run_index or derived number
  timestamp?: string;

  // ---- State ----
  state?:
    | 'RUNNING'
    | 'SUCCESS'
    | 'FAILED'
    | 'CRASHED'
    | 'running'
    | 'completed'
    | 'error'
    | 'verifying'
    | 'cancelled';
  success?: boolean | null;

  // ---- Files & Links ----
  output_file?: string | null;
  result_json_path?: string | null;
  video_file?: string | null;
  share_link?: string | null;
  modal_url?: string | null;

  // ---- Diagnostics ----
  error?: string | null;
  console_errors?: string[] | null;
  total_time_ms?: number | null;

  // ---- Verifications ----
  verifications?: UnifiedVerification[];
  verification_results?: Array<{
    verification_number: number;
    golden_score?: number | null;
    golden_reason?: string | null;
    share_link?: string | null;
    timestamp?: string | null;
    execution_time_ms?: number | null;
    ranges_compared?: any[];
    metadata?: Record<string, any>;
    [key: string]: any;
  }>; // Raw verification results from backend - programmatic scores when golden_score and golden_reason are present
  num_verification_runs?: number | null;

  // ---- Scoring ----
  programmatic_score?: ProgrammaticScore | null;
  programmatic_scores?: ProgrammaticScore[] | null; // Array of programmatic scores from API

  // ---- Optional Conversation & Network Trace ----
  conversation_parts?: ModelMessage[] | null;
  network_trace?: NetworkTraceEntry[] | null;
}

/**
 * UnifiedGroup - Represents a collection of related items
 * Maps to: Shortcut "task" (all runs of same task) | Longcut TaskGroupHttp
 */
export interface UnifiedGroup {
  id: string; // task_id or group_id
  timestamp?: string;
  modal_url?: string | null;

  // ---- Aggregates ----
  total_items?: number; // Shortcut: number of runs
  total_validations?: number; // Longcut: number of verifications

  // ---- Children ----
  items: UnifiedItem[]; // Represents tasks (Shortcut) or runs (Longcut)
}

/**
 * UnifiedRun - Top-level container for an entire benchmark run
 * Maps to: Shortcut BenchmarkRun | Longcut benchmark session
 */
export interface UnifiedRun {
  // ---- Identification ----
  id: string; // run_id or benchmark_id
  kind?: 'shortcut' | 'longcut' | 'external';
  timestamp?: string;

  // ---- Context ----
  target_url?: string | null; // Website, API, or resource under test
  api_url?: string | null;
  pr_link?: string | null;
  modal_url?: string | null;

  // ---- Aggregates ----
  total_items?: number; // total_tasks or total_runs
  completed_items?: number;
  failed_items?: number;
  running_items?: number;
  verifying_items?: number;
  cancelled_items?: number;
  total_validations?: number; // total_vals, etc.

  // ---- Hierarchical Data ----
  groups: UnifiedGroup[]; // Both Shortcut "tasks" and Longcut "task_groups" fit here

  // ---- Scoring ----
  programmatic_score?: ProgrammaticScore | null;
  average_programmatic_score?: number | null;

  // ---- Metadata ----
  meta?: Record<string, any>;
}

// ---- Helper Types for UI ----

export type UnifiedState = UnifiedItem['state'];

export interface UnifiedCardProps {
  data: UnifiedRun | UnifiedGroup | UnifiedItem | UnifiedVerification;
  level: 'run' | 'group' | 'item' | 'verification';
  expanded?: boolean;
  onToggle?: () => void;
}

// ---- Conversion Helpers (Type definitions only) ----

export interface UnifiedConverters {
  fromShortcut: (data: any) => UnifiedRun;
  fromLongcut: (data: any) => UnifiedRun;
  toShortcut: (unified: UnifiedRun) => any;
  toLongcut: (unified: UnifiedRun) => any;
}
