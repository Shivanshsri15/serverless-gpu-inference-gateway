from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Iterator, Optional

from worker.models import JobRecord
from worker.timeutil import is_lease_expired, lease_expiry_iso


class LocalFileJobRepository:
    """One JSON file per job under `{data_dir}/jobs/{jobId}.json`."""

    def __init__(self, data_dir: str) -> None:
        self._jobs_dir = Path(data_dir) / "jobs"
        self._jobs_dir.mkdir(parents=True, exist_ok=True)

    def get(self, job_id: str) -> Optional[JobRecord]:
        path = self._job_path(job_id)
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return JobRecord.from_json_dict(data)

    def iter_jobs(self) -> Iterator[JobRecord]:
        for path in self._jobs_dir.glob("*.json"):
            data = json.loads(path.read_text(encoding="utf-8"))
            yield JobRecord.from_json_dict(data)

    def try_claim(
        self,
        job_id: str,
        started_at: str,
        owner_id: str,
        lease_seconds: float,
    ) -> Optional[JobRecord]:
        """Claim QUEUED, or expired PROCESSING, under an exclusive lock."""

        def mutate(job: JobRecord) -> Optional[JobRecord]:
            can_take_queued = job.status == "QUEUED"
            can_take_expired = job.status == "PROCESSING" and is_lease_expired(
                job.lease_expires_at
            )
            if not can_take_queued and not can_take_expired:
                return None
            return self.update(
                job_id,
                status="PROCESSING",
                started_at=started_at if can_take_queued else job.started_at,
                error=None,
                owner_id=owner_id,
                lease_expires_at=lease_expiry_iso(lease_seconds),
            )

        return self._with_job_lock(job_id, mutate)

    def renew_lease(
        self, job_id: str, owner_id: str, lease_seconds: float
    ) -> bool:
        def mutate(job: JobRecord) -> Optional[JobRecord]:
            if job.status != "PROCESSING" or job.owner_id != owner_id:
                return None
            return self.update(
                job_id,
                lease_expires_at=lease_expiry_iso(lease_seconds),
            )

        return self._with_job_lock(job_id, mutate) is not None

    def finish_if_owner(
        self, job_id: str, owner_id: str, **patch: object
    ) -> Optional[JobRecord]:
        def mutate(job: JobRecord) -> Optional[JobRecord]:
            if job.status in ("COMPLETED", "FAILED"):
                return job
            if job.owner_id != owner_id or job.status != "PROCESSING":
                return None
            return self.update(
                job_id,
                owner_id=None,
                lease_expires_at=None,
                **patch,
            )

        return self._with_job_lock(job_id, mutate)

    def reset_to_queued(self, job_id: str) -> Optional[JobRecord]:
        def mutate(job: JobRecord) -> Optional[JobRecord]:
            if job.status in ("COMPLETED", "FAILED"):
                return job
            return self.update(
                job_id,
                status="QUEUED",
                started_at=None,
                error=None,
                owner_id=None,
                lease_expires_at=None,
            )

        return self._with_job_lock(job_id, mutate)

    def _with_job_lock(self, job_id: str, mutate):
        lock_path = self._jobs_dir / f"{job_id}.lock"
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return None

        try:
            job = self.get(job_id)
            if job is None:
                return None
            return mutate(job)
        finally:
            os.close(fd)
            try:
                os.unlink(lock_path)
            except FileNotFoundError:
                pass

    def update(self, job_id: str, **patch: object) -> JobRecord:
        existing = self.get(job_id)
        if existing is None:
            raise ValueError(f"Job not found: {job_id}")

        payload = existing.to_json_dict()
        key_map = {
            "status": "status",
            "started_at": "startedAt",
            "completed_at": "completedAt",
            "result": "result",
            "error": "error",
            "owner_id": "ownerId",
            "lease_expires_at": "leaseExpiresAt",
        }
        for field, json_key in key_map.items():
            if field in patch:
                payload[json_key] = patch[field]

        record = JobRecord.from_json_dict(payload)
        self._write_atomic(self._job_path(job_id), record)
        return record

    def _job_path(self, job_id: str) -> Path:
        if not job_id or ".." in job_id or "/" in job_id or "\\" in job_id:
            raise ValueError(f"Invalid jobId: {job_id}")
        return self._jobs_dir / f"{job_id}.json"

    def _write_atomic(self, path: Path, record: JobRecord) -> None:
        temp_path = path.with_suffix(
            f".{os.getpid()}.{time.time_ns()}.tmp"
        )
        body = json.dumps(record.to_json_dict(), indent=2) + "\n"
        try:
            temp_path.write_text(body, encoding="utf-8")
            os.replace(temp_path, path)
        finally:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)