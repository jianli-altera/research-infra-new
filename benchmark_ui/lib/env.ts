import { z } from 'zod';
import { createEnv } from './createEnv';

export const env = createEnv({
  serverSchema: z.object({
    // Database configuration for grading storage
    GCP_DB_HOST: z.string().optional(),
    GCP_DB_PASSWORD: z.string().optional(),
    // JWT secret for verifying tokens from Shortcut auth (required for production)
    JWT_SECRET_BACKEND_AUTH: z.string().optional()
  }),
  clientSchema: z.object({
    // Modal API endpoint for benchmark data
    NEXT_PUBLIC_MODAL_API_BASE_URL: z
      .string()
      .default('https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run'),
    // Shortcut auth URL for popup authentication (required for auth to work)
    NEXT_PUBLIC_SHORTCUT_AUTH_URL: z.string().optional()
  }),
  runtimeEnv: {
    GCP_DB_HOST: process.env.GCP_DB_HOST,
    GCP_DB_PASSWORD: process.env.GCP_DB_PASSWORD,
    JWT_SECRET_BACKEND_AUTH: process.env.JWT_SECRET_BACKEND_AUTH,
    NEXT_PUBLIC_MODAL_API_BASE_URL: process.env.NEXT_PUBLIC_MODAL_API_BASE_URL,
    NEXT_PUBLIC_SHORTCUT_AUTH_URL: process.env.NEXT_PUBLIC_SHORTCUT_AUTH_URL
  }
});
