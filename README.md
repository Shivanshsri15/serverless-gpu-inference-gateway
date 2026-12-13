# Serverless-to-Spot GPU Inference Gateway

Open-source control plane for on-demand GPU LLM inference. **Phase 1** is a local backend: an Express API, a Python worker, and filesystem-backed queue/storage you can later replace with SQS and DynamoDB.

There is no AWS provisioning, GPU hardware, or real vLLM in this phase.

## Phase 1 status

| Milestone | Description | Status |
|-----------|-------------|--------|
| 1 | Repo scaffold + shared contracts | Done |
| 2 | Local queue + persistence packages | Done |
| 3 | Control plane API (Express) | Done |
| 4 | Python local worker | Done |
| 5 | Integration tests + docs | Done |

## Architecture

Two processes share `DATA_DIR`. See [docs/architecture.md](docs/architecture.md) and [docs/job-lifecycle.md](docs/job-lifecycle.md).

```mermaid
flowchart LR
  Client -->|HTTP| API
  API --> JobStore
  API --> Queue
  Worker --> Queue
  Worker --> JobStore
  Worker --> PlaceholderHandler
```

## Repository layout

```
apps/api/                  Node.js + TypeScript control plane
apps/worker/               Python worker
packages/shared-contracts/ Job statuses, API shapes, JSON Schema
packages/queue/            Queue interface + local filesystem impl
packages/storage/          JobRepository + local filesystem impl
docs/                      Architecture and job lifecycle
tests/integration/         API + worker end-to-end test
infrastructure/terraform/  Placeholder for later AWS IaC
```

## Prerequisites

- Node.js 20+
- Python 3.11+
- npm (comes with Node)

## Setup

```bash
npm install
npm run build
cd apps/worker
pip install -e ".[dev]"
cd ../..
```

Copy [`.env.example`](.env.example) and export the same variables for **both** processes. Node does not load `.env` automatically.

PowerShell:

```powershell
Copy-Item .env.example .env
Get-Content .env | ForEach-Object {
  if ($_ -match '^\s*#' -or $_ -notmatch '=') { return }
  $name, $value = $_.Split('=', 2)
  Set-Item -Path "Env:$name" -Value $value.Trim()
}
```

bash:

```bash
set -a
source .env
set +a
```

## Run locally

Terminal 1 — API:

```bash
npm run start:api
```

Terminal 2 — worker (same `DATA_DIR`):

```bash
cd apps/worker
python -m worker    # Windows: py -3 -m worker
```

Submit a job:

```bash
curl -s -X POST http://localhost:3000/api/v1/inference \
  -H "Content-Type: application/json" \
  -d "{\"prompt\":\"Explain how distributed message queues work.\",\"maxTokens\":256}"
```

Then:

```bash
curl -s http://localhost:3000/api/v1/jobs/<jobId>
curl -s http://localhost:3000/api/v1/jobs/<jobId>/result
```

Until the worker runs, result is **202**. After completion, result text starts with `[PLACEHOLDER_INFERENCE]`.

## HTTP API

| Method | Path | Success |
|--------|------|---------|
| `POST` | `/api/v1/inference` | **201** `{ jobId, status: "QUEUED", createdAt }` |
| `GET` | `/api/v1/jobs/:jobId` | **200** status metadata; **404** if missing |
| `GET` | `/api/v1/jobs/:jobId/result` | **200** completed; **202** not ready; **409** failed; **404** missing |
| `GET` | `/health` | **200** `{ "status": "ok" }` |

Validation: empty prompts are rejected; prompt length and `maxTokens` are bounded by `MAX_PROMPT_LENGTH` and `MAX_TOKENS_LIMIT`.

## Configuration

| Variable | Default | Used by |
|----------|---------|---------|
| `PORT` | `3000` | API |
| `DATA_DIR` | `./data` | API + worker (must match) |
| `MAX_PROMPT_LENGTH` | `4096` | API |
| `MAX_TOKENS_LIMIT` | `2048` | API |
| `LOG_LEVEL` | `info` | API + worker |
| `WORKER_POLL_INTERVAL_SECONDS` | `1` | Worker (idle poll) |

Runtime files (gitignored):

```
data/
  jobs/{jobId}.json
  queue/pending/
  queue/processing/
  queue/failed/
```

## Tests

```bash
npm test                 # Node unit tests (contracts, storage, queue, API)
npm run test:worker      # Python worker unit tests
npm run test:integration # API + worker process (requires npm run build)
npm run typecheck
```

`python -m worker --once` (or `py -3 -m worker --once` on Windows) processes at most one queued job and exits (used by the integration test).

## What is intentionally out of Phase 1

AWS (API Gateway, Lambda, SQS, DynamoDB, EC2 Spot), Terraform resources, vLLM/GPU, Redis, Kubernetes, auth, and any frontend.

## License

MIT
