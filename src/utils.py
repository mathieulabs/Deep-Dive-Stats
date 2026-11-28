# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Deep Dive Stats contributors
from datetime import date, datetime, timedelta

from aqt import mw

from .const import DEFAULT_ROLLOVER_HOUR, Config
from .i18n import N_, tr_name, unit_sep

_EPOCH_DAY = date(1970, 1, 1)

try:
    from anki.consts import REVLOG_RESCHED
except ImportError:
    REVLOG_RESCHED = 4


def sql_id_list(ids) -> str:
    """Format ids as a SQL list: (1, 2, 3)."""
    return "(" + ", ".join(str(int(i)) for i in ids) + ")"


_ROLLOVER_CACHE = [None, 0.0, None]
_ROLLOVER_TTL_S = 2.0


def rollover_hour():
    # get_preferences() serializes the whole preferences protobuf through the
    # Rust backend and was called dozens of times per screen. The rollover hour
    # rarely changes, so it is cached for a few seconds (and re-read after a
    # profile or collection switch).
    try:
        import time as _time

        col = mw.col
        now = _time.monotonic()
        if (
            _ROLLOVER_CACHE[0] is not None
            and _ROLLOVER_CACHE[2] == id(col)
            and now - _ROLLOVER_CACHE[1] < _ROLLOVER_TTL_S
        ):
            return _ROLLOVER_CACHE[0]
        value = col.get_preferences().scheduling.rollover
        _ROLLOVER_CACHE[0] = value
        _ROLLOVER_CACHE[1] = now
        _ROLLOVER_CACHE[2] = id(col)
        return value
    except Exception:
        pass

    try:
        if mw.col and mw.col.conf:
            return mw.col.conf.get('rollover', DEFAULT_ROLLOVER_HOUR)
    except Exception:
        pass

    return DEFAULT_ROLLOVER_HOUR


def get_rollover_offset_ms():
    """The rollover hour as a UTC offset in ms, for today's time zone. Only for bins of
    a fixed length (hours, minutes): days use get_logical_day_sql, which follows clock
    changes."""
    off_h = rollover_hour()
    now = datetime.now()
    rollover_dt = now.replace(hour=off_h, minute=0, second=0, microsecond=0)
    return int(rollover_dt.timestamp() * 1000) % 86400000


def get_daystart_epoch_sql(column_name: str, is_ms: bool = True) -> str:
    """
    SQL fragment giving the start (epoch ms) of the Anki day a timestamp column falls in,
    with the user's rollover hour, local time zone and daylight saving time.

    The result is the real instant of local midnight of that logical day (the same value as
    int(datetime(y, m, d).timestamp() * 1000) in Python). Without the final 'utc' modifier
    SQLite returns local midnight written as if it were UTC: turned back into a date with
    datetime.fromtimestamp() it lands on the previous day west of UTC (the Americas), and it
    never matches the day keys built in Python anywhere but in UTC.

    The rollover hours are taken off the local time, not off UTC: off UTC, a review made
    in the first hours after a clock change took the other offset and landed on the
    wrong day (the night after the switch to winter time counted for the next day).
    """
    off_h = rollover_hour()
    unixepoch = " 'unixepoch', "
    offset_str = f" '-{off_h} hours', " if off_h else ""
    col_modifier = f"{column_name} / 1000" if is_ms else column_name

    return f"(CAST(STRFTIME('%s', {col_modifier},{unixepoch}'localtime',{offset_str}'start of day', 'utc') AS INT) * 1000)"


def get_logical_day_sql(column_name: str, is_ms: bool = True) -> str:
    """SQL fragment giving the Anki day a timestamp column falls in, as a day number
    (days since 1970-01-01 of its date), in local time with the rollover hour.

    Consecutive days are consecutive numbers, also across a clock change: an offset
    taken once (for "now") put the reviews of the first hours after the change on the
    wrong day."""
    off_h = rollover_hour()
    offset_str = f" '-{off_h} hours'," if off_h else ""
    col_modifier = f"{column_name} / 1000" if is_ms else column_name
    return f"CAST(julianday(DATE({col_modifier}, 'unixepoch', 'localtime',{offset_str} 'start of day')) - 2440587.5 AS INT)"


def logical_day_number(ms: int) -> int:
    """Python side of get_logical_day_sql: the Anki day number of a timestamp (ms)."""
    if ms < 0:
        # Windows can't convert times before 1970 (OSError); nothing was reviewed then.
        return -1
    day = (datetime.fromtimestamp(ms / 1000) - timedelta(hours=rollover_hour())).date()
    return (day - _EPOCH_DAY).days


_HOME_DECK = "(CASE WHEN cards.odid > 0 THEN cards.odid ELSE cards.did END)"


def home_deck_sql(alias="cards"):
    """SQL expression for a card's home deck id (original deck when in a filtered deck)."""
    return f"(CASE WHEN {alias}.odid > 0 THEN {alias}.odid ELSE {alias}.did END)"


def revlog_ms_sql(col="revlog.id"):
    """SQL expression normalizing revlog.id (epoch ms or legacy epoch s) to epoch ms."""
    return f"(CASE WHEN {col} > 1000000000000 THEN {col} ELSE {col} * 1000 END)"


def mix_hex(a, b, k=0.5):
    """Blend two #rrggbb hex colors by factor k in [0, 1]."""
    try:
        ra, rb = int(a.lstrip("#")[:6], 16), int(b.lstrip("#")[:6], 16)
    except (ValueError, AttributeError):
        return b
    return "#%02x%02x%02x" % tuple(
        int(round(((ra >> s) & 255) + (((rb >> s) & 255) - ((ra >> s) & 255)) * k))
        for s in (16, 8, 0)
    )


def split_excluded(excluded):
    """Split the excluded list into (deck ids, deleted cards excluded).

    The list holds deck ids and may also hold the string "deleted" (Deleted Cards row).
    """
    ids = []
    deleted = False
    for x in (excluded or []):
        if isinstance(x, str) and x == "deleted":
            deleted = True
            continue
        try:
            ids.append(int(x))
        except (TypeError, ValueError):
            continue
    return ids, deleted


def excluded_not_in_clause(excluded):
    """SQL clause (starts with AND) leaving out excluded decks and, if listed, deleted cards."""
    ids, deleted = split_excluded(excluded)
    if ids and deleted:
        return f"AND ({_HOME_DECK} NOT IN {sql_id_list(ids)} AND {_HOME_DECK} IS NOT NULL)"
    if ids:
        return f"AND ({_HOME_DECK} NOT IN {sql_id_list(ids)} OR {_HOME_DECK} IS NULL)"
    if deleted:
        return f"AND {_HOME_DECK} IS NOT NULL"
    return ""


def excluded_decks_clause(excluded_dids: list = None):
    """SQL clause (starts with AND) that leaves out the excluded decks.

    A card in a filtered deck counts for its home deck. On the deck overview
    only the current deck and its children are kept. Returns '' when nothing
    is excluded or when lifetime stats are on in the browser.
    """
    if not excluded_dids:
        return ''
    from .config import read_config_dict

    conf = read_config_dict()
    if conf.get(Config.BROWSER_LIFETIME_STATS, False) and mw.state != 'overview':
        return ''
    excluded_ids, deleted_excluded = split_excluded(excluded_dids)
    keep_deleted = (
        conf.get(Config.INCLUDE_DELETED_CARDS, False)
        and mw.state != 'overview'
        and not deleted_excluded
    )
    if keep_deleted:
        # Reviews of deleted cards have no deck, and NOT IN would drop them.
        return excluded_not_in_clause(excluded_ids)
    if mw.state == 'overview':
        pool = mw.col.decks.deck_and_child_ids(mw.col.decks.current().get('id'))
    else:
        pool = [d.id for d in mw.col.decks.all_names_and_ids()]
    kept = [d for d in pool if d not in excluded_ids]
    return f'AND {_HOME_DECK} IN {sql_id_list(kept)}'


# Short units the stat cards and tables pass to format_hours() (saved in the settings).
_UNIT_NAMES = (N_("h"), N_("min"), N_("hrs"))


def format_hours(hours: float, precision: int = None, use_decimal=True, hrs_text="", min_text=""):
    """Format a duration given in hours.

    Decimal mode shows hours above 1 and minutes below. Otherwise h:mm, or m:ss
    under an hour. hrs_text and min_text are optional unit suffixes.
    """
    if precision is None:
        from .details.logic.formatting import stats_precision
        precision = stats_precision()

    if use_decimal:
        from .details.logic.formatting import fmt_num
        # Units may come with their own leading space (" min"): one space only.
        hrs_text, min_text = str(hrs_text or "").strip(), str(min_text or "").strip()
        # Units come from the tab settings, saved in English ("hrs"): shown translated.
        hrs_text, min_text = tr_name(hrs_text), tr_name(min_text)
        sep = unit_sep()
        if hours == 0:
            return f"0{sep}{min_text}" if min_text else "0"
        if hours > 1:
            value, unit = fmt_num(hours, precision), hrs_text
        else:
            value, unit = fmt_num(hours * 60, precision), min_text
        return f"{value}{sep}{unit}" if unit else str(value)

    total_seconds = int(round(hours * 3600))
    if hours > 1:
        return f"{total_seconds // 3600}:{total_seconds % 3600 // 60:02d}"
    return f"{total_seconds // 60}:{total_seconds % 60:02d}"


def excluded_day_rules():
    """Excluded dates as (start_ms, end_ms, deck_ids) rules; deck_ids None means all decks.

    The setting holds entries that are either 'YYYY-MM-DD' / 'YYYY-MM-DD..YYYY-MM-DD'
    (all decks) or {"dates": <same text>, "decks": [deck ids]}. A day starts at the
    rollover hour. Bad entries are ignored.
    """
    try:
        from .config import read_config_dict

        raw = read_config_dict().get(Config.EXCLUDED_DATES, []) or []
    except Exception:
        return []
    off_h = rollover_hour()
    out = []
    for entry in raw:
        try:
            decks = None
            if isinstance(entry, dict):
                text = entry.get("dates", "")
                ids = [int(x) for x in (entry.get("decks") or [])]
                decks = ids or None
            else:
                text = entry
            first, _, last = str(text).strip().partition("..")
            d1 = datetime.strptime(first.strip(), "%Y-%m-%d")
            d2 = datetime.strptime(last.strip(), "%Y-%m-%d") if last.strip() else d1
            if d2 < d1:
                d1, d2 = d2, d1
            start = d1.replace(hour=off_h)
            end = (d2 + timedelta(days=1)).replace(hour=off_h)
            out.append((int(start.timestamp() * 1000), int(end.timestamp() * 1000), decks))
        except Exception:
            continue
    return out


def excluded_days_need_cards():
    """True when a rule is limited to decks, so the query must join `cards`."""
    return any(r[2] for r in excluded_day_rules())


def revlog_id_range_sql(start_ms, end_ms, col="revlog.id"):
    """Indexed SQLite range predicate equivalent to:
    (CASE WHEN col > 1000000000000 THEN col ELSE col * 1000 END) >= start_ms AND < end_ms."""
    s, e = int(start_ms), int(end_ms)
    ms_lo = max(1000000000001, s)
    sec_lo = (s + 999) // 1000
    sec_hi = min(1000000000001, (e + 999) // 1000)
    return f"(({col} >= {ms_lo} AND {col} < {e}) OR ({col} >= {sec_lo} AND {col} < {sec_hi}))"


def excluded_days_clause(column="revlog.id"):
    """SQL clause (starts with AND) that leaves out reviews done on excluded dates.

    `column` is the revlog id column (ms timestamp, or seconds on old data).
    Rules limited to decks use the home deck of `cards`, which the query must join.
    Returns '' when no date is excluded.
    """
    rules = excluded_day_rules()
    if not rules:
        return ""
    ms = f"(CASE WHEN {column} > 1000000000000 THEN {column} ELSE {column} * 1000 END)"
    parts = []
    for a, b, decks in rules:
        cond = f"({ms} >= {a} AND {ms} < {b})"
        if decks:
            try:
                ids = set()
                for d in decks:
                    ids.update(mw.col.decks.deck_and_child_ids(d))
                ids = sorted(ids) or list(decks)
            except Exception:
                ids = list(decks)
            cond = f"({cond} AND COALESCE({_HOME_DECK} IN {sql_id_list(ids)}, 0))"
        parts.append(cond)
    return f"AND NOT ({' OR '.join(parts)})"

