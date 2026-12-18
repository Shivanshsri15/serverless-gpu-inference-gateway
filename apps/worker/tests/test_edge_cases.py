from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from worker.inference_handler import PlaceholderInferenceHandler
from worker.job_processor import JobProcessor
from worker.local_file_job_repository import LocalFileJobRepository
from worker.local_file_queue import LocalFileQueue
from worker.recovery import WorkerRecovery
from worker.timeutil import utc_now_iso

from test_job_processor import enqueue_job, seed_job


class SlowHandler:
    def __init__(self, delay_seconds: float) -> None:
        self.delay_seconds = delay_seconds
        self.started = threading.Event()
        self.finished = threading.Event()

    def run(self, job) -> str:
        self.started.set()
        time.sleep(self.delay_seconds)
        self.finished.set()
        return f"slow:{job.job_id}"


def _old_iso(seconds: int = 120) -> str:
    return (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat().replace(
        "+00:00", "Z"
    )


def test_a_long_running_worker_lease_is_not_stolen(data_dir: Path) -> None:
    job_id = "long-job"
    seed_job(data_dir, job_id)
    enqueue_job(data_dir, job_id)

    handler = SlowHandler(0.9)
    queue = LocalFileQueue(str(data_dir))
    repo = LocalFileJobRepository(str(data_dir))
    processor = JobProcessor(
        queue,
        repo,
        handler,
        owner_id="worker-a",
        lease_seconds=0.3,
    )

    worker = threading.Thread(target=processor.process_once)
    worker.start()
    assert handler.started.wait(timeout=2)

    time.sleep(0.45)
    WorkerRecovery(queue, repo, stale_after_seconds=0.3).run()

    job = repo.get(job_id)
    assert job is not None
    assert job.status == "PROCESSING"
    assert job.owner_id == "worker-a"
    pending = list((data_dir / "queue" / "pending").glob("*.json"))
    assert pending == []

    stolen = repo.try_claim(
        job_id,
        started_at=utc_now_iso(),
        owner_id="worker-b",
        lease_seconds=0.3,
    )
    assert stolen is None

    worker.join(timeout=3)
    assert handler.finished.is_set()
    assert repo.get(job_id).status == "COMPLETED"
    assert repo.get(job_id).result == f"slow:{job_id}"


def test_b_recovery_after_crash_between_requeue_and_status(data_dir: Path) -> None:
    job_id = "crash-mid-recovery"
    seed_job(data_dir, job_id)
    repo = LocalFileJobRepository(str(data_dir))
    repo.update(
        job_id,
        status="PROCESSING",
        started_at=_old_iso(),
        owner_id="dead-worker",
        lease_expires_at=_old_iso(),
    )
    enqueue_job(data_dir, job_id)

    queue = LocalFileQueue(str(data_dir))
    WorkerRecovery(queue, repo, stale_after_seconds=30).run()
    assert repo.get(job_id).status == "QUEUED"

    processor = JobProcessor(
        queue, repo, PlaceholderInferenceHandler(), owner_id="worker-b", lease_seconds=30
    )
    assert processor.process_once() is True
    assert repo.get(job_id).status == "COMPLETED"


def test_c_concurrent_orphan_recovery_enqueues_once(data_dir: Path) -> None:
    job_id = "orphan-race"
    seed_job(data_dir, job_id)
    path = data_dir / "jobs" / f"{job_id}.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["createdAt"] = _old_iso()
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    queue = LocalFileQueue(str(data_dir))
    repo = LocalFileJobRepository(str(data_dir))

    errors: list[BaseException] = []

    def recover() -> None:
        try:
            WorkerRecovery(queue, repo, stale_after_seconds=1).run()
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=recover) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    pending = list((data_dir / "queue" / "pending").glob("*.json"))
    assert len(pending) == 1
    assert json.loads(pending[0].read_text(encoding="utf-8"))["jobId"] == job_id


def test_d_terminal_job_is_not_mutated_when_acking_old_message(data_dir: Path) -> None:
    job_id = "already-done"
    seed_job(data_dir, job_id)
    repo = LocalFileJobRepository(str(data_dir))
    completed = repo.update(
        job_id,
        status="COMPLETED",
        result="[PLACEHOLDER_INFERENCE] kept",
        completed_at="2026-01-01T00:00:00Z",
        owner_id=None,
        lease_expires_at=None,
    )

    file_name = enqueue_job(data_dir, job_id)
    pending = data_dir / "queue" / "pending" / file_name
    processing = data_dir / "queue" / "processing" / file_name
    processing.parent.mkdir(parents=True, exist_ok=True)
    pending.replace(processing)

    WorkerRecovery(LocalFileQueue(str(data_dir)), repo, stale_after_seconds=0).run()

    assert not processing.exists()
    assert list((data_dir / "queue" / "pending").glob("*.json")) == []
    after = repo.get(job_id)
    assert after is not None
    assert after.status == "COMPLETED"
    assert after.result == completed.result
    assert after.completed_at == completed.completed_at
