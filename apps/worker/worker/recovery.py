from __future__ import annotations

import logging

from worker.local_file_job_repository import LocalFileJobRepository
from worker.local_file_queue import LocalFileQueue
from worker.timeutil import is_lease_expired, parse_iso, utc_now

logger = logging.getLogger(__name__)


class WorkerRecovery:
    """Reclaim crash leftovers using job leases, without mutating terminal jobs."""

    def __init__(
        self,
        queue: LocalFileQueue,
        job_repository: LocalFileJobRepository,
        stale_after_seconds: float,
    ) -> None:
        self._queue = queue
        self._jobs = job_repository
        self._stale_after_seconds = stale_after_seconds

    def run(self) -> None:
        self._reconcile_processing_messages()
        self._release_expired_processing_jobs()
        self._reenqueue_orphaned_queued_jobs()

    def _reconcile_processing_messages(self) -> None:
        for receipt_handle, job_id in self._queue.processing_messages():
            job = self._jobs.get(job_id)
            if job is None:
                logger.warning(
                    "queue message has no job record", extra={"job_id": job_id}
                )
                self._queue.fail(receipt_handle, "job record not found")
                continue
            if job.status in ("COMPLETED", "FAILED"):
                self._queue.ack(receipt_handle)
                logger.info(
                    "acked leftover queue message for terminal job",
                    extra={"job_id": job_id, "status": job.status},
                )
                continue
            if job.status == "PROCESSING" and not is_lease_expired(job.lease_expires_at):
                continue
            released = self._jobs.reset_to_queued(job_id)
            if released is None or released.status in ("COMPLETED", "FAILED"):
                self._queue.ack(receipt_handle)
                continue
            self._queue.requeue(receipt_handle)
            logger.info("requeued expired processing message", extra={"job_id": job_id})

    def _release_expired_processing_jobs(self) -> None:
        """Handle crash-after-requeue: job still PROCESSING, message already pending."""
        for job in self._jobs.iter_jobs():
            if job.status != "PROCESSING":
                continue
            if not is_lease_expired(job.lease_expires_at):
                continue
            released = self._jobs.reset_to_queued(job.job_id)
            if released is not None and released.status == "QUEUED":
                logger.info(
                    "released expired processing lease", extra={"job_id": job.job_id}
                )

    def _reenqueue_orphaned_queued_jobs(self) -> None:
        now = utc_now()
        for job in self._jobs.iter_jobs():
            if job.status != "QUEUED":
                continue
            created = parse_iso(job.created_at)
            if created is None or (now - created).total_seconds() < self._stale_after_seconds:
                continue
            if self._queue.enqueue_orphan(job.job_id):
                logger.info("re-enqueued orphaned QUEUED job", extra={"job_id": job.job_id})
