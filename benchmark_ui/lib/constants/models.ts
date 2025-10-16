import { PlanType } from './plan-info';

/**
 * Model name constants for Anthropic Claude models
 * See https://ai-sdk.dev/docs/foundations/providers-and-models#model-capabilities
 * and vercel-ai-client.ts for more details
 */
export const MODEL_NAMES = {
  OPUS41: 'claude-opus-4-1-20250805', // max-mode plan
  OPUS4: 'claude-opus-4-20250514', // max-mode plan
  SONNET4: 'claude-sonnet-4-20250514',
  SONNET45: 'claude-sonnet-4-5-20250929', // pro plan
  HAIKU45: 'claude-haiku-4-5-20251001',
  GPT4O_MINI: 'gpt-4o-mini',
  GPT41: 'gpt-4.1',
  GPT5: 'gpt-5',
  GEMINI_FLASH: 'gemini-2.5-flash',
  GEMINI_PRO: 'gemini-2.5-pro',
  GPTO3_MINI: 'gpt-o3-mini'
} as const;

// All model names for comprehensive display name mapping
export type ValidModelName = (typeof MODEL_NAMES)[keyof typeof MODEL_NAMES];

// Core application models
export const DEFAULT_MODEL: ValidModelName = MODEL_NAMES.SONNET45;
export const SPEED_ACTION_MODEL: ValidModelName = MODEL_NAMES.SONNET45;
export const BACKUP_MODEL: ValidModelName = MODEL_NAMES.SONNET45;

// Agent-specific models
export const FILE_PERCEPTION_MODEL: ValidModelName = MODEL_NAMES.SONNET45;
export const FEATURIZATION_MODEL: ValidModelName = MODEL_NAMES.OPUS41;
export const CITATION_MAPPING_MODEL: ValidModelName = MODEL_NAMES.OPUS41;
export const ENHANCE_PROMPT_MODEL: ValidModelName = MODEL_NAMES.SONNET45;

// Context management and summarization models
export const CONTEXT_SUMMARIZATION_MODEL: ValidModelName = MODEL_NAMES.GEMINI_FLASH;
export const EXECUTION_SUMMARY_MODEL: ValidModelName = MODEL_NAMES.GPT41;
export const ERROR_SUMMARIZATION_MODEL: ValidModelName = MODEL_NAMES.GEMINI_FLASH;

// Selector models
export const TOOL_SELECTOR_MODEL: ValidModelName = MODEL_NAMES.SONNET45;
export const PROOFREAD_SELECTOR_MODEL: ValidModelName = MODEL_NAMES.GEMINI_FLASH;
export const DOMAIN_SELECTOR_MODEL: ValidModelName = MODEL_NAMES.GEMINI_FLASH;

// Misc models
export const BEAUTIFY_MARKDOWN_MODEL: ValidModelName = MODEL_NAMES.SONNET45;

// Plan to model mapping
export const PLAN_MODEL_MAPPING: Record<PlanType, ModelName> = {
  pro: MODEL_NAMES.SONNET45,
  max: MODEL_NAMES.SONNET45
};

/**
 * Comprehensive display names for all models
 */
export const MODEL_DISPLAY_NAMES: Record<ValidModelName, string> = {
  [MODEL_NAMES.OPUS41]: 'Claude Opus 4.1',
  [MODEL_NAMES.OPUS4]: 'Claude Opus 4',
  [MODEL_NAMES.SONNET4]: 'Claude Sonnet 4',
  [MODEL_NAMES.SONNET45]: 'Claude Sonnet 4.5',
  [MODEL_NAMES.HAIKU45]: 'Claude Haiku 4.5',
  [MODEL_NAMES.GPT4O_MINI]: 'GPT-4o Mini',
  [MODEL_NAMES.GPT41]: 'GPT-4.1',
  [MODEL_NAMES.GPT5]: 'GPT-5',
  [MODEL_NAMES.GEMINI_FLASH]: 'Gemini 2.5 Flash',
  [MODEL_NAMES.GEMINI_PRO]: 'Gemini 2.5 Pro',
  [MODEL_NAMES.GPTO3_MINI]: 'GPT-O3 Mini'
};

export const PROVIDER_NAMES = {
  ANTHROPIC: 'anthropic',
  VERTEX: 'vertex'
} as const;

export type ProviderName = (typeof PROVIDER_NAMES)[keyof typeof PROVIDER_NAMES];

export type ModelName = (typeof MODEL_NAMES)[keyof typeof MODEL_NAMES];

/**
 * Check if a model is max-mode (Opus or GPT-5)
 */
export const isMaxModeModel = (model: string): boolean => {
  return model === MODEL_NAMES.OPUS41 || model === MODEL_NAMES.GPT5;
};

export const isOpenAIModel = (model: string): boolean => {
  return (
    model === MODEL_NAMES.GPT4O_MINI ||
    model === MODEL_NAMES.GPT5 ||
    model === MODEL_NAMES.GPTO3_MINI ||
    model === MODEL_NAMES.GPT41
  );
};

export const isGeminiModel = (model: string): boolean => {
  return model === MODEL_NAMES.GEMINI_FLASH || model === MODEL_NAMES.GEMINI_PRO;
};

// Comma separated list of beta headers passed in 'anthropic-beta' header
// See https://docs.anthropic.com/en/docs/about-claude/models/overview#model-comparison-table
// See https://docs.anthropic.com/en/api/beta-headers
export const ANTHROPIC_BETA_HEADERS = {
  ANTHROPIC_BETA_HEADER_SONNET_CONTEXT_1M: 'context-1m-2025-08-07'
};
