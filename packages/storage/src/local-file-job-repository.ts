import { mkdir, readFile, rename, unlink, writeFile } from "node:fs/promises";
import path from "node:path";
import type { JobRecord } from "@sgig/shared-contracts";
import type {
  CreateJobInput,
  JobRepository,
  JobUpdate,
} from "./job-repository";

/**
 * One JSON file per job under `{dataDir}/jobs/{jobId}.json`.
 * Writes use temp-file + rename for crash-safer updates.
 */
export class LocalFileJobRepository implements JobRepository {
  private readonly jobsDir: string;

  constructor(dataDir: string) {
    this.jobsDir = path.join(dataDir, "jobs");
  }

  async create(input: CreateJobInput): Promise<JobRecord> {
    await this.ensureJobsDir();

    const filePath = this.jobPath(input.jobId);
    if (await this.exists(filePath)) {
      throw new Error(`Job already exists: ${input.jobId}`);
    }

    const record: JobRecord = {
      jobId: input.jobId,
      prompt: input.prompt,
      maxTokens: input.maxTokens,
      status: "QUEUED",
      createdAt: input.createdAt ?? new Date().toISOString(),
      startedAt: null,
      completedAt: null,
      result: null,
      error: null,
      ownerId: null,
      leaseExpiresAt: null,
    };

    await this.writeAtomic(filePath, record);
    return record;
  }

  async get(jobId: string): Promise<JobRecord | null> {
    await this.ensureJobsDir();

    const filePath = this.jobPath(jobId);
    try {
      const raw = await readFile(filePath, "utf8");
      return JSON.parse(raw) as JobRecord;
    } catch (err) {
      if (isNotFound(err)) {
        return null;
      }
      throw err;
    }
  }

  async update(jobId: string, patch: JobUpdate): Promise<JobRecord> {
    const existing = await this.get(jobId);
    if (!existing) {
      throw new Error(`Job not found: ${jobId}`);
    }

    const updated: JobRecord = {
      ...existing,
      ...patch,
      jobId: existing.jobId,
      prompt: existing.prompt,
      maxTokens: existing.maxTokens,
      createdAt: existing.createdAt,
    };

    await this.writeAtomic(this.jobPath(jobId), updated);
    return updated;
  }

  private jobPath(jobId: string): string {
    if (!jobId || jobId.includes("..") || jobId.includes("/") || jobId.includes("\\")) {
      throw new Error(`Invalid jobId: ${jobId}`);
    }
    return path.join(this.jobsDir, `${jobId}.json`);
  }

  private async ensureJobsDir(): Promise<void> {
    await mkdir(this.jobsDir, { recursive: true });
  }

  private async exists(filePath: string): Promise<boolean> {
    try {
      await readFile(filePath);
      return true;
    } catch (err) {
      if (isNotFound(err)) {
        return false;
      }
      throw err;
    }
  }

  private async writeAtomic(filePath: string, record: JobRecord): Promise<void> {
    const tempPath = `${filePath}.${process.pid}.${Date.now()}.tmp`;
    const payload = `${JSON.stringify(record, null, 2)}\n`;

    try {
      await writeFile(tempPath, payload, "utf8");
      await rename(tempPath, filePath);
    } catch (err) {
      await unlink(tempPath).catch(() => undefined);
      throw err;
    }
  }
}

function isNotFound(err: unknown): boolean {
  return (
    typeof err === "object" &&
    err !== null &&
    "code" in err &&
    (err as { code: string }).code === "ENOENT"
  );
}
