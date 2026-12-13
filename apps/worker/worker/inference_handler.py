from __future__ import annotations

from typing import Protocol

from worker.models import JobRecord

PLACEHOLDER_PREFIX = "[PLACEHOLDER_INFERENCE]"


class InferenceHandler(Protocol):
    """Swappable inference backend. Phase 1: placeholder; later: vLLM HTTP client."""

    def run(self, job: JobRecord) -> str: ...


class PlaceholderInferenceHandler:
    """Deterministic placeholder output — not a real LLM."""

    def run(self, job: JobRecord) -> str:
        preview = job.prompt.strip().replace("\n", " ")[:80]
        return (
            f"{PLACEHOLDER_PREFIX} jobId={job.job_id} "
            f"prompt_preview={preview!r} maxTokens={job.max_tokens}"
        )


class FailingInferenceHandler:
    """Test helper that always raises."""

    def __init__(self, message: str = "simulated inference failure") -> None:
        self._message = message

    def run(self, job: JobRecord) -> str:
        raise RuntimeError(self._message)