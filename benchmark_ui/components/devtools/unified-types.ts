import { env } from '@/lib/env';
import type { ModelMessage } from 'ai'; // Import from Vercel AI SDK

// ============================================================================
// UNIFIED INTERFACE - Agnostic schema for both Shortcut and Longcut
// ============================================================================

// 🧪 UnifiedVerification - Represents individual verification results
export interface UnifiedVerification {
  id: string;                                // verify_id or derived key
  index?: number;                            // verification_number or verify_index
  timestamp?: string;
  modal_url?: string | null;
  share_link?: string | null;
  output_file?: string | null;
  metadata_file?: string | null;

  // ---- State ----
  state?: 'RUNNING' | 'SUCCESS' | 'FAILED' | 'CRASHED' |
           'running' | 'completed' | 'error' | 'verifying';
  success?: boolean | null;

  // ---- Scoring ----
  score?: number | null;                     // programmatic
  reason?: string | null;
  programmatic?: boolean | null;
  golden_score?: number | null;              // manual
  golden_reason?: string | null;
  console_errors?: string[] | null;
}

// ⚙️ UnifiedItem - Represents tasks (Shortcut) or runs (Longcut)
export interface UnifiedItem {
  id: string;                                // task_id, run_id, etc.
  index?: number;                            // run_index or derived number
  timestamp?: string;

  // ---- State ----
  state?: 'RUNNING' | 'SUCCESS' | 'FAILED' | 'CRASHED' |
           'running' | 'completed' | 'error' | 'verifying';
  success?: boolean | null;

  // ---- Files & Links ----
  output_file?: string | null;
  metadata_file?: string | null;
  video_file?: string | null;
  share_link?: string | null;
  modal_url?: string | null;

  // ---- Diagnostics ----
  error?: string | null;
  console_errors?: string[] | null;
  total_time_ms?: number | null;

  // ---- Verifications ----
  verifications?: UnifiedVerification[];
  num_verification_runs?: number | null;

  // ---- Scoring ----
  programmatic_score?: ProgrammaticScore | null;

  // ---- Optional Conversation & Network Trace ----
  conversation_parts?: ModelMessage[] | null;
  network_trace?: NetworkTraceEntry[] | null;
}

// 🧱 UnifiedGroup - Represents task groups (Longcut) or single group (Shortcut)
export interface UnifiedGroup {
  id: string;                                // task_id or group_id
  timestamp?: string;
  modal_url?: string | null;

  // ---- Aggregates ----
  total_items?: number;                      // Shortcut: number of items
  total_validations?: number;                // Longcut: number of verifications

  // ---- Children ----
  items: UnifiedItem[];                      // Represents tasks (Shortcut) or runs (Longcut)
}

// 🧩 UnifiedRun - Top-level run container
export interface UnifiedRun {
  // ---- Identification ----
  id: string;                                // run_id or benchmark_id
  kind?: 'shortcut' | 'longcut' | 'external';
  timestamp?: string;

  // ---- Context ----
  target_url?: string | null;                // Website, API, or resource under test
  api_url?: string | null;
  pr_link?: string | null;
  modal_url?: string | null;

  // ---- Aggregates ----
  total_items?: number;                      // total_tasks or total_runs
  completed_items?: number;
  failed_items?: number;
  running_items?: number;
  verifying_items?: number;
  total_validations?: number;                // total_vals, etc.

  // ---- Hierarchical Data ----
  groups: UnifiedGroup[];                    // Both Shortcut "tasks" and Longcut "task_groups" fit here

  // ---- Scoring ----
  programmatic_score?: ProgrammaticScore | null;

  // ---- Metadata ----
  meta?: Record<string, any>;
}

// ============================================================================
// SUPPORTING TYPES
// ============================================================================

// 💬 ModelMessage - For conversation parts (imported from AI SDK)
// Note: Using AI SDK's ModelMessage type for compatibility

// 🌐 NetworkTraceEntry - For network trace data
export interface NetworkTraceRequest {
  type: 'request';
  timestamp: number;
  url: string;
  method: string;
  resource_type: string;
  headers?: Record<string, string> | null;
}

export interface NetworkTraceResponse {
  type: 'response';
  timestamp: number;
  url: string;
  status: number;
  status_text: string;
  headers?: {
    'content-type'?: string;
    'content-length'?: string;
  } | null;
}

export type NetworkTraceEntry = NetworkTraceRequest | NetworkTraceResponse;

// 🧮 ProgrammaticScore - For scoring data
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

// Add new type for VercelLoop timing
export interface VercelLoopTiming {
  elapsed: number; // Elapsed time in seconds
  delta: number; // Delta time since last log
  message: string; // Log message
  step?: number; // Optional step number
}

// ============================================================================
// CONSTANTS
// ============================================================================

export const MODAL_API_BASE_URL = env.NEXT_PUBLIC_MODAL_API_BASE_URL;
