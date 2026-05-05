"""Anti-detection guards: rate limit, quiet hours, organic skip.

Configurable via env vars (defaults in brackets):
  DM_RATE_LIMIT_PER_HOUR  [25]   max DM-class sends in any rolling 60 min
  QUIET_HOURS_START       [1]    inclusive, in audience local hour (0-23)
  QUIET_HOURS_END         [7]    exclusive, in audience local hour (0-23)
  SKIP_PROBABILITY        [0.10] fraction of matched comments randomly skipped
  TZ_OFFSET_HOURS         [5]    audience offset from UTC (Asia/Karachi = +5)

Set QUIET_HOURS_START == QUIET_HOURS_END to disable quiet hours.
Set SKIP_PROBABILITY=0 to disable organic skip.
Set DM_RATE_LIMIT_PER_HOUR very high to effectively disable rate limit.
"""
import os
import random
import time
from datetime import datetime, timedelta, timezone

DM_RATE_LIMIT_PER_HOUR = int(os.environ.get("DM_RATE_LIMIT_PER_HOUR", 25))
QUIET_HOURS_START = int(os.environ.get("QUIET_HOURS_START", 1))
QUIET_HOURS_END = int(os.environ.get("QUIET_HOURS_END", 7))
SKIP_PROBABILITY = float(os.environ.get("SKIP_PROBABILITY", 0.10))
TZ_OFFSET_HOURS = int(os.environ.get("TZ_OFFSET_HOURS", 5))


def audience_hour() -> int:
    """Current hour (0-23) in the audience timezone."""
    now = datetime.now(timezone.utc) + timedelta(hours=TZ_OFFSET_HOURS)
    return now.hour


def is_quiet_hours() -> bool:
    """True if the audience local hour is inside the quiet window."""
    if QUIET_HOURS_START == QUIET_HOURS_END:
        return False
    h = audience_hour()
    if QUIET_HOURS_START < QUIET_HOURS_END:
        return QUIET_HOURS_START <= h < QUIET_HOURS_END
    # window wraps midnight (e.g., 22 to 7)
    return h >= QUIET_HOURS_START or h < QUIET_HOURS_END


def trim_dm_log(state: dict) -> None:
    """Drop dm_log entries older than 1 hour."""
    cutoff = int(time.time()) - 3600
    state["dm_log"] = [e for e in state.get("dm_log") or [] if e.get("ts", 0) >= cutoff]


def dms_in_last_hour(state: dict) -> int:
    trim_dm_log(state)
    return len(state.get("dm_log") or [])


def can_send_dm(state: dict) -> bool:
    return dms_in_last_hour(state) < DM_RATE_LIMIT_PER_HOUR


def record_dm(state: dict, kind: str) -> None:
    """Log a DM-class send for rate limiting. kind: 'private_reply' | 'dm'."""
    state.setdefault("dm_log", []).append({"ts": int(time.time()), "type": kind})


def should_skip_organic() -> bool:
    """Random skip — keeps reply-rate under 100% so it doesn't fingerprint as bot."""
    return random.random() < SKIP_PROBABILITY
