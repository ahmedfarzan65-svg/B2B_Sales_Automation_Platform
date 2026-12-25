"""Sending windows: {"days": [0..6] (Mon=0), "start": "HH:MM", "end": "HH:MM"}."""
import re
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from rest_framework import serializers

_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
DEFAULT = {"days": [0, 1, 2, 3, 4], "start": "09:00", "end": "17:00"}


def validate_window(value):
    if not value:
        return dict(DEFAULT)
    days = value.get("days") if isinstance(value, dict) else None
    if (not isinstance(days, list) or not days or any(d not in range(7) for d in days)
            or not _HHMM.match(str(value.get("start", ""))) or not _HHMM.match(str(value.get("end", "")))
            or value["start"] >= value["end"]):
        raise serializers.ValidationError("Give at least one weekday and a start time before the end time.")
    return {"days": sorted(set(days)), "start": value["start"], "end": value["end"]}


def next_in_window(moment, window, tz_name):
    """The first instant >= moment that falls inside the window in tz_name. Returns aware UTC-compatible."""
    window = window or DEFAULT
    tz = ZoneInfo(tz_name or "UTC")
    local = moment.astimezone(tz)
    start, end = time.fromisoformat(window["start"]), time.fromisoformat(window["end"])
    for offset in range(8):
        day = local.date() + timedelta(days=offset)
        if day.weekday() not in window["days"]:
            continue
        opens = datetime.combine(day, start, tz)
        closes = datetime.combine(day, end, tz)
        if offset == 0 and opens <= local < closes:
            return moment
        if opens > local:
            return opens.astimezone(moment.tzinfo)
    return moment + timedelta(days=7)


def in_window(moment, window, tz_name):
    return next_in_window(moment, window, tz_name) == moment
