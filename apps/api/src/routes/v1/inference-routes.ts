import type { NextFunction, Request, Response, Router } from "express";
import express from "express";
import { ZodError } from "zod";
import type { ApiConfig } from "../../config";
import type { InferenceService } from "../../services/inference-service";
import { createInferenceRequestSchema } from "../../validation/inference-request";

export interface InferenceRoutesDeps {
  config: Pick<ApiConfig, "maxPromptLength" | "maxTokensLimit">;
  inferenceService: InferenceService;
}

export function createInferenceRoutes(deps: InferenceRoutesDeps): Router {
  const router = express.Router();
  const schema = createInferenceRequestSchema(deps.config);

  router.post("/inference", async (req, res, next) => {
    try {
      const body = schema.parse(req.body);
      const response = await deps.inferenceService.submitInference(
        body.prompt,
        body.maxTokens,
      );
      res.status(201).json(response);
    } catch (err) {
      next(err);
    }
  });

  router.get("/jobs/:jobId", async (req, res, next) => {
    try {
      const jobId = String(req.params.jobId);
      const status = await deps.inferenceService.getJobStatus(jobId);
      if (!status) {
        res.status(404).json({ error: "Job not found" });
        return;
      }
      res.status(200).json(status);
    } catch (err) {
      next(err);
    }
  });

  router.get("/jobs/:jobId/result", async (req, res, next) => {
    try {
      const jobId = String(req.params.jobId);
      const outcome = await deps.inferenceService.getJobResult(jobId);

      switch (outcome.kind) {
        case "not_found":
          res.status(404).json({ error: "Job not found" });
          return;
        case "not_ready":
          res.status(202).json({
            jobId,
            status: outcome.status,
            message: "Result not ready yet",
          });
          return;
        case "failed":
          res.status(409).json({
            jobId,
            status: "FAILED",
            error: outcome.error,
          });
          return;
        case "ok":
          res.status(200).json(outcome.body);
          return;
        default: {
          const _exhaustive: never = outcome;
          throw new Error(`Unexpected result kind: ${String(_exhaustive)}`);
        }
      }
    } catch (err) {
      next(err);
    }
  });

  return router;
}

export function errorMiddleware(
  err: unknown,
  _req: Request,
  res: Response,
  next: NextFunction,
): void {
  if (res.headersSent) {
    next(err);
    return;
  }

  if (err instanceof ZodError) {
    res.status(400).json({
      error: "Validation failed",
      details: err.errors.map((e) => ({
        path: e.path.join("."),
        message: e.message,
      })),
    });
    return;
  }

  const message = err instanceof Error ? err.message : "Internal server error";
  res.status(500).json({ error: message });
}