from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from worker.inference_handler import PlaceholderInferenceHandler
from worker.job_processor import JobProcessor
from worker.local_file_job_repository import LocalFileJobRepository
from worker.local_file_queue import LocalFileQueue
from worker.recovery import WorkerRecovery

from test_job_processor import enqueue_job, seed_job


def _write_job(data_dir: Path, job_id: str, status: str, created_at: str) -> None:
    seed_job(data_dir, job_id)
    repo = LocalFileJobRepository(str(data_dir))
    if status != "QUEUED":
        repo.update(job_id, status=status)
    path = data_dir / "jobs" / f"{job_id}.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["createdAt"] = created_at
    payload["status"] = status
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def test_recovery_requeues_stale_processing_and_worker_completes(data_dir: Path) -> None:
    job_id = "stale-crash"
    seed_job(data_dir, job_id)
    LocalFileJobRepository(str(data_dir)).update(
        job_id, status="PROCESSING", started_at="2026-01-01T00:00:00Z"
    )
    file_name = enqueue_job(data_dir, job_id)
    pending = data_dir / "queue" / "pending" / file_name
    processing = data_dir / "queue" / "processing" / file_name
    processing.parent.mkdir(parents=True, exist_ok=True)
    pending.replace(processing)
    os.utime(processing, (time.time() - 120, time.time() - 120))

    queue = LocalFileQueue(str(data_dir))
    repo = LocalFileJobRepository(str(data_dir))
    WorkerRecovery(queue, repo, stale_after_seconds=30).run()

    assert not processing.exists()
    assert (data_dir / "queue" / "pending" / file_name).is_file()
    assert repo.get(job_id).status == "QUEUED"

    processor = JobProcessor(queue, repo, PlaceholderInferenceHandler())
    assert processor.process_once() is True
    assert repo.get(job_id).status == "COMPLETED"


def test_recovery_reenqueues_orphaned_queued_job(data_dir: Path) -> None:
    job_id = "orphan-queued"
    old = (datetime.now(timezone.utc) - timedelta(seconds=120)).isoformat().replace(
        "+00:00", "Z"
    )
    _write_job(data_dir, job_id, "QUEUED", old)

    queue = LocalFileQueue(str(data_dir))
    repo = LocalFileJobRepository(str(data_dir))
    WorkerRecovery(queue, repo, stale_after_seconds=30).run()

    pending = list((data_dir / "queue" / "pending").glob("*.json"))
    assert len(pending) == 1
    payload = json.loads(pending[0].read_text(encoding="utf-8"))
    assert payload["jobId"] == job_id

    processor = JobProcessor(queue, repo, PlaceholderInferenceHandler())
    assert processor.process_once() is True
    assert repo.get(job_id).status == "COMPLETED"


def test_try_claim_is_single_winner(data_dir: Path) -> None:
    seed_job(data_dir, "claim-once")
    repo = LocalFileJobRepository(str(data_dir))
    first = repo.try_claim(
        "claim-once",
        started_at="2026-01-01T00:00:00Z",
        owner_id="a",
        lease_seconds=30,
    )
    second = repo.try_claim(
        "claim-once",
        started_at="2026-01-01T00:00:01Z",
        owner_id="b",
        lease_seconds=30,
    )
    assert first is not None
    assert first.status == "PROCESSING"
    assert second is None


def test_duplicate_queue_message_is_acked_without_rerunning(data_dir: Path) -> None:
    job_id = "dup-job"
    seed_job(data_dir, job_id)
    enqueue_job(data_dir, job_id)
    enqueue_job(data_dir, job_id)

    repo = LocalFileJobRepository(str(data_dir))
    processor = JobProcessor(
        LocalFileQueue(str(data_dir)),
        repo,
        PlaceholderInferenceHandler(),
    )
    assert processor.process_once() is True
    assert repo.get(job_id).status == "COMPLETED"
    assert processor.process_once() is True
    assert repo.get(job_id).status == "COMPLETED"
    pending = list((data_dir / "queue" / "pending").glob("*.json"))
    processing = list((data_dir / "queue" / "processing").glob("*.json"))
    assert pending == []
    assert processing == []
