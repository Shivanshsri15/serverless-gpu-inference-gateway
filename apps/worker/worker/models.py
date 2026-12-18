from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

JobStatus = Literal["QUEUED", "PROCESSING", "COMPLETED", "FAILED"]


@dataclass
class JobRecord:
    job_id: str
    prompt: str
    max_tokens: int
    status: JobStatus
    created_at: str
    started_at: Optional[str]
    completed_at: Optional[str]
    result: Optional[str]
    error: Optional[str]
    owner_id: Optional[str] = None
    lease_expires_at: Optional[str] = None

    def to_json_dict(self) -> dict:
        return {
            "jobId": self.job_id,
            "prompt": self.prompt,
            "maxTokens": self.max_tokens,
            "status": self.status,
            "createdAt": self.created_at,
            "startedAt": self.started_at,
            "completedAt": self.completed_at,
            "result": self.result,
            "error": self.error,
            "ownerId": self.owner_id,
            "leaseExpiresAt": self.lease_expires_at,
        }

    @classmethod
    def from_json_dict(cls, data: dict) -> JobRecord:
        return cls(
            job_id=str(data["jobId"]),
            prompt=str(data["prompt"]),
            max_tokens=int(data["maxTokens"]),
            status=data["status"],
            created_at=str(data["createdAt"]),
            started_at=data.get("startedAt"),
            completed_at=data.get("completedAt"),
            result=data.get("result"),
            error=data.get("error"),
            owner_id=data.get("ownerId"),
            lease_expires_at=data.get("leaseExpiresAt"),
        )


@dataclass
class DequeuedMessage:
    receipt_handle: str
    job_id: str