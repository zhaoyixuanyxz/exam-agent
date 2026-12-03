from datetime import datetime
from zoneinfo import ZoneInfo

from app.services.edu_policy_schedule import next_monthly_run

SH = ZoneInfo("Asia/Shanghai")


def test_next_run_before_and_after_third():
    before = datetime(2026, 12, 1, 2, 0, tzinfo=SH)
    assert next_monthly_run(before) == datetime(2026, 12, 1, 3, 0, tzinfo=SH)
    after = datetime(2026, 12, 1, 3, 1, tzinfo=SH)
    assert next_monthly_run(after) == datetime(2027, 1, 1, 3, 0, tzinfo=SH)