from worker.inference_handler import PLACEHOLDER_PREFIX, PlaceholderInferenceHandler
from worker.models import JobRecord


def test_placeholder_output_is_clearly_labeled() -> None:
    job = JobRecord(
        job_id="abc",
        prompt="Explain queues",
        max_tokens=64,
        status="QUEUED",
        created_at="2026-01-01T00:00:00.000Z",
        started_at=None,
        completed_at=None,
        result=None,
        error=None,
    )

    text = PlaceholderInferenceHandler().run(job)

    assert text.startswith(PLACEHOLDER_PREFIX)
    assert "jobId=abc" in text
    assert "maxTokens=64" in text