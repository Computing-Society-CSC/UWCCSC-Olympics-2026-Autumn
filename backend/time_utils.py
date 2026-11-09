"""China local time for the Olympics schedule and release rules."""
from datetime import datetime, timedelta, timezone

CHINA_TIME = timezone(timedelta(hours=8))


def china_now():
    """Return China wall-clock time, matching the schedule's stored datetimes."""
    return datetime.now(CHINA_TIME).replace(tzinfo=None)
