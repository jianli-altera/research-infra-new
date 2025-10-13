import { z } from "zod";
import { createEnv } from "./createEnv";

export const env = createEnv({
  serverSchema: z.object({
    // Database configuration for grading storage
    GCP_DB_HOST: z.string().optional(),
    GCP_DB_PASSWORD: z.string().optional(),
  }),
  clientSchema: z.object({
    // Modal API endpoint for benchmark data
    NEXT_PUBLIC_MODAL_API_BASE_URL: z
      .string()
      .default(
        "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run",
      ),
  }),
  runtimeEnv: {
    GCP_DB_HOST: process.env.GCP_DB_HOST,
    GCP_DB_PASSWORD: process.env.GCP_DB_PASSWORD,
    NEXT_PUBLIC_MODAL_API_BASE_URL: process.env.NEXT_PUBLIC_MODAL_API_BASE_URL,
  },
});
