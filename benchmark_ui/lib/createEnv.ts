import { z } from "zod";

interface CreateEnvConfig<
  TServer extends z.ZodObject<any>,
  TClient extends z.ZodObject<any>,
> {
  serverSchema: TServer;
  clientSchema: TClient;
  runtimeEnv: Record<string, string | undefined>;
}

export function createEnv<
  TServer extends z.ZodObject<any>,
  TClient extends z.ZodObject<any>,
>(config: CreateEnvConfig<TServer, TClient>) {
  const { serverSchema, clientSchema, runtimeEnv } = config;

  const isServer = typeof window === "undefined";

  // Merge all schemas
  const allSchemas = z.object({
    ...serverSchema.shape,
    ...clientSchema.shape,
  });

  // Parse and validate
  const parsed = allSchemas.safeParse(runtimeEnv);

  if (!parsed.success) {
    console.error(
      "❌ Invalid environment variables:",
      parsed.error.flatten().fieldErrors,
    );
    throw new Error("Invalid environment variables");
  }

  type EnvData = z.infer<TServer> & z.infer<TClient>;

  // Create proxy to restrict access
  return new Proxy(parsed.data as EnvData, {
    get(target: EnvData, prop: string | symbol): any {
      if (typeof prop !== "string") return undefined;

      // On the client, block access to server-only vars
      if (!isServer && prop in serverSchema.shape) {
        throw new Error(
          `❌ Attempted to access server-side environment variable '${prop}' on the client`,
        );
      }

      return target[prop as keyof EnvData];
    },
  }) as EnvData;
}
