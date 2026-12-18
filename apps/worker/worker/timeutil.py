from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    return utc_now().replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_iso(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def lease_expiry_iso(lease_seconds: float) -> str:
    expiry = utc_now() + timedelta(seconds=lease_seconds)
    return expiry.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def is_lease_expired(lease_expires_at: Optional[str], now: Optional[datetime] = None) -> bool:
    expires = parse_iso(lease_expires_at)
    if expires is None:
        return True
    return (now or utc_now()) >= expires
