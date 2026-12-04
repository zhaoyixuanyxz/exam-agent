from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

_CATALOG_PATH = Path(__file__).resolve().parent.parent / "data" / "resource_directory.json"


@lru_cache(maxsize=1)
def load_catalog() -> list[dict[str, Any]]:
    return json.loads(_CATALOG_PATH.read_text(encoding="utf-8"))


def _norm(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip().lower()
    return text or None


def filter_items(
    items: list[dict[str, Any]],
    *,
    kind: str | None = None,
    stage: str | None = None,
    subject: str | None = None,
) -> list[dict[str, Any]]:
    kind_n = _norm(kind)
    stage_n = _norm(stage)
    subject_n = _norm(subject)
    out: list[dict[str, Any]] = []
    for row in items:
        if kind_n is not None and str(row.get("kind", "")).lower() != kind_n:
            continue
        stages = [str(x).lower() for x in row.get("stages") or []]
        subjects = [str(x).lower() for x in row.get("subjects") or []]
        if stage_n is not None and stage_n not in stages:
            continue
        if subject_n is not None and subject_n not in subjects:
            continue
        out.append(row)
    return out