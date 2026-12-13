import assert from "node:assert/strict";
import { mkdtemp, readdir, readFile, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, it } from "node:test";
import { LocalFileQueue } from "@sgig/queue";
import { LocalFileJobRepository } from "@sgig/storage";
import request from "supertest";
import type { ApiConfig } from "./config";
import { createApp } from "./app";

describe("API /api/v1", () => {
  let dataDir: string;
  let config: ApiConfig;

  beforeEach(async () => {
    dataDir = await mkdtemp(path.join(os.tmpdir(), "sgig-api-"));
    config = {
      port: 0,
      dataDir,
      maxPromptLength: 20,
      maxTokensLimit: 100,
      logLevel: "silent",
    };
  });

  afterEach(async () => {
    await rm(dataDir, { recursive: true, force: true });
  });

  function buildApp() {
    const jobRepository = new LocalFileJobRepository(dataDir);
    const queue = new LocalFileQueue(dataDir);
    return createApp({
      config,
      jobRepository,
      queue,
    });
  }

  it("POST /inference enqueues a job and returns QUEUED", async () => {
    const app = buildApp();
    const res = await request(app)
      .post("/api/v1/inference")
      .send({ prompt: "hello world", maxTokens: 16 })
      .expect(201);

    assert.equal(res.body.status, "QUEUED");
    assert.ok(typeof res.body.jobId === "string");
    assert.ok(typeof res.body.createdAt === "string");

    const job = JSON.parse(
      await readFile(
        path.join(dataDir, "jobs", `${res.body.jobId}.json`),
        "utf8",
      ),
    );
    assert.equal(job.status, "QUEUED");
    assert.equal(job.prompt, "hello world");

    const pending = await readdir(path.join(dataDir, "queue", "pending"));
    assert.equal(pending.filter((f) => f.endsWith(".json")).length, 1);
  });

  it("rejects invalid inference payloads with 400", async () => {
    const app = buildApp();

    await request(app)
      .post("/api/v1/inference")
      .send({ prompt: "   ", maxTokens: 5 })
      .expect(400);

    await request(app)
      .post("/api/v1/inference")
      .send({ prompt: "this prompt is way too long", maxTokens: 5 })
      .expect(400);

    await request(app)
      .post("/api/v1/inference")
      .send({ prompt: "ok", maxTokens: 101 })
      .expect(400);
  });

  it("GET /jobs/:id returns 404 for unknown jobs", async () => {
    const app = buildApp();
    await request(app).get("/api/v1/jobs/missing-id").expect(404);
  });

  it("GET /jobs/:id returns job metadata", async () => {
    const app = buildApp();
    const created = await request(app)
      .post("/api/v1/inference")
      .send({ prompt: "status test", maxTokens: 8 })
      .expect(201);

    const res = await request(app)
      .get(`/api/v1/jobs/${created.body.jobId}`)
      .expect(200);

    assert.equal(res.body.jobId, created.body.jobId);
    assert.equal(res.body.status, "QUEUED");
  });

  it("GET /jobs/:id/result returns 202 until completed", async () => {
    const app = buildApp();
    const created = await request(app)
      .post("/api/v1/inference")
      .send({ prompt: "result test", maxTokens: 8 })
      .expect(201);

    const res = await request(app)
      .get(`/api/v1/jobs/${created.body.jobId}/result`)
      .expect(202);

    assert.equal(res.body.status, "QUEUED");
  });

  it("GET /jobs/:id/result returns 200 when job is completed", async () => {
    const jobRepository = new LocalFileJobRepository(dataDir);
    const queue = new LocalFileQueue(dataDir);
    const app = createApp({ config, jobRepository, queue });

    const created = await request(app)
      .post("/api/v1/inference")
      .send({ prompt: "done", maxTokens: 4 })
      .expect(201);

    await jobRepository.update(created.body.jobId, {
      status: "COMPLETED",
      result: "[PLACEHOLDER_INFERENCE] done",
      completedAt: "2026-01-02T00:00:00.000Z",
    });

    const res = await request(app)
      .get(`/api/v1/jobs/${created.body.jobId}/result`)
      .expect(200);

    assert.equal(res.body.status, "COMPLETED");
    assert.equal(res.body.result, "[PLACEHOLDER_INFERENCE] done");
  });

  it("GET /jobs/:id/result returns 409 when job failed", async () => {
    const jobRepository = new LocalFileJobRepository(dataDir);
    const queue = new LocalFileQueue(dataDir);
    const app = createApp({ config, jobRepository, queue });

    const created = await request(app)
      .post("/api/v1/inference")
      .send({ prompt: "fail", maxTokens: 4 })
      .expect(201);

    await jobRepository.update(created.body.jobId, {
      status: "FAILED",
      error: "worker exploded",
    });

    const res = await request(app)
      .get(`/api/v1/jobs/${created.body.jobId}/result`)
      .expect(409);

    assert.equal(res.body.status, "FAILED");
    assert.equal(res.body.error, "worker exploded");
  });
});