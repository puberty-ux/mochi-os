"""Events for the calendar panel, read from what the Calendar app saved.

GNOME Calendar keeps events with Evolution Data Server: local calendars as
.ics files, online ones (Google, Nextcloud…) in small SQLite caches. Reading
those files is instant and needs no extra service running all day. This only
reads. Repeating events follow the common rules (every N days, weeks, months
or years, until a date or a number of times, on chosen weekdays); anything
more unusual shows its first date only.
"""

import datetime
import glob
import os
import sqlite3

DAYS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")


def _unfold(text):
    return text.replace("\r\n", "\n").replace("\n ", "").replace("\n\t", "")


def _when(value, params):
    """A DTSTART/DTEND value -> (local datetime, all day?)."""
    value = value.strip()
    if "VALUE=DATE" in params or len(value) == 8:
        return datetime.datetime.strptime(value[:8], "%Y%m%d"), True
    when = datetime.datetime.strptime(value.rstrip("Z")[:15], "%Y%m%dT%H%M%S")
    zone = next((p[5:].strip('"') for p in params if p.startswith("TZID=")), None)
    if value.endswith("Z"):
        when = when.replace(tzinfo=datetime.timezone.utc).astimezone().replace(tzinfo=None)
    elif zone:
        try:
            import zoneinfo
            name = zone.split("/", 3)[-1] if zone.startswith("/") else zone
            when = when.replace(tzinfo=zoneinfo.ZoneInfo(name)).astimezone().replace(tzinfo=None)
        except (KeyError, ValueError, OSError, ImportError):
            pass
    return when, False


def _plain(value):
    return value.replace("\\n", " ").replace("\\N", " ").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")


def parse(text):
    """Every VEVENT in an iCalendar text."""
    out, event, depth = [], None, 0
    for line in _unfold(text).split("\n"):
        if line == "BEGIN:VEVENT":
            event, depth = {"exdates": set()}, 0
        elif event is not None and line.startswith("BEGIN:"):
            depth += 1                    # an alarm inside the event
        elif event is not None and depth and line.startswith("END:"):
            depth -= 1
        elif line == "END:VEVENT" and event is not None:
            if "start" in event:
                out.append(event)
            event = None
        elif event is not None and not depth and ":" in line:
            head, value = line.split(":", 1)
            name, *params = head.split(";")
            try:
                if name == "SUMMARY":
                    event["title"] = _plain(value)
                elif name == "DTSTART":
                    event["start"], event["all_day"] = _when(value, params)
                elif name == "DTEND":
                    event["end"] = _when(value, params)[0]
                elif name == "RRULE":
                    event["rule"] = dict(p.split("=", 1) for p in value.split(";") if "=" in p)
                elif name == "EXDATE":
                    event["exdates"].update(_when(v, params)[0].date() for v in value.split(","))
                elif name == "STATUS" and value == "CANCELLED":
                    event["exdates"].add("all")
            except ValueError:
                continue
    return [e for e in out if "all" not in e["exdates"]]


def _months(day, n):
    month = day.month - 1 + n
    try:
        return day.replace(year=day.year + month // 12, month=month % 12 + 1)
    except ValueError:                    # 31st in a short month: skipped, like the standard says
        return None


def occurs(event, first, last):
    """The dates (first…last) on which an event happens."""
    start = event["start"].date()
    end = event.get("end", event["start"])
    length = max(0, (end.date() - start).days - (1 if event["all_day"] or end.time() == datetime.time(0) else 0)) \
        if end > event["start"] else 0
    rule = event.get("rule")
    starts = []
    if not rule:
        starts = [start]
    else:
        step = max(1, int(rule.get("INTERVAL", 1)))
        until = datetime.datetime.strptime(rule["UNTIL"][:8], "%Y%m%d").date() if "UNTIL" in rule else last
        count = int(rule["COUNT"]) if "COUNT" in rule else None
        freq, n = rule.get("FREQ"), 0
        days = [DAYS.index(d) for d in rule.get("BYDAY", "").split(",") if d in DAYS]
        for i in range(0, 5000):
            if freq == "DAILY":
                batch = [start + datetime.timedelta(days=i * step)]
            elif freq == "WEEKLY":
                monday = start - datetime.timedelta(days=start.weekday()) + datetime.timedelta(weeks=i * step)
                batch = [monday + datetime.timedelta(days=d) for d in sorted(days or [start.weekday()])]
            elif freq == "MONTHLY" and "BYDAY" not in rule:
                batch = [_months(start, i * step)]
            elif freq == "YEARLY" and "BYDAY" not in rule:
                batch = [_months(start, 12 * i * step)]
            else:
                batch = [start] if i == 0 else [last + datetime.timedelta(days=1)]
            for day in batch:
                if day is None or day < start:
                    continue
                if day > until or day > last or (count is not None and n >= count):
                    batch = None
                    break
                n += 1
                starts.append(day)
            if batch is None:
                break
    found = set()
    for day in starts:
        if day in event["exdates"]:
            continue
        for extra in range(length + 1):
            d = day + datetime.timedelta(days=extra)
            if first <= d <= last:
                found.add(d)
    return found


def _texts():
    data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    cache = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    for path in glob.glob(os.path.join(data, "evolution/calendar/*/calendar.ics")):
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                yield fh.read()
        except OSError:
            continue
    for path in glob.glob(os.path.join(cache, "evolution/calendar/*/cache.db")):
        try:
            db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=1)
            try:
                for (obj,) in db.execute("SELECT ECacheOBJ FROM ECacheObjects"):
                    yield obj if isinstance(obj, str) else (obj or b"").decode("utf-8", "replace")
            finally:
                db.close()
        except sqlite3.Error:
            continue


def between(first, last):
    """{date: [event, …]} for the days first…last, each day sorted by time."""
    out = {}
    for text in _texts():
        for event in parse(text):
            for day in occurs(event, first, last):
                out.setdefault(day, []).append(
                    {"title": event.get("title") or "Untitled", "all_day": event["all_day"],
                     "time": None if event["all_day"] else event["start"].time()})
    for events in out.values():
        events.sort(key=lambda e: (e["time"] is not None, e["time"] or datetime.time(0), e["title"]))
    return out
