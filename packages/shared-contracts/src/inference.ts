import type { JobStatus } from "./job-status";

/** Body for POST /api/v1/inference */
export interface InferenceRequest {
  prompt: string;
  maxTokens: number;
}

/** Immediate response after enqueueing a job */
export interface InferenceSubmitResponse {
  jobId: string;
  status: "QUEUED";
  createdAt: string;
}

/** Persisted job record (local JSON file / future DynamoDB item) */
export interface JobRecord {
  jobId: string;
  prompt: string;
  maxTokens: number;
  status: JobStatus;
  createdAt: string;
  startedAt: string | null;
  completedAt: string | null;
  result: string | null;
  error: string | null;
  ownerId: string | null;
  leaseExpiresAt: string | null;
}

/** GET /api/v1/jobs/:jobId */
export interface JobStatusResponse {
  jobId: string;
  status: JobStatus;
  createdAt: string;
  startedAt: string | null;
  completedAt: string | null;
  error: string | null;
}

/** GET /api/v1/jobs/:jobId/result when COMPLETED */
export interface JobResultResponse {
  jobId: string;
  status: "COMPLETED";
  result: string;
  completedAt: string;
}
