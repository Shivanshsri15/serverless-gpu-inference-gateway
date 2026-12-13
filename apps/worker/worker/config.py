from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class WorkerConfig:
    data_dir: str
    poll_interval_seconds: float
    log_level: str


def load_config() -> WorkerConfig:
    data_dir = os.environ.get("DATA_DIR", "./data").strip() or "./data"
    poll_raw = os.environ.get("WORKER_POLL_INTERVAL_SECONDS", "1").strip()
    try:
        poll_interval_seconds = float(poll_raw)
    except ValueError as exc:
        raise ValueError(f"Invalid WORKER_POLL_INTERVAL_SECONDS: {poll_raw}") from exc
    if poll_interval_seconds <= 0:
        raise ValueError("WORKER_POLL_INTERVAL_SECONDS must be positive")

    return WorkerConfig(
        data_dir=data_dir,
        poll_interval_seconds=poll_interval_seconds,
        log_level=os.environ.get("LOG_LEVEL", "info").strip() or "info",
    )