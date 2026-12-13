# Phase 1 architecture

The local backend is two processes that share a data directory. The API never runs inference. The worker never serves HTTP.

```mermaid
flowchart LR
  Client -->|POST /api/v1/inference| API
  Client -->|GET /api/v1/jobs| API
  API --> JobRepo
  API -->|enqueue jobId| Queue
  Worker -->|dequeue| Queue
  Worker --> JobRepo
  Worker --> InferenceHandler
  JobRepo[(data/jobs)]
  Queue[(data/queue)]
```

## Components

| Component | Location | Responsibility |
|-----------|----------|----------------|
| Control plane API | [`apps/api`](../apps/api) | Validate requests, create jobs, enqueue `jobId`, return status/result |
| Execution plane worker | [`apps/worker`](../apps/worker) | Claim queued jobs, run inference handler, persist result, update status |
| Shared contracts | [`packages/shared-contracts`](../packages/shared-contracts) | Job statuses, record shape, queue message (`{ jobId }`) |
| Job repository | [`packages/storage`](../packages/storage) | Persist job metadata (Node). Python mirrors the same JSON files. |
| Queue | [`packages/queue`](../packages/queue) | Enqueue / dequeue / ack / fail (Node). Python mirrors the same directories. |

## Replaceable interfaces (later AWS)

| Interface | Phase 1 | Later |
|-----------|---------|-------|
| `JobRepository` | JSON files under `DATA_DIR/jobs/` | DynamoDB |
| `Queue` | Directories under `DATA_DIR/queue/` | SQS |
| `InferenceHandler` | `PlaceholderInferenceHandler` | vLLM HTTP client |

Queue messages carry only `jobId`. Prompt and `maxTokens` live on the job record so payloads stay small.

## Process model

1. Start the API (`npm run start:api`). It listens on `PORT` and writes to `DATA_DIR`.
2. Start the worker (`python -m worker`) with the **same** `DATA_DIR`.
3. Clients submit jobs asynchronously; they poll status and result endpoints.

Phase 1 does not provision GPUs, AWS, or a frontend.
