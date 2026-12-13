"""
Cross-process job lifecycle: HTTP API → filesystem queue → Python worker → result API.

Requires a prior `npm run build` so apps/api/dist/index.js exists.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
API_ENTRY = REPO_ROOT / "apps" / "api" / "dist" / "index.js"
WORKER_DIR = REPO_ROOT / "apps" / "worker"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _http_json(method: str, url: str, body: dict | None = None, timeout: float = 5.0):
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read().decode("utf-8")
            parsed = json.loads(payload) if payload else {}
            return response.status, parsed
    except urllib.error.HTTPError as err:
        payload = err.read().decode("utf-8")
        parsed = json.loads(payload) if payload else {}
        return err.code, parsed


def _wait_for_health(base_url: str, timeout_seconds: float = 10.0) -> None:
    deadline = time.time() + timeout_seconds
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            status, payload = _http_json("GET", f"{base_url}/health")
            if status == 200 and payload.get("status") == "ok":
                return
        except Exception as err:  # noqa: BLE001 — retry until timeout
            last_error = err
        time.sleep(0.1)
    raise TimeoutError(f"API did not become healthy at {base_url}: {last_error}")


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "data"
    directory.mkdir()
    return directory


def test_submit_process_and_fetch_result(data_dir: Path) -> None:
    if not API_ENTRY.is_file():
        pytest.skip("API is not built; run `npm run build` first")

    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "PORT": str(port),
        "DATA_DIR": str(data_dir),
        "LOG_LEVEL": "silent",
        "MAX_PROMPT_LENGTH": "4096",
        "MAX_TOKENS_LIMIT": "2048",
    }

    api = subprocess.Popen(
        ["node", str(API_ENTRY)],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        _wait_for_health(base_url)

        status, created = _http_json(
            "POST",
            f"{base_url}/api/v1/inference",
            {"prompt": "Explain how distributed message queues work.", "maxTokens": 32},
        )
        assert status == 201
        job_id = created["jobId"]
        assert created["status"] == "QUEUED"

        status, pending = _http_json("GET", f"{base_url}/api/v1/jobs/{job_id}")
        assert status == 200
        assert pending["status"] == "QUEUED"

        status, not_ready = _http_json("GET", f"{base_url}/api/v1/jobs/{job_id}/result")
        assert status == 202
        assert not_ready["status"] == "QUEUED"

        worker = subprocess.run(
            [sys.executable, "-m", "worker", "--once"],
            cwd=str(WORKER_DIR),
            env={**env, "LOG_LEVEL": "warning"},
            check=False,
            capture_output=True,
            text=True,
        )
        assert worker.returncode == 0, worker.stderr or worker.stdout

        status, completed = _http_json("GET", f"{base_url}/api/v1/jobs/{job_id}")
        assert status == 200
        assert completed["status"] == "COMPLETED"

        status, result = _http_json("GET", f"{base_url}/api/v1/jobs/{job_id}/result")
        assert status == 200
        assert result["status"] == "COMPLETED"
        assert str(result["result"]).startswith("[PLACEHOLDER_INFERENCE]")

        status, missing = _http_json("GET", f"{base_url}/api/v1/jobs/does-not-exist")
        assert status == 404
    finally:
        api.terminate()
        try:
            api.wait(timeout=5)
        except subprocess.TimeoutExpired:
            api.kill()
