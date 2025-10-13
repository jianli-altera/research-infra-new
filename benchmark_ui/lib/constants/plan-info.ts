import { ModelName, PLAN_MODEL_MAPPING } from "./models";

/**
 * Centralized plan info and metadata
 * Single source of truth for all plan-related UI text
 */

export interface PlanInfo {
  label: string;
  tooltip: string;
  quotaDescription?: {
    pro: string;
    free: string;
  };
}

// Plan types for UI display
export type PlanType = "pro" | "max";

/**
 * Plan info for all plans
 */
export const PLAN_INFO: Record<PlanType, PlanInfo> = {
  pro: {
    label: "Pro",
    tooltip:
      "Smart and streamlined. Explores all angles while keeping outputs clear and concise.",
  },
  max: {
    label: "Max",
    tooltip:
      "Expansive and elaborate. Goes above and beyond to provide comprehensive and detailed outputs.",
    quotaDescription: {
      pro: "uses left today",
      free: "free messages left",
    },
  },
};

/**
 * Get display label for a plan type
 */
export function getPlanLabel(planType: PlanType): string {
  return PLAN_INFO[planType].label;
}

/**
 * Get tooltip text for a plan type
 */
export function getPlanTooltip(
  planType: PlanType,
  quotaInfo?: { remaining: number; total: number },
): string {
  const baseTooltip = PLAN_INFO[planType].tooltip;

  if (planType === "max" && quotaInfo) {
    const quotaText =
      quotaInfo.remaining > 0
        ? `${quotaInfo.remaining} ${PLAN_INFO[planType].quotaDescription?.pro || "uses remaining"}`
        : "Daily limit reached";
    return `${baseTooltip} ${quotaText}`;
  }

  return baseTooltip;
}

/**
 * Get the actual model name for a plan type.
 */
export function getModelForPlan(planType: PlanType): ModelName {
  return PLAN_MODEL_MAPPING[planType];
}

/**
 * Helper to get appropriate error message for quota exhaustion
 */
export function getQuotaExhaustedMessage(isPro: boolean): string {
  if (isPro) {
    return "You have used your 2 daily Max chats. Upgrade to Max for unlimited access.";
  }
  return "You have used your free Max messages. Upgrade to get more access.";
}
