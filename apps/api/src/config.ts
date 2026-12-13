export interface ApiConfig {
  port: number;
  dataDir: string;
  maxPromptLength: number;
  maxTokensLimit: number;
  logLevel: string;
}

function parsePositiveInt(value: string | undefined, fallback: number): number {
  if (value === undefined || value === "") {
    return fallback;
  }
  const parsed = Number.parseInt(value, 10);
  if (!Number.isFinite(parsed) || parsed < 1) {
    throw new Error(`Invalid numeric config value: ${value}`);
  }
  return parsed;
}

/** Load API configuration from environment variables. */
export function loadConfig(env: NodeJS.ProcessEnv = process.env): ApiConfig {
  return {
    port: parsePositiveInt(env.PORT, 3000),
    dataDir: env.DATA_DIR?.trim() || "./data",
    maxPromptLength: parsePositiveInt(env.MAX_PROMPT_LENGTH, 4096),
    maxTokensLimit: parsePositiveInt(env.MAX_TOKENS_LIMIT, 2048),
    logLevel: env.LOG_LEVEL?.trim() || "info",
  };
}