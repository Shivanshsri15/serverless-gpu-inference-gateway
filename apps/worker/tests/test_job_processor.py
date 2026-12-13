from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

from worker.inference_handler import FailingInferenceHandler, PLACEHOLDER_PREFIX, PlaceholderInferenceHandler
from worker.job_processor import JobProcessor
from worker.local_file_job_repository import LocalFileJobRepository
from worker.local_file_queue import LocalFileQueue


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def seed_job(data_dir: Path, job_id: str, prompt: str = "hello") -> None:
    jobs_dir = data_dir / "jobs"
    jobs_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "jobId": job_id,
        "prompt": prompt,
        "maxTokens": 32,
        "status": "QUEUED",
        "createdAt": _utc_now_iso(),
        "startedAt": None,
        "completedAt": None,
        "result": None,
        "error": None,
    }
    (jobs_dir / f"{job_id}.json").write_text(
        json.dumps(record, indent=2) + "\n",
        encoding="utf-8",
    )


def enqueue_job(data_dir: Path, job_id: str) -> str:
    pending = data_dir / "queue" / "pending"
    pending.mkdir(parents=True, exist_ok=True)
    enqueued_at = _utc_now_iso()
    file_name = (
        f"{enqueued_at.replace(':', '-').replace('.', '-')}_{job_id}_{uuid.uuid4().hex[:8]}.json"
    )
    payload = {"jobId": job_id, "enqueuedAt": enqueued_at}
    (pending / file_name).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return file_name


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    root = tmp_path / "data"
    root.mkdir()
    return root


def test_processor_completes_job_and_acks_queue(data_dir: Path) -> None:
    job_id = "job-complete"
    seed_job(data_dir, job_id)
    enqueue_job(data_dir, job_id)

    processor = JobProcessor(
        queue=LocalFileQueue(str(data_dir)),
        job_repository=LocalFileJobRepository(str(data_dir)),
        inference_handler=PlaceholderInferenceHandler(),
    )

    assert processor.process_once() is True
    assert processor.process_once() is False

    job = LocalFileJobRepository(str(data_dir)).get(job_id)
    assert job is not None
    assert job.status == "COMPLETED"
    assert job.result is not None
    assert job.result.startswith(PLACEHOLDER_PREFIX)
    assert job.started_at is not None
    assert job.completed_at is not None

    processing = list((data_dir / "queue" / "processing").glob("*.json"))
    pending = list((data_dir / "queue" / "pending").glob("*.json"))
    assert processing == []
    assert pending == []


def test_processor_marks_job_failed_and_moves_queue_message(data_dir: Path) -> None:
    job_id = "job-fail"
    seed_job(data_dir, job_id)
    file_name = enqueue_job(data_dir, job_id)

    processor = JobProcessor(
        queue=LocalFileQueue(str(data_dir)),
        job_repository=LocalFileJobRepository(str(data_dir)),
        inference_handler=FailingInferenceHandler("boom"),
    )

    assert processor.process_once() is True

    job = LocalFileJobRepository(str(data_dir)).get(job_id)
    assert job is not None
    assert job.status == "FAILED"
    assert job.error == "boom"

    assert not (data_dir / "queue" / "processing" / file_name).exists()
    failed_path = data_dir / "queue" / "failed" / file_name
    assert failed_path.is_file()
    failed_payload = json.loads(failed_path.read_text(encoding="utf-8"))
    assert failed_payload["failReason"] == "boom"