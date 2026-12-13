import { randomUUID } from "node:crypto";
import type {
  InferenceSubmitResponse,
  JobRecord,
  JobResultResponse,
  JobStatusResponse,
} from "@sgig/shared-contracts";
import type { Queue } from "@sgig/queue";
import type { JobRepository } from "@sgig/storage";

export class InferenceService {
  constructor(
    private readonly jobRepository: JobRepository,
    private readonly queue: Queue,
  ) {}

  async submitInference(
    prompt: string,
    maxTokens: number,
  ): Promise<InferenceSubmitResponse> {
    const jobId = randomUUID();
    const createdAt = new Date().toISOString();

    await this.jobRepository.create({
      jobId,
      prompt,
      maxTokens,
      createdAt,
    });

    await this.queue.enqueue({ jobId });

    return {
      jobId,
      status: "QUEUED",
      createdAt,
    };
  }

  async getJobStatus(jobId: string): Promise<JobStatusResponse | null> {
    const job = await this.jobRepository.get(jobId);
    if (!job) {
      return null;
    }
    return toStatusResponse(job);
  }

  async getJobResult(
    jobId: string,
  ): Promise<
    | { kind: "ok"; body: JobResultResponse }
    | { kind: "not_found" }
    | { kind: "not_ready"; status: JobRecord["status"] }
    | { kind: "failed"; error: string }
  > {
    const job = await this.jobRepository.get(jobId);
    if (!job) {
      return { kind: "not_found" };
    }

    if (job.status === "COMPLETED") {
      return {
        kind: "ok",
        body: {
          jobId: job.jobId,
          status: "COMPLETED",
          result: job.result ?? "",
          completedAt: job.completedAt ?? new Date().toISOString(),
        },
      };
    }

    if (job.status === "FAILED") {
      return {
        kind: "failed",
        error: job.error ?? "Job failed",
      };
    }

    return { kind: "not_ready", status: job.status };
  }
}

function toStatusResponse(job: JobRecord): JobStatusResponse {
  return {
    jobId: job.jobId,
    status: job.status,
    createdAt: job.createdAt,
    startedAt: job.startedAt,
    completedAt: job.completedAt,
    error: job.error,
  };
}