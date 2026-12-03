from __future__ import annotations

from pathlib import Path

from app.config import settings


def artifact_download_url(abs_path: str) -> str:
    """Return /export-files/... path relative to settings.export_dir, or empty."""
    root = settings.export_dir.resolve()
    try:
        rel = Path(abs_path).resolve().relative_to(root)
        return f"/export-files/{rel.as_posix()}"
    except ValueError:
        return ""