import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { JOB_STATUSES, isJobStatus } from "./job-status";

describe("JOB_STATUSES", () => {
  it("contains the four lifecycle states in order", () => {
    assert.deepEqual([...JOB_STATUSES], [
      "QUEUED",
      "PROCESSING",
      "COMPLETED",
      "FAILED",
    ]);
  });
});

describe("isJobStatus", () => {
  it("accepts known statuses", () => {
    for (const status of JOB_STATUSES) {
      assert.equal(isJobStatus(status), true);
    }
  });

  it("rejects unknown values", () => {
    assert.equal(isJobStatus("PENDING"), false);
    assert.equal(isJobStatus(""), false);
    assert.equal(isJobStatus(null), false);
    assert.equal(isJobStatus(1), false);
  });
});

describe("JSON schemas", () => {
  const schemasDir = path.join(__dirname, "..", "schemas");

  it("job-status enum matches JOB_STATUSES", () => {
    const schema = JSON.parse(
      readFileSync(path.join(schemasDir, "job-status.schema.json"), "utf8"),
    ) as { enum: string[] };

    assert.deepEqual(schema.enum, [...JOB_STATUSES]);
  });

  it("queue-message requires jobId only", () => {
    const schema = JSON.parse(
      readFileSync(path.join(schemasDir, "queue-message.schema.json"), "utf8"),
    ) as { required: string[]; properties: Record<string, unknown> };

    assert.deepEqual(schema.required, ["jobId"]);
    assert.ok("jobId" in schema.properties);
  });

  it("job-record includes persistence fields for Phase 1", () => {
    const schema = JSON.parse(
      readFileSync(path.join(schemasDir, "job-record.schema.json"), "utf8"),
    ) as { required: string[] };

    for (const field of [
      "jobId",
      "prompt",
      "maxTokens",
      "status",
      "createdAt",
      "startedAt",
      "completedAt",
      "result",
      "error",
    ]) {
      assert.ok(schema.required.includes(field), `missing required ${field}`);
    }
  });
});
