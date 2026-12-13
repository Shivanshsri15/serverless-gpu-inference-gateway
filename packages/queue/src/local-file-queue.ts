import {
  open,
  mkdir,
  readdir,
  readFile,
  unlink,
  writeFile,
  type FileHandle,
} from "node:fs/promises";
import path from "node:path";
import { randomUUID } from "node:crypto";
import type { QueueMessage } from "@sgig/shared-contracts";
import type { DequeuedMessage, Queue } from "./queue";

interface StoredQueueMessage extends QueueMessage {
  enqueuedAt: string;
}

/**
 * Filesystem FIFO under `{dataDir}/queue/`:
 *   pending/     → waiting to be claimed
 *   processing/  → claimed by a worker
 *   failed/      → permanently failed (Phase 1: no auto-retry)
 *
 * Claim uses exclusive create (`wx`) in processing/, then deletes the pending
 * file. That is reliable on Windows where concurrent rename races are weak.
 */
export class LocalFileQueue implements Queue {
  private readonly pendingDir: string;
  private readonly processingDir: string;
  private readonly failedDir: string;

  constructor(dataDir: string) {
    const queueRoot = path.join(dataDir, "queue");
    this.pendingDir = path.join(queueRoot, "pending");
    this.processingDir = path.join(queueRoot, "processing");
    this.failedDir = path.join(queueRoot, "failed");
  }

  async enqueue(message: QueueMessage): Promise<void> {
    if (!message.jobId) {
      throw new Error("QueueMessage.jobId is required");
    }

    await this.ensureDirs();

    const enqueuedAt = new Date().toISOString();
    const fileName = `${toSortableTimestamp(enqueuedAt)}_${message.jobId}_${randomUUID().slice(0, 8)}.json`;
    const filePath = path.join(this.pendingDir, fileName);

    const stored: StoredQueueMessage = {
      jobId: message.jobId,
      enqueuedAt,
    };

    await writeFile(filePath, `${JSON.stringify(stored, null, 2)}\n`, "utf8");
  }

  async dequeue(): Promise<DequeuedMessage | null> {
    await this.ensureDirs();

    const pending = (await readdir(this.pendingDir))
      .filter((name) => name.endsWith(".json"))
      .sort();

    for (const fileName of pending) {
      const pendingPath = path.join(this.pendingDir, fileName);
      const processingPath = path.join(this.processingDir, fileName);

      let claim: FileHandle | undefined;
      try {
        // Exclusive create: only one worker can claim this receiptHandle.
        claim = await open(processingPath, "wx");
      } catch (err) {
        if (isExistOrBusy(err)) {
          continue;
        }
        throw err;
      }

      try {
        let raw: string;
        try {
          raw = await readFile(pendingPath, "utf8");
        } catch (err) {
          if (isNotFound(err)) {
            await claim.close().catch(() => undefined);
            await unlink(processingPath).catch(() => undefined);
            continue;
          }
          throw err;
        }

        await claim.writeFile(raw, "utf8");
        await claim.close();
        claim = undefined;

        try {
          await unlink(pendingPath);
        } catch (err) {
          // Lost the race after creating the claim file — roll back.
          await unlink(processingPath).catch(() => undefined);
          if (isNotFound(err) || isExistOrBusy(err)) {
            continue;
          }
          throw err;
        }

        const stored = JSON.parse(raw) as StoredQueueMessage;
        return {
          receiptHandle: fileName,
          body: { jobId: stored.jobId },
        };
      } catch (err) {
        if (claim) {
          await claim.close().catch(() => undefined);
        }
        await unlink(processingPath).catch(() => undefined);
        throw err;
      }
    }

    return null;
  }

  async ack(receiptHandle: string): Promise<void> {
    const fileName = this.assertSafeHandle(receiptHandle);
    const processingPath = path.join(this.processingDir, fileName);

    try {
      await unlink(processingPath);
    } catch (err) {
      if (isNotFound(err)) {
        throw new Error(`Unknown or already acked receiptHandle: ${fileName}`);
      }
      throw err;
    }
  }

  async fail(receiptHandle: string, reason?: string): Promise<void> {
    await this.ensureDirs();

    const fileName = this.assertSafeHandle(receiptHandle);
    const processingPath = path.join(this.processingDir, fileName);
    const failedPath = path.join(this.failedDir, fileName);

    let raw: string;
    try {
      raw = await readFile(processingPath, "utf8");
    } catch (err) {
      if (isNotFound(err)) {
        throw new Error(`Unknown or already failed receiptHandle: ${fileName}`);
      }
      throw err;
    }

    const stored = JSON.parse(raw) as StoredQueueMessage & { failReason?: string };
    if (reason) {
      stored.failReason = reason;
    }

    await writeFile(failedPath, `${JSON.stringify(stored, null, 2)}\n`, "utf8");
    await unlink(processingPath);
  }

  private async ensureDirs(): Promise<void> {
    await Promise.all([
      mkdir(this.pendingDir, { recursive: true }),
      mkdir(this.processingDir, { recursive: true }),
      mkdir(this.failedDir, { recursive: true }),
    ]);
  }

  private assertSafeHandle(receiptHandle: string): string {
    if (
      !receiptHandle ||
      receiptHandle.includes("..") ||
      receiptHandle.includes("/") ||
      receiptHandle.includes("\\") ||
      !receiptHandle.endsWith(".json")
    ) {
      throw new Error(`Invalid receiptHandle: ${receiptHandle}`);
    }
    return receiptHandle;
  }
}

function toSortableTimestamp(iso: string): string {
  return iso.replace(/[:.]/g, "-");
}

function isNotFound(err: unknown): boolean {
  return (
    typeof err === "object" &&
    err !== null &&
    "code" in err &&
    (err as { code: string }).code === "ENOENT"
  );
}

function isExistOrBusy(err: unknown): boolean {
  if (typeof err !== "object" || err === null || !("code" in err)) {
    return false;
  }
  const code = (err as { code: string }).code;
  // EEXIST: another worker already claimed. EPERM/EACCES: Windows lock races.
  return code === "EEXIST" || code === "EPERM" || code === "EACCES";
}
