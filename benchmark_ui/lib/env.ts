import { z } from 'zod';
import { createEnv } from './createEnv';

export const env = createEnv({
  serverSchema: z.object({
    // Add server-only env vars here if needed
  }),
  clientSchema: z.object({
    // Modal API endpoint for benchmark data
    NEXT_PUBLIC_MODAL_API_BASE_URL: z
      .string()
      .default('https://shortcut-longdev--shortcut-runner-benchmark-api.modal.run')
  }),
  runtimeEnv: {
    NEXT_PUBLIC_MODAL_API_BASE_URL: process.env.NEXT_PUBLIC_MODAL_API_BASE_URL
  }
});
