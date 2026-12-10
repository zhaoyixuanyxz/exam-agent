from __future__ import annotations

import logging
import secrets
from typing import Callable

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["session"])

_ALLOW_EXACT = {"/api/login", "/api/logout"}


class LoginBody(BaseModel):
    username: str = ""
    password: str = ""


def _gate_configured() -> bool:
    return bool((settings.gate_user or "").strip() and (settings.gate_password or "") and (settings.session_secret or "").strip())


def resolve_session_middleware_secret(session_secret: str) -> str:
    """Signing key for SessionMiddleware. Empty setting → process-local random (login still gated)."""
    s = (session_secret or "").strip()
    if s:
        return s
    return secrets.token_hex(32)


class SessionGateMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable):
        path = request.url.path
        if path in _ALLOW_EXACT or not (
            path.startswith("/api/") or path == "/api" or path.startswith("/export-files/")
        ):
            return await call_next(request)
        if path.startswith("/export-files") and path.rstrip("/") == "/export-files":
            if request.session.get("gate_ok") is True:
                return await call_next(request)
            return JSONResponse({"detail": "未登录"}, status_code=401)
        if request.session.get("gate_ok") is True:
            return await call_next(request)
        return JSONResponse({"detail": "未登录"}, status_code=401)


@router.post("/login")
def login(body: LoginBody, request: Request) -> dict:
    if not _gate_configured():
        logger.error("GATE_USER/GATE_PASSWORD/SESSION_SECRET missing")
        raise HTTPException(401, "账号或密码不对")
    user_ok = (body.username or "").strip() == (settings.gate_user or "").strip()
    pass_ok = (body.password or "") == (settings.gate_password or "")
    if not user_ok or not pass_ok:
        raise HTTPException(401, "账号或密码不对")
    request.session["gate_ok"] = True
    return {"ok": True}


@router.post("/logout")
def logout(request: Request) -> dict:
    request.session.clear()
    return {"ok": True}


@router.get("/session")
def session_status(request: Request) -> dict:
    if request.session.get("gate_ok") is True:
        return {"ok": True}
    raise HTTPException(401, "未登录")