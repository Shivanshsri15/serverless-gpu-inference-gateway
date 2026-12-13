from __future__ import annotations

import argparse
import logging
import time

from worker.config import load_config
from worker.inference_handler import PlaceholderInferenceHandler
from worker.job_processor import JobProcessor
from worker.local_file_job_repository import LocalFileJobRepository
from worker.local_file_queue import LocalFileQueue


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(message)s",
    )


def build_processor(data_dir: str) -> JobProcessor:
    return JobProcessor(
        queue=LocalFileQueue(data_dir),
        job_repository=LocalFileJobRepository(data_dir),
        inference_handler=PlaceholderInferenceHandler(),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Local inference worker")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Process at most one queued job then exit (for tests)",
    )
    args = parser.parse_args()

    config = load_config()
    configure_logging(config.log_level)
    processor = build_processor(config.data_dir)

    logging.info(
        '{"msg":"worker started","data_dir":"%s","poll_interval_seconds":%s,"once":%s}',
        config.data_dir,
        config.poll_interval_seconds,
        str(args.once).lower(),
    )

    if args.once:
        processor.process_once()
        return

    while True:
        handled = processor.process_once()
        if not handled:
            time.sleep(config.poll_interval_seconds)


if __name__ == "__main__":
    main()