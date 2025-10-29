import { env } from '@/lib/env';
import type { ModelMessage } from 'ai'; // Import from Vercel AI SDK

export interface VerificationResult {
  verification_number: number;
  golden_score: number | null;
  golden_reason: string | null;
  success: boolean;
  modal_url: string | null;
  share_link: string;
  console_errors: string[] | null;
}

// Network trace types
export interface NetworkTraceRequest {
  type: 'request';
  timestamp: number;
  url: string;
  method: string;
  resource_type: string;
  headers?: Record<string, string> | null; // Only included for API calls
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
  } | null; // Only included for API calls
}

export type NetworkTraceEntry = NetworkTraceRequest | NetworkTraceResponse;

// Add new type for VercelLoop timing
export interface VercelLoopTiming {
  elapsed: number; // Elapsed time in seconds
  delta: number; // Delta time since last log
  message: string; // Log message
  step?: number; // Optional step number
}

export interface ProgrammaticScore {
  run_id: string;
  original_task_id: string;
  task_id: string;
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

export interface AgenticAnalysis {
  benchmark_run_id: string;
  task_id: string;
  trace_ids: string[] | null;
  created_at: string;
  updated_at: string;
  analysis: string;
}

export interface TaskResult {
  task_id: string;
  status: 'running' | 'completed' | 'error' | 'verifying' | 'cancelled';
  success: boolean | null;
  output_file: string | null;
  total_time_ms: number;
  error: string | null;
  video_file: string | null;
  share_link: string;
  modal_url?: string | null;
  golden_score?: number | null; // DEPRECATED - kept for backwards compat
  golden_reason?: string | null; // DEPRECATED - kept for backwards compat
  console_errors?: string[] | null;
  result_json_path?: string | null;
  verification_results?: VerificationResult[] | null; // NEW field
  num_verification_runs?: number; // NEW field
  programmatic_score?: ProgrammaticScore | null; // NEW field for programmatic scores
  programmatic_scores?: ProgrammaticScore[] | null; // NEW field for programmatic scores array
  conversation_parts?: ModelMessage[]; // Using the Vercel AI SDK type
  network_trace?: NetworkTraceEntry[]; // Properly typed network trace
  vercel_loop_timings?: VercelLoopTiming[]; // Add this new field
}

export interface BenchmarkRun {
  run_id: string;
  type?: 'shortcut' | 'external'; // Type discriminator
  timestamp?: string; // ISO timestamp for sorting
  target_url: string;
  pr_link: string;
  total_tasks: number;
  completed_tasks: number;
  failed_tasks: number;
  running_tasks: number;
  verifying_tasks?: number; // NEW field
  cancelled_tasks?: number; // NEW field
  tasks: TaskResult[];
  metadata?: Record<string, any>;
  average_programmatic_score?: number | null;
}

export interface LongcutBenchmarkRunHttp {
  timestamp: string;
  modal_url: string;
  api_url: string;
  type?: 'longcut' | 'external'; // Type discriminator

  benchmark_id: string;
  total_runs: number;
  total_vals: number;
  completed_runs: number;
  failed_runs: number;
  running_runs: number;
  verifying_runs: number;
  task_groups?: LongcutTaskGroupHttp[]; // Optional - loaded on demand for performance
  metadata?: Record<string, any>;
  average_programmatic_score?: number | null;
}

export interface LongcutTaskGroupHttp {
  timestamp: string;
  modal_url: string;

  task_id: string;
  total_runs: number;
  total_vals: number;
  runs: LongcutRunHttp[];
}

export interface LongcutRunHttp {
  timestamp: string;
  modal_url: string;

  state: 'RUNNING' | 'SUCCESS' | 'FAILED' | 'CRASHED';
  run_id: string;
  run_index: number;
  output_file: string;
  metadata_file: string;

  total_vfs: number;
  vfs: LongcutVerifyHttp[];
}

export interface LongcutVerifyHttp {
  timestamp: string;
  modal_url: string;

  state: 'RUNNING' | 'SUCCESS' | 'FAILED' | 'CRASHED';
  verify_id: string;
  verify_index: number;
  share_link?: string;
  output_file: string;
  metadata_file: string;
  score?: number | null;
  reason?: string | null;
  programmatic?: boolean;
}

export interface TestCase {
  task_id: string;
  user_query: string;
  initial_file: string;
  reference_file?: string;
  supplementary_files?: string[];
  golden_query?: string;
  golden_diff?: string;
  tags?: string[];
  metadata?: {
    username?: string;
    [key: string]: any;
  };
}

export interface EditFormData {
  userQuery: string;
  goldenQuery: string;
  initialFile: File | null;
  supplementaryFiles: File[];
  goldenFile: File | null;
  tags: string[];
}

export interface ModalFunctionStats {
  backlog: number;
  num_total_runners: number;
}

export interface ModalFunctionDetailsResponse {
  functions: Record<string, ModalFunctionStats>;
  errors?: Record<string, string>;
  status?: string; // Optional status field for SSE control messages (e.g., 'closed')
}

export interface CreatorsResponse {
  creators: string[];
}

export interface AgentServerUrlsResponse {
  agent_server_urls: string[];
}

export const MODAL_API_BASE_URL = env.NEXT_PUBLIC_MODAL_API_BASE_URL;
