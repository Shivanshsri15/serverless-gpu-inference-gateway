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

Phase 1 does not retry failed jobs automatically.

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

1. Dequeue one message (atomic claim into `processing/`).
2. Load the job; set `PROCESSING` and `startedAt`.
3. Call `InferenceHandler.run(job)`.
4. On success: set `COMPLETED`, `result`, `completedAt`; **ack** the message.
5. On handler error: set `FAILED` and `error`; **fail** the message.
6. If the queue is empty, sleep (`WORKER_POLL_INTERVAL_SECONDS`) and poll again.

Use `python -m worker --once` to process at most one job and exit (integration tests).
