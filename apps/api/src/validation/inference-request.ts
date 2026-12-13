import { z } from "zod";
import type { ApiConfig } from "../config";

export function createInferenceRequestSchema(config: Pick<ApiConfig, "maxPromptLength" | "maxTokensLimit">) {
  return z
    .object({
      prompt: z
        .string()
        .trim()
        .min(1, "prompt must not be empty")
        .max(config.maxPromptLength, `prompt exceeds maximum length of ${config.maxPromptLength}`),
      maxTokens: z
        .number({
          required_error: "maxTokens is required",
          invalid_type_error: "maxTokens must be a number",
        })
        .int("maxTokens must be an integer")
        .min(1, "maxTokens must be at least 1")
        .max(config.maxTokensLimit, `maxTokens exceeds limit of ${config.maxTokensLimit}`),
    })
    .strict();
}

export type ParsedInferenceRequest = z.infer<ReturnType<typeof createInferenceRequestSchema>>;