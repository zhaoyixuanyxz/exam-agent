"""Pytest 入口：在任何 `app` 导入之前设置独立测试库路径。"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_session_db_dir = Path(__file__).resolve().parent.parent / ".pytest_session_db"
_session_db_dir.mkdir(parents=True, exist_ok=True)
_fd, _tmp_db = tempfile.mkstemp(suffix=".db", dir=_session_db_dir)
os.close(_fd)
os.environ["EXAM_AGENT_TEST_DB_PATH"] = Path(_tmp_db).resolve().as_posix()

os.environ.setdefault("GATE_USER", "pytest-gate")
os.environ.setdefault("GATE_PASSWORD", "pytest-gate-secret")
os.environ.setdefault("SESSION_SECRET", "pytest-session-secret")

import fastapi.testclient as ftc
from fastapi.testclient import TestClient as _OrigTestClient


class GateAwareTestClient(_OrigTestClient):
    def __init__(self, *args, skip_gate_login: bool = False, **kwargs):
        self.skip_gate_login = skip_gate_login
        super().__init__(*args, **kwargs)

    def __enter__(self):
        super().__enter__()
        if not self.skip_gate_login:
            r = self.post(
                "/api/login",
                json={
                    "username": os.environ["GATE_USER"],
                    "password": os.environ["GATE_PASSWORD"],
                },
            )
            assert r.status_code == 200, r.text
        return self


ftc.TestClient = GateAwareTestClient

(Path(__file__).resolve().parent / ".pytest_tmp").mkdir(exist_ok=True)
