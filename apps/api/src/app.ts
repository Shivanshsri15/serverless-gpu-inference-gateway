import express from "express";
import pino from "pino";
import pinoHttp from "pino-http";
import type { Queue } from "@sgig/queue";
import type { JobRepository } from "@sgig/storage";
import type { ApiConfig } from "./config";
import {
  createInferenceRoutes,
  errorMiddleware,
} from "./routes/v1/inference-routes";
import { InferenceService } from "./services/inference-service";

export interface CreateAppDeps {
  config: ApiConfig;
  jobRepository: JobRepository;
  queue: Queue;
  logger?: pino.Logger;
}

export function createApp(deps: CreateAppDeps) {
  const logger = deps.logger ?? pino({ level: deps.config.logLevel });
  const inferenceService = new InferenceService(
    deps.jobRepository,
    deps.queue,
  );

  const app = express();
  app.use(express.json({ limit: "1mb" }));
  app.use(pinoHttp({ logger }));

  app.get("/health", (_req, res) => {
    res.status(200).json({ status: "ok" });
  });

  app.use(
    "/api/v1",
    createInferenceRoutes({
      config: deps.config,
      inferenceService,
    }),
  );

  app.use(errorMiddleware);

  return app;
}