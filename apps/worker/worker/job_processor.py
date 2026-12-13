from __future__ import annotations

import logging
from datetime import datetime, timezone

from worker.inference_handler import InferenceHandler
from worker.local_file_job_repository import LocalFileJobRepository
from worker.local_file_queue import LocalFileQueue

logger = logging.getLogger(__name__)


class JobProcessor:
    def __init__(
        self,
        queue: LocalFileQueue,
        job_repository: LocalFileJobRepository,
        inference_handler: InferenceHandler,
    ) -> None:
        self._queue = queue
        self._jobs = job_repository
        self._handler = inference_handler

    def process_once(self) -> bool:
        """Process at most one message. Returns True if a job was handled."""
        message = self._queue.dequeue()
        if message is None:
            return False

        logger.info("claimed job", extra={"job_id": message.job_id})

        try:
            self._process_message(message.receipt_handle, message.job_id)
        except Exception:
            logger.exception("unhandled error processing job", extra={"job_id": message.job_id})
            try:
                self._queue.fail(message.receipt_handle, "unhandled worker error")
            except Exception:
                logger.exception(
                    "failed to mark queue message as failed",
                    extra={"job_id": message.job_id},
                )
        return True

    def _process_message(self, receipt_handle: str, job_id: str) -> None:
        job = self._jobs.get(job_id)
        if job is None:
            logger.error("job record missing for queue message", extra={"job_id": job_id})
            self._queue.fail(receipt_handle, "job record not found")
            return

        started_at = _utc_now_iso()
        self._jobs.update(job_id, status="PROCESSING", started_at=started_at)

        try:
            result = self._handler.run(job)
        except Exception as exc:
            logger.warning(
                "inference failed",
                extra={"job_id": job_id, "error": str(exc)},
            )
            self._jobs.update(
                job_id,
                status="FAILED",
                completed_at=_utc_now_iso(),
                error=str(exc),
                result=None,
            )
            self._queue.fail(receipt_handle, str(exc))
            return

        self._jobs.update(
            job_id,
            status="COMPLETED",
            completed_at=_utc_now_iso(),
            result=result,
            error=None,
        )
        self._queue.ack(receipt_handle)
        logger.info("job completed", extra={"job_id": job_id})


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")