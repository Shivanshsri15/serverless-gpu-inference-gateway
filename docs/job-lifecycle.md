# Job lifecycle

Jobs move through an explicit state machine. Transitions are written to the job record; the queue only carries `jobId`.

```mermaid
stateDiagram-v2
  [*] --> QUEUED: POST /api/v1/inference
  QUEUED --> PROCESSING: worker claims message
  PROCESSING --> COMPLETED: handler succeeds
  PROCESSING --> FAILED: handler or worker error
```

## States

| Status | Meaning |
|--------|---------|
| `QUEUED` | Job record exists and a queue message is waiting in `queue/pending/` |
| `PROCESSING` | Worker claimed the message (`queue/processing/`) and started the handler |
| `COMPLETED` | Result stored; queue message acknowledged (deleted) |
| `FAILED` | Error stored; queue message moved to `queue/failed/` |

`FAILED` jobs are not retried automatically. Crash leftovers are recovered on worker start (see below).

## Submit

`POST /api/v1/inference` with `{ "prompt": "...", "maxTokens": 256 }`:

1. Validate prompt (non-empty, max length) and `maxTokens`.
2. Create a UUID `jobId`.
3. Persist a job record with `status: QUEUED`.
4. Enqueue `{ "jobId": "..." }`.
5. Return **201** immediately:

```json
{
  "jobId": "unique-job-id",
  "status": "QUEUED",
  "createdAt": "2026-01-01T00:00:00.000Z"
}
```

## Status

`GET /api/v1/jobs/:jobId`

- **200** — current status and timestamps
- **404** — unknown `jobId`

## Result

`GET /api/v1/jobs/:jobId/result`

- **200** — `COMPLETED`; body includes `result`
- **202** — still `QUEUED` or `PROCESSING`
- **409** — `FAILED`; body includes `error`
- **404** — unknown `jobId`

Placeholder results always start with `[PLACEHOLDER_INFERENCE]` so they are not mistaken for real LLM output.

## Worker processing

1. On start, run recovery (stale `processing/` + orphaned `QUEUED` jobs).
2. Dequeue one message (atomic claim into `processing/`).
3. Atomically claim the job record (`QUEUED` → `PROCESSING`). Duplicate messages are acked, not re-run.
4. Call `InferenceHandler.run(job)`.
5. On success: set `COMPLETED`, `result`, `completedAt`; **ack** the message.
6. On handler error: set `FAILED` and `error`; **fail** the message.
7. If the queue is empty, sleep (`WORKER_POLL_INTERVAL_SECONDS`) and poll again.

### Recovery (worker start)

`WORKER_STALE_AFTER_SECONDS` (default 30) is the **processing lease** length. The owner worker heartbeats (renews `leaseExpiresAt`) while inference runs, so a 90s GPU job is not stolen when the lease window is 30s.

Recovery and `try_claim` only take over a `PROCESSING` job when the **lease has expired** (crash), never while the owner is alive. Completing a job requires matching `ownerId`.

| Leftover | Recovery action |
|----------|-----------------|
| `processing/` message and job `COMPLETED`/`FAILED` | Ack the message only; **do not** change the job |
| `processing/` message and job `PROCESSING` with a **valid** lease | Leave it (live worker) |
| `processing/` message and expired/`QUEUED` job | Reset to `QUEUED` if needed, then requeue. Safe if recovery crashed after requeue: next run resets expired `PROCESSING` even when the message is already in `pending/` |
| Job `QUEUED` with no queue file | Enqueue `orphan_{jobId}.json` with exclusive create so two recoveries cannot double-enqueue |

Use `python -m worker --once` to recover, process at most one job, and exit (integration tests).
