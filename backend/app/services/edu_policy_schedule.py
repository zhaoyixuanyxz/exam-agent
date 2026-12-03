from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

SH = ZoneInfo("Asia/Shanghai")


def next_monthly_run(now: datetime) -> datetime:
    if now.tzinfo is None:
        now = now.replace(tzinfo=SH)
    now = now.astimezone(SH)
    candidate = now.replace(day=1, hour=3, minute=0, second=0, microsecond=0)
    if now < candidate:
        return candidate
    if now.month == 12:
        return candidate.replace(year=now.year + 1, month=1)
    return candidate.replace(month=now.month + 1)