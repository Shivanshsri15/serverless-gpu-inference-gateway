from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Optional, Set

from worker.models import DequeuedMessage


class LocalFileQueue:
    """Filesystem FIFO compatible with the Node LocalFileQueue layout."""

    def __init__(self, data_dir: str) -> None:
        root = Path(data_dir) / "queue"
        self._pending = root / "pending"
        self._processing = root / "processing"
        self._failed = root / "failed"
        for directory in (self._pending, self._processing, self._failed):
            directory.mkdir(parents=True, exist_ok=True)

    def enqueue(self, job_id: str) -> None:
        if not job_id:
            raise ValueError("jobId is required")
        enqueued_at = datetime_utc_now_iso()
        file_name = (
            f"{enqueued_at.replace(':', '-').replace('.', '-')}_{job_id}_"
            f"{uuid.uuid4().hex[:8]}.json"
        )
        payload = {"jobId": job_id, "enqueuedAt": enqueued_at}
        path = self._pending / file_name
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    def enqueue_orphan(self, job_id: str) -> bool:
        """Idempotent enqueue for recovery. Returns False if a message already exists."""
        if job_id in self.job_ids_in_queue():
            return False
        payload = {
            "jobId": job_id,
            "enqueuedAt": datetime_utc_now_iso(),
        }
        path = self._pending / f"orphan_{job_id}.json"
        try:
            with open(path, "x", encoding="utf-8") as handle:
                handle.write(json.dumps(payload, indent=2) + "\n")
        except FileExistsError:
            return False
        return True

    def job_ids_in_queue(self) -> Set[str]:
        ids: Set[str] = set()
        for directory in (self._pending, self._processing, self._failed):
            for path in directory.glob("*.json"):
                try:
                    stored = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                job_id = stored.get("jobId")
                if job_id:
                    ids.add(str(job_id))
        return ids

    def processing_messages(self) -> list[tuple[str, str]]:
        """Return (receipt_handle, job_id) for every in-flight queue message."""
        found: list[tuple[str, str]] = []
        for path in list(self._processing.glob("*.json")):
            try:
                stored = json.loads(path.read_text(encoding="utf-8"))
                job_id = str(stored["jobId"])
            except (OSError, json.JSONDecodeError, KeyError):
                continue
            found.append((path.name, job_id))
        return found

    def requeue(self, receipt_handle: str) -> None:
        src = self._processing_path(receipt_handle)
        dest = self._pending / receipt_handle
        os.replace(src, dest)

    def dequeue(self) -> Optional[DequeuedMessage]:
        pending_files = sorted(
            name for name in self._pending.iterdir() if name.suffix == ".json"
        )

        for pending_path in pending_files:
            file_name = pending_path.name
            processing_path = self._processing / file_name

            try:
                with open(processing_path, "x", encoding="utf-8"):
                    pass
            except FileExistsError:
                continue
            except OSError:
                continue

            try:
                try:
                    raw = pending_path.read_text(encoding="utf-8")
                except FileNotFoundError:
                    processing_path.unlink(missing_ok=True)
                    continue

                processing_path.write_text(raw, encoding="utf-8")

                try:
                    pending_path.unlink()
                except FileNotFoundError:
                    processing_path.unlink(missing_ok=True)
                    continue

                stored = json.loads(raw)
                return DequeuedMessage(
                    receipt_handle=file_name,
                    job_id=str(stored["jobId"]),
                )
            except Exception:
                processing_path.unlink(missing_ok=True)
                raise

        return None

    def ack(self, receipt_handle: str) -> None:
        path = self._processing_path(receipt_handle)
        try:
            path.unlink()
        except FileNotFoundError as exc:
            raise ValueError(f"Unknown or already acked receiptHandle: {receipt_handle}") from exc

    def fail(self, receipt_handle: str, reason: Optional[str] = None) -> None:
        processing_path = self._processing_path(receipt_handle)
        failed_path = self._failed / receipt_handle

        try:
            raw = processing_path.read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            raise ValueError(
                f"Unknown or already failed receiptHandle: {receipt_handle}"
            ) from exc

        stored = json.loads(raw)
        if reason:
            stored["failReason"] = reason

        failed_path.write_text(json.dumps(stored, indent=2) + "\n", encoding="utf-8")
        processing_path.unlink()

    def _processing_path(self, receipt_handle: str) -> Path:
        if (
            not receipt_handle
            or ".." in receipt_handle
            or "/" in receipt_handle
            or "\\" in receipt_handle
            or not receipt_handle.endswith(".json")
        ):
            raise ValueError(f"Invalid receiptHandle: {receipt_handle}")
        return self._processing / receipt_handle


def datetime_utc_now_iso() -> str:
    from datetime import datetime, timezone

    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )