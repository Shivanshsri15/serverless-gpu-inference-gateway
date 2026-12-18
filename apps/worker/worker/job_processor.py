from __future__ import annotations

import logging
import threading

from worker.inference_handler import InferenceHandler
from worker.local_file_job_repository import LocalFileJobRepository
from worker.local_file_queue import LocalFileQueue
from worker.timeutil import utc_now_iso

logger = logging.getLogger(__name__)


class JobProcessor:
    def __init__(
        self,
        queue: LocalFileQueue,
        job_repository: LocalFileJobRepository,
        inference_handler: InferenceHandler,
        owner_id: str = "worker",
        lease_seconds: float = 30,
    ) -> None:
        self._queue = queue
        self._jobs = job_repository
        self._handler = inference_handler
        self._owner_id = owner_id
        self._lease_seconds = lease_seconds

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

        claimed = self._jobs.try_claim(
            job_id,
            started_at=utc_now_iso(),
            owner_id=self._owner_id,
            lease_seconds=self._lease_seconds,
        )
        if claimed is None:
            current = self._jobs.get(job_id)
            if current is not None and current.status in (
                "PROCESSING",
                "COMPLETED",
                "FAILED",
            ):
                logger.info(
                    "skipping duplicate queue message",
                    extra={"job_id": job_id, "status": current.status},
                )
                self._queue.ack(receipt_handle)
                return
            logger.error("unable to claim job", extra={"job_id": job_id})
            self._queue.fail(receipt_handle, "unable to claim job")
            return

        stop_heartbeat = threading.Event()
        heartbeat = threading.Thread(
            target=self._heartbeat_loop,
            args=(job_id, stop_heartbeat),
            daemon=True,
            name=f"lease-{job_id[:8]}",
        )
        heartbeat.start()
        try:
            result = self._handler.run(claimed)
        except Exception as exc:
            logger.warning(
                "inference failed",
                extra={"job_id": job_id, "error": str(exc)},
            )
            self._finish(
                job_id,
                receipt_handle,
                status="FAILED",
                completed_at=utc_now_iso(),
                error=str(exc),
                result=None,
            )
            return
        finally:
            stop_heartbeat.set()
            heartbeat.join(timeout=1)

        self._finish(
            job_id,
            receipt_handle,
            status="COMPLETED",
            completed_at=utc_now_iso(),
            result=result,
            error=None,
        )
        logger.info("job completed", extra={"job_id": job_id})

    def _heartbeat_loop(self, job_id: str, stop: threading.Event) -> None:
        interval = max(self._lease_seconds / 3, 0.05)
        while not stop.wait(interval):
            if not self._jobs.renew_lease(job_id, self._owner_id, self._lease_seconds):
                logger.warning("lost processing lease", extra={"job_id": job_id})
                return

    def _finish(self, job_id: str, receipt_handle: str, **patch: object) -> None:
        updated = self._jobs.finish_if_owner(job_id, self._owner_id, **patch)
        if updated is None:
            logger.warning(
                "not finishing job; lease owned by another worker",
                extra={"job_id": job_id},
            )
            try:
                self._queue.ack(receipt_handle)
            except ValueError:
                return
            return

        if updated.status == "FAILED" and patch.get("status") == "FAILED":
            try:
                self._queue.fail(receipt_handle, str(patch.get("error") or "failed"))
            except ValueError:
                return
            return

        try:
            self._queue.ack(receipt_handle)
        except ValueError:
            return
