from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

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