import assert from "node:assert/strict";
import { mkdtemp, readdir, readFile, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, it } from "node:test";
import { LocalFileQueue } from "./local-file-queue";

describe("LocalFileQueue", () => {
  let dataDir: string;
  let queue: LocalFileQueue;

  beforeEach(async () => {
    dataDir = await mkdtemp(path.join(os.tmpdir(), "sgig-queue-"));
    queue = new LocalFileQueue(dataDir);
  });

  afterEach(async () => {
    await rm(dataDir, { recursive: true, force: true });
  });

  it("enqueues and dequeues FIFO by filename timestamp", async () => {
    await queue.enqueue({ jobId: "job-a" });
    // Small delay so sortable timestamps differ on coarse clocks.
    await new Promise((resolve) => setTimeout(resolve, 5));
    await queue.enqueue({ jobId: "job-b" });

    const first = await queue.dequeue();
    const second = await queue.dequeue();
    const empty = await queue.dequeue();

    assert.ok(first);
    assert.ok(second);
    assert.equal(first.body.jobId, "job-a");
    assert.equal(second.body.jobId, "job-b");
    assert.equal(empty, null);

    const pending = await readdir(path.join(dataDir, "queue", "pending"));
    const processing = await readdir(path.join(dataDir, "queue", "processing"));
    assert.equal(pending.filter((f) => f.endsWith(".json")).length, 0);
    assert.equal(processing.filter((f) => f.endsWith(".json")).length, 2);
  });

  it("acks by deleting the processing message", async () => {
    await queue.enqueue({ jobId: "job-ack" });
    const msg = await queue.dequeue();
    assert.ok(msg);

    await queue.ack(msg.receiptHandle);

    const processing = await readdir(path.join(dataDir, "queue", "processing"));
    assert.equal(processing.filter((f) => f.endsWith(".json")).length, 0);

    await assert.rejects(() => queue.ack(msg.receiptHandle), /Unknown/);
  });

  it("fails by moving the message to failed/", async () => {
    await queue.enqueue({ jobId: "job-fail" });
    const msg = await queue.dequeue();
    assert.ok(msg);

    await queue.fail(msg.receiptHandle, "boom");

    const processing = await readdir(path.join(dataDir, "queue", "processing"));
    const failed = await readdir(path.join(dataDir, "queue", "failed"));
    assert.equal(processing.filter((f) => f.endsWith(".json")).length, 0);
    assert.equal(failed.filter((f) => f.endsWith(".json")).length, 1);

    const stored = JSON.parse(
      await readFile(
        path.join(dataDir, "queue", "failed", msg.receiptHandle),
        "utf8",
      ),
    );
    assert.equal(stored.jobId, "job-fail");
    assert.equal(stored.failReason, "boom");
  });

  it("only one dequeue wins when claiming the same pending message", async () => {
    await queue.enqueue({ jobId: "job-race" });

    const [a, b] = await Promise.all([queue.dequeue(), queue.dequeue()]);
    const claimed = [a, b].filter(Boolean);

    assert.equal(claimed.length, 1);
    assert.equal(claimed[0]?.body.jobId, "job-race");
  });

  it("rejects unsafe receipt handles", async () => {
    await assert.rejects(() => queue.ack("../evil.json"), /Invalid receiptHandle/);
    await assert.rejects(() => queue.fail("nope"), /Invalid receiptHandle/);
  });
});
