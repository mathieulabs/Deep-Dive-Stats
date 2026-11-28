# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Deep Dive Stats contributors
from datetime import datetime, timedelta


DAY_MS = 86400000
TWO_DAYS_MS = 2 * DAY_MS


def resolve_adaptive_zoom_window(
    zoomed_slice,
    date_keys=("logical_date", "date"),
    date_formats=("%Y-%m-%d", "%Y/%m/%d"),
    max_span_ms=TWO_DAYS_MS,
):
    """Return parsed date bounds for adaptive zoom when the visible range is <= 2 days."""
    if not zoomed_slice or len(zoomed_slice) < 2:
        return None

    first_label = _get_date_label(zoomed_slice[0], date_keys)
    last_label = _get_date_label(zoomed_slice[-1], date_keys)
    if not first_label or not last_label:
        return None

    # Already sub-day data (e.g. TODAY/YESTERDAY hi-res bins).
    if " " in first_label or " " in last_label:
        return None

    first_dt = None
    last_dt = None
    for fmt in date_formats:
        try:
            first_dt = datetime.strptime(first_label, fmt)
            last_dt = datetime.strptime(last_label, fmt)
            break
        except ValueError:
            continue
    if first_dt is None or last_dt is None:
        return None

    span_ms = int((last_dt - first_dt).total_seconds() * 1000)
    if not (0 < span_ms <= int(max_span_ms)):
        return None

    return {
        "first_dt": first_dt,
        "last_dt": last_dt,
        "span_ms": span_ms,
        "first_label": first_label,
        "last_label": last_label,
    }


def build_adaptive_fetch_bounds(first_dt, last_dt, offset_seconds=0):
    """[start, end) in epoch ms of the Anki days first_dt .. last_dt (dates as naive local
    datetimes at midnight, offset_seconds = rollover hour). Added on the local time, so a
    day with a clock change keeps its 23 or 25 hours."""
    offset = timedelta(seconds=float(offset_seconds or 0))
    start_ms = int((first_dt + offset).timestamp() * 1000)
    end_ms = int((last_dt + offset + timedelta(days=1)).timestamp() * 1000)
    return start_ms, end_ms


def _get_date_label(item, date_keys):
    if not isinstance(item, dict):
        return ""
    for key in date_keys or ():
        value = str(item.get(key, "") or "").strip()
        if value:
            return value
    return ""


