from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Optional

from worker.models import JobRecord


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