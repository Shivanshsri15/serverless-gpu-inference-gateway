# Serverless-to-Spot GPU Inference Gateway

**An open-source, self-hosted GPU inference gateway designed to reduce LLM inference costs through on-demand AWS Spot GPU provisioning and automated GPU lifecycle management.**

Bring your own open-weight model, choose your inference engine and GPU configuration, and deploy the infrastructure directly into your own AWS account.

The gateway aims to reduce unnecessary GPU compute expenditure by provisioning GPU infrastructure when inference workloads arrive and terminating idle instances after a configurable timeout.

## Project Overview

Organizations hosting open-weight LLMs often maintain continuously running GPU instances to serve inference requests. For intermittent workloads, this results in unnecessary GPU compute expenditure during periods of inactivity.

This project aims to solve that problem through an open-source, self-hosted inference gateway that automates GPU provisioning, asynchronous inference processing and GPU lifecycle management.

Users can clone the repository, configure their deployment, and provision the required infrastructure using Terraform in their own AWS accounts. They retain control over their model, inference configuration, GPU selection and deployment environment.

**Core capabilities (planned):**
- Configurable open-weight model deployments.
- Configurable inference engines, initially targeting vLLM.
- AWS EC2 Spot GPU provisioning.
- Queue-driven asynchronous inference processing.
- Automated GPU readiness detection and idle termination.
- Worker reliability and Spot interruption recovery.
- Terraform-based infrastructure deployment.
- Interactive CLI configuration and advanced source-code customization.

## Project Status

Development is organized into incremental phases.

| Phase | Description | Status |
|---|---|---|
| Phase 1 | Local backend foundation | Completed |
| Phase 1.5 | Reliability engineering | Implemented; final verification |
| Phase 2 | AWS infrastructure and cloud control plane | Planned |
| Phase 3 | GPU worker and real LLM inference | Planned |
| Phase 4 | Automated GPU lifecycle management | Planned |
| Phase 5 | Benchmarking and cost optimization | Planned |

### Current Implementation: Phase 1

Phase 1 implements the local backend foundation:

- Express API with TypeScript.
- Separate Python worker process.
- Filesystem-backed FIFO queue.
- Filesystem-backed job persistence.
- Shared contracts and JSON Schema.
- Request validation using Zod.
- API and worker integration tests.
- Placeholder inference handler.

**There is currently no AWS provisioning, GPU hardware integration, or real vLLM inference in Phase 1.**

## Architecture

### Current Phase 1 Architecture

Two independent processes share the same `DATA_DIR`. The API creates and persists jobs, while the Python worker consumes queued jobs and updates their execution status.

See [docs/architecture.md](docs/architecture.md) and [docs/job-lifecycle.md](docs/job-lifecycle.md).

```mermaid
flowchart LR
    Client -->|HTTP| API
    API --> JobStore
    API --> Queue
    Worker --> Queue
    Worker --> JobStore
    Worker --> PlaceholderHandler
```

### Target Architecture

The planned cloud architecture introduces AWS-managed infrastructure and GPU-based inference.

```mermaid
flowchart TD
    Client[Client Application]
    API[API Gateway]
    ControlPlane[Lambda Control Plane]
    DB[(DynamoDB)]
    Queue[SQS + DLQ]
    Lifecycle[GPU Lifecycle Controller]
    GPU[EC2 Spot GPU Instance]
    Worker[Python Worker]
    Engine[vLLM Inference Engine]
    Model[Configured Open-Weight Model]

    Client --> API
    API --> ControlPlane
    ControlPlane --> DB
    ControlPlane --> Queue
    Queue --> Worker
    Lifecycle --> GPU
    GPU --> Worker
    Worker --> Engine
    Engine --> Model
    Worker --> DB
    Worker --> Queue
```

The target architecture initially focuses on one GPU instance, one model deployment and multiple controlled worker consumers. The GPU lifecycle controller manages the availability of the GPU infrastructure based on inference demand.

## Initial Deployment Scope

The initial cloud implementation deliberately focuses on a single-GPU deployment.

| Component | Initial scope |
|---|---|
| GPU infrastructure | One AWS EC2 Spot GPU instance |
| Model deployment | One configurable open-weight model |
| Inference engine | One configured engine, initially vLLM |
| Workers | Multiple controlled consumers/processes |
| GPU capacity | Minimum 0, maximum 1 instance |
| Queue | Amazon SQS |
| Job persistence | Amazon DynamoDB |
| Infrastructure | Terraform |

Multiple workers will coordinate job processing against the same GPU-backed inference deployment. They will not independently load separate copies of the model onto the GPU.

Multi-instance GPU fleet orchestration and distributed multi-GPU inference are future extensions.

## Configurable Deployment

The project is designed to avoid hardcoding a specific model, inference engine or GPU configuration.

Users will be able to configure their deployment through an interactive CLI and configuration files.

### Model Configuration

Users can select from predefined, tested model configurations or provide their own compatible model repository or artifact source.

Supported configuration will include:
- Model identifier and source.
- Model revision.
- Compatible pre-quantized model artifacts.
- Model-specific loading configuration.

### Inference Engine

The initial implementation targets vLLM. The architecture will keep inference-serving logic modular so additional compatible inference engines can be introduced later.

### GPU Configuration

Users will be able to configure:
- AWS region.
- EC2 GPU instance type.
- Spot capacity settings.
- GPU lifecycle parameters.
- Minimum and maximum GPU capacity.

### Inference Parameters

Common generation parameters will be configurable, including:
- Temperature.
- Top-p.
- Maximum generation tokens.
- Other supported model-serving parameters.

Actual supported options will depend on the selected inference engine and model.

## User Configuration and Customization

The intended user experience provides two levels of customization.

### 1. Guided Configuration

Users will be able to run an interactive setup command to configure their deployment.

```bash
npm run configure
```

The configuration workflow will guide users through model selection, inference engine selection, GPU configuration, AWS region and lifecycle settings.

The generated configuration will be used by the infrastructure and runtime components.

### 2. Advanced Customization

The project will remain fully open source. Users can modify implementation files for configurations and behaviours that are not exposed through the interactive CLI.

| Location | Customization |
|---|---|
| `config/` | Model, engine, inference and lifecycle settings |
| `infrastructure/terraform/` | AWS infrastructure and GPU provisioning |
| `apps/worker/` | Worker execution and job processing |
| `inference/` | Model loading and inference engine integration |
| `apps/api/` | API and request handling |

These are planned customization boundaries and may evolve as implementation progresses.

**Design principle: Configure common use cases; allow source-code customization for everything beyond them.**

## Repository Layout

```text
serverless-gpu-inference-gateway/
├── apps/
│   ├── api/                  Node.js + TypeScript control plane
│   └── worker/               Python worker
│
├── packages/
│   ├── shared-contracts/     Job statuses, API shapes, JSON Schema
│   ├── queue/                Queue interface + local filesystem impl
│   └── storage/              JobRepository + local filesystem impl
│
├── infrastructure/
│   └── terraform/            AWS infrastructure as code
│
├── docs/                     Architecture and job lifecycle
├── tests/
│   └── integration/          API + worker integration tests
│
├── config/                   Planned deployment configuration
├── inference/                Planned model-serving integration
├── .env.example
├── .gitignore
├── package.json
└── README.md
```

## Technology Stack

| Layer | Technology |
|---|---|
| Control plane | Node.js, TypeScript, Express |
| Cloud API | Amazon API Gateway, AWS Lambda |
| Job queue | Amazon SQS, Dead Letter Queue |
| Job persistence | Amazon DynamoDB |
| GPU worker | Python |
| Inference serving | vLLM |
| GPU compute | AWS EC2 Spot Instances |
| Infrastructure as Code | Terraform |
| Monitoring | Amazon CloudWatch |
| Containerization | Docker |
| Testing | Jest, pytest |

Some of these technologies are part of the planned cloud architecture and are not yet implemented in Phase 1.

## Phase 1: Local Backend Foundation

### Milestones

| Milestone | Description | Status |
|---|---|---|
| 1 | Repository scaffold and shared contracts | Done |
| 2 | Local queue and persistence packages | Done |
| 3 | Control plane API (Express) | Done |
| 4 | Python local worker | Done |
| 5 | Integration tests and documentation | Done |

### Prerequisites

- Node.js 20+
- Python 3.11+
- npm

### Setup

```bash
npm install
npm run build

cd apps/worker
pip install -e ".[dev]"
cd ../..
```

Copy `.env.example` and export the same variables for both processes. Node does not load `.env` automatically.

**PowerShell:**

```powershell
Copy-Item .env.example .env

Get-Content .env | ForEach-Object {
  if ($_ -match '^\s*#' -or $_ -notmatch '=') { return }
  $name, $value = $_.Split('=', 2)
  Set-Item -Path "Env:$name" -Value $value.Trim()
}
```

**Bash:**

```bash
set -a
source .env
set +a
```

### Run Locally

Terminal 1 — API:

```bash
npm run start:api
```

Terminal 2 — Python worker:

```bash
cd apps/worker
python -m worker
```

Windows:

```powershell
py -3 -m worker
```

### Submit an Inference Job

```bash
curl -s -X POST http://localhost:3000/api/v1/inference \
  -H "Content-Type: application/json" \
  -d '{"prompt":"Explain how distributed message queues work.","maxTokens":256}'
```

Check job status:

```bash
curl -s http://localhost:3000/api/v1/jobs/<jobId>
```

Retrieve the result:

```bash
curl -s http://localhost:3000/api/v1/jobs/<jobId>/result
```

Until the worker processes the job, the result endpoint returns `202`. After completion, the result text starts with `[PLACEHOLDER_INFERENCE]`.

## HTTP API

| Method | Path | Success |
|---|---|---|
| `POST` | `/api/v1/inference` | `201` — `{ jobId, status: "QUEUED", createdAt }` |
| `GET` | `/api/v1/jobs/:jobId` | `200` — status metadata; `404` if missing |
| `GET` | `/api/v1/jobs/:jobId/result` | `200` completed; `202` not ready; `409` failed; `404` missing |
| `GET` | `/health` | `200` — `{ "status": "ok" }` |

Validation:
- Empty prompts are rejected.
- Prompt length is bounded by `MAX_PROMPT_LENGTH`.
- `maxTokens` is bounded by `MAX_TOKENS_LIMIT`.

## Configuration

| Variable | Default | Used by |
|---|---|---|
| `PORT` | `3000` | API |
| `DATA_DIR` | `./data` | API + worker (must match) |
| `MAX_PROMPT_LENGTH` | `4096` | API |
| `MAX_TOKENS_LIMIT` | `2048` | API |
| `LOG_LEVEL` | `info` | API + worker |
| `WORKER_POLL_INTERVAL_SECONDS` | `1` | Worker (idle poll) |
| `WORKER_STALE_AFTER_SECONDS` | `30` | Worker lease length (heartbeat renews it during inference) |

Runtime files are gitignored:

```text
data/
  jobs/{jobId}.json
  queue/
    pending/
    processing/
    failed/
```

## Tests

```bash
npm test
npm run test:worker
npm run test:integration
npm run typecheck
```

- `npm test` — Node unit tests covering contracts, storage, queue and API.
- `npm run test:worker` — Python worker unit tests.
- `npm run test:integration` — API and worker process integration test (requires `npm run build`).
- `npm run typecheck` — TypeScript type checking.

The worker also supports single-job execution:

```bash
python -m worker --once
```

Windows:

```powershell
py -3 -m worker --once
```

This processes at most one queued job and exits, as used by the integration test.

## Planned Future Extensions

The initial release intentionally prioritizes a reliable single-GPU deployment. The following capabilities are outside the initial implementation scope.

### Multi-Instance GPU Fleet

- Multiple independent EC2 Spot GPU instances.
- Dynamic GPU capacity management.
- Worker registration and health tracking.
- Queue distribution across available workers.
- Fleet-level Spot interruption recovery.
- Horizontal scaling based on workload demand.

### External GPU Connectivity

Allow users to connect the gateway to an existing GPU-backed inference endpoint instead of having the gateway provision its own EC2 instance.

This would initially provide external inference connectivity. Automated lifecycle management of externally owned GPU instances would require additional infrastructure integration and permissions.

### Distributed Multi-GPU Inference

Support for models requiring multiple GPUs through distributed inference techniques such as tensor parallelism and pipeline parallelism.

### Additional Model Customization

- LoRA adapter loading.
- Additional inference engines.
- Additional quantization formats.
- Advanced model-loading configuration.

Model training and fine-tuning pipelines are not part of the initial project scope.

## Benchmarking and Evaluation

A major objective is to measure whether on-demand GPU provisioning reduces unnecessary compute expenditure compared with continuously running GPU infrastructure.

Planned measurements include:

- Always-on versus on-demand GPU compute costs.
- GPU provisioning and model-loading latency.
- Queue waiting time.
- Inference latency and throughput.
- GPU utilization and memory consumption.
- Recovery behaviour during worker failures and Spot interruptions.

Cost comparisons will use equivalent model, GPU and workload configurations. Savings will be reported based on actual measurements rather than assumed percentages.

## What Is Intentionally Out of Phase 1

- AWS API Gateway and Lambda.
- Amazon SQS and DynamoDB.
- EC2 Spot GPU provisioning.
- Terraform AWS resources.
- NVIDIA GPU environment and vLLM.
- Real LLM inference.
- Interactive deployment CLI.
- Redis and Kubernetes.
- Authentication and frontend.

## License

MIT
