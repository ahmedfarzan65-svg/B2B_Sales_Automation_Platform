"""Pure scheduling math (FR-SND-01/05, NFR-PERF-03). No database, no drift.

Every slot is computed from the day's opening time plus index * interval (never from the previous slot),
so rounding errors cannot accumulate across 100,000 sends.
"""
import random
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from shared.windows import DEFAULT, next_in_window

MAX_JITTER = 180.0


def day_bounds(day, window, tz):
    return (datetime.combine(day, time.fromisoformat(window["start"]), tz),
            datetime.combine(day, time.fromisoformat(window["end"]), tz))


def plan_slots(start, count, *, daily_cap, window=None, tz_name="UTC", rng=None, jitter=MAX_JITTER, max_days=3660):
    """Yield `count` send times >= start, inside the window, at most `daily_cap` per day.

    `daily_cap` is an int or a callable(date) -> int (used for warm-up ramps).
    """
    window = window or DEFAULT
    rng = rng or random.Random()
    tz = ZoneInfo(tz_name or "UTC")
    day, produced = start.astimezone(tz).date(), 0
    for _ in range(max_days):
        if produced >= count:
            return
        if day.weekday() in window["days"]:
            opens, closes = day_bounds(day, window, tz)
            opens = max(opens, start.astimezone(tz))
            cap = daily_cap(day) if callable(daily_cap) else daily_cap
            seconds = (closes - opens).total_seconds()
            if seconds > 0 and cap > 0:
                full = (closes - day_bounds(day, window, tz)[0]).total_seconds()
                n = min(count - produced, max(1, int(cap * seconds / full)))
                interval = seconds / n
                spread = min(interval * 0.9, jitter)
                base = opens.timestamp()
                for i in range(n):
                    yield datetime.fromtimestamp(base + i * interval + rng.random() * spread, start.tzinfo)
                produced += n
        day += timedelta(days=1)


def next_allowed(moment, windows):
    """First instant >= moment inside every (window, timezone) pair; falls back to the first window."""
    current = moment
    for _ in range(20):
        previous = current
        for window, tz_name in windows:
            current = next_in_window(current, window or DEFAULT, tz_name)
        if current == previous:
            return current
    return next_in_window(moment, windows[0][0] or DEFAULT, windows[0][1])


def jittered(moment, windows, rng=random):
    """A window-respecting time shortly after `moment` (FR-SND-01)."""
    base = next_allowed(moment, windows)
    candidate = base + timedelta(seconds=rng.uniform(1, MAX_JITTER))
    return candidate if next_allowed(candidate, windows) == candidate else base
