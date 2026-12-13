import assert from "node:assert/strict";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, it } from "node:test";
import { LocalFileJobRepository } from "./local-file-job-repository";

describe("LocalFileJobRepository", () => {
  let dataDir: string;
  let repo: LocalFileJobRepository;

  beforeEach(async () => {
    dataDir = await mkdtemp(path.join(os.tmpdir(), "sgig-storage-"));
    repo = new LocalFileJobRepository(dataDir);
  });

  afterEach(async () => {
    await rm(dataDir, { recursive: true, force: true });
  });

  it("creates a QUEUED job with null result fields", async () => {
    const job = await repo.create({
      jobId: "job-1",
      prompt: "hello",
      maxTokens: 64,
      createdAt: "2026-01-01T00:00:00.000Z",
    });

    assert.equal(job.status, "QUEUED");
    assert.equal(job.prompt, "hello");
    assert.equal(job.maxTokens, 64);
    assert.equal(job.startedAt, null);
    assert.equal(job.completedAt, null);
    assert.equal(job.result, null);
    assert.equal(job.error, null);

    const onDisk = JSON.parse(
      await readFile(path.join(dataDir, "jobs", "job-1.json"), "utf8"),
    );
    assert.equal(onDisk.jobId, "job-1");
  });

  it("gets an existing job and returns null for missing jobs", async () => {
    await repo.create({
      jobId: "job-2",
      prompt: "prompt",
      maxTokens: 10,
    });

    const found = await repo.get("job-2");
    assert.ok(found);
    assert.equal(found.jobId, "job-2");

    assert.equal(await repo.get("missing"), null);
  });

  it("updates status and result fields without changing identity fields", async () => {
    await repo.create({
      jobId: "job-3",
      prompt: "original",
      maxTokens: 32,
      createdAt: "2026-01-01T00:00:00.000Z",
    });

    const updated = await repo.update("job-3", {
      status: "COMPLETED",
      startedAt: "2026-01-01T00:00:01.000Z",
      completedAt: "2026-01-01T00:00:02.000Z",
      result: "[PLACEHOLDER_INFERENCE] ok",
    });

    assert.equal(updated.status, "COMPLETED");
    assert.equal(updated.prompt, "original");
    assert.equal(updated.maxTokens, 32);
    assert.equal(updated.createdAt, "2026-01-01T00:00:00.000Z");
    assert.equal(updated.result, "[PLACEHOLDER_INFERENCE] ok");
  });

  it("rejects duplicate creates and updates for missing jobs", async () => {
    await repo.create({
      jobId: "job-4",
      prompt: "x",
      maxTokens: 1,
    });

    await assert.rejects(
      () =>
        repo.create({
          jobId: "job-4",
          prompt: "y",
          maxTokens: 1,
        }),
      /already exists/,
    );

    await assert.rejects(
      () => repo.update("missing", { status: "FAILED" }),
      /not found/,
    );
  });

  it("rejects unsafe jobIds", async () => {
    await assert.rejects(
      () =>
        repo.create({
          jobId: "../escape",
          prompt: "x",
          maxTokens: 1,
        }),
      /Invalid jobId/,
    );
  });
});
