import type { JobRecord, JobStatus } from "@sgig/shared-contracts";

/** Fields required to create a new QUEUED job. */
export interface CreateJobInput {
  jobId: string;
  prompt: string;
  maxTokens: number;
  createdAt?: string;
}

/** Partial update applied to an existing job record. */
export interface JobUpdate {
  status?: JobStatus;
  startedAt?: string | null;
  completedAt?: string | null;
  result?: string | null;
  error?: string | null;
  ownerId?: string | null;
  leaseExpiresAt?: string | null;
}

/**
 * Replaceable job persistence. Phase 1: LocalFileJobRepository.
 * Later: DynamoDB (or similar) without changing callers.
 */
export interface JobRepository {
  create(input: CreateJobInput): Promise<JobRecord>;
  get(jobId: string): Promise<JobRecord | null>;
  update(jobId: string, patch: JobUpdate): Promise<JobRecord>;
}
