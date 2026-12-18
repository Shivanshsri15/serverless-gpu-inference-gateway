from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class WorkerConfig:
    data_dir: str
    poll_interval_seconds: float
    stale_after_seconds: float
    log_level: str


def load_config() -> WorkerConfig:
    data_dir = os.environ.get("DATA_DIR", "./data").strip() or "./data"
    poll_interval_seconds = _positive_float(
        os.environ.get("WORKER_POLL_INTERVAL_SECONDS", "1"),
        "WORKER_POLL_INTERVAL_SECONDS",
    )
    stale_after_seconds = _non_negative_float(
        os.environ.get("WORKER_STALE_AFTER_SECONDS", "30"),
        "WORKER_STALE_AFTER_SECONDS",
    )

    return WorkerConfig(
        data_dir=data_dir,
        poll_interval_seconds=poll_interval_seconds,
        stale_after_seconds=stale_after_seconds,
        log_level=os.environ.get("LOG_LEVEL", "info").strip() or "info",
    )


def _positive_float(raw: str, name: str) -> float:
    value = _parse_float(raw, name)
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


def _non_negative_float(raw: str, name: str) -> float:
    value = _parse_float(raw, name)
    if value < 0:
        raise ValueError(f"{name} must be >= 0")
    return value


def _parse_float(raw: str, name: str) -> float:
    try:
        return float(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid {name}: {raw}") from exc