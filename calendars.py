"""Fetch events from Google / iCloud.

Two source kinds:
  * "ics"    - a calendar link (Google "Secret address in iCal format",
               iCloud "Public Calendar" webcal:// link, or any .ics URL).
  * "caldav" - iCloud account login with an app-specific password
               (keeps the calendar private; no public link needed).
"""
import datetime as dt
import logging
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

import icalendar
import recurring_ical_events
import requests

log = logging.getLogger(__name__)

ICLOUD_CALDAV = "https://caldav.icloud.com"


@dataclass
class Event:
    title: str
    start: dt.datetime
    end: dt.datetime
    all_day: bool
    calendar: str
    red: bool = False
    location: str = ""


@dataclass
class FetchResult:
    events: list = field(default_factory=list)
    errors: dict = field(default_factory=dict)   # calendar name -> message


def local_tz(name=""):
    if name:
        try:
            return ZoneInfo(name)
        except Exception:  # unknown zone name - fall back to system
            log.warning("Unknown time zone %r, using system zone", name)
    return dt.datetime.now().astimezone().tzinfo


def _to_local(value, tz):
    """Return (aware datetime, is_all_day)."""
    if isinstance(value, dt.datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=tz)
        return value.astimezone(tz), False
    return dt.datetime.combine(value, dt.time.min, tzinfo=tz), True


def events_from_ical(data, window_start, window_end, cal_name, red, tz):
    cal = icalendar.Calendar.from_ical(data)
    out = []
    for comp in recurring_ical_events.of(cal).between(window_start, window_end):
        if comp.name != "VEVENT":
            continue
        if str(comp.get("STATUS", "")).upper() == "CANCELLED":
            continue
        start_raw = comp.get("DTSTART")
        if start_raw is None:
            continue
        start, all_day = _to_local(start_raw.dt, tz)
        end_raw = comp.get("DTEND")
        if end_raw is not None:
            end, _ = _to_local(end_raw.dt, tz)
        else:
            end = start + (dt.timedelta(days=1) if all_day else dt.timedelta(0))
        out.append(Event(
            title=str(comp.get("SUMMARY", "(untitled)")).strip() or "(untitled)",
            start=start,
            end=end,
            all_day=all_day,
            calendar=cal_name,
            red=red,
            location=str(comp.get("LOCATION", "") or "").strip(),
        ))
    return out


def _fetch_ics(source, window_start, window_end, tz):
    url = source["url"].strip()
    if url.lower().startswith("webcal://"):
        url = "https://" + url[len("webcal://"):]
    resp = requests.get(url, timeout=30, headers={"User-Agent": "portal-eink-calendar/1.0"})
    resp.raise_for_status()
    return events_from_ical(resp.content, window_start, window_end,
                            source["name"], source["color"] == "red", tz)


def _fetch_caldav(source, window_start, window_end, tz):
    import caldav  # imported lazily: only needed for CalDAV sources

    url = source["url"].strip() or ICLOUD_CALDAV
    wanted = {n.strip().lower() for n in source.get("calendar_filter", "").split(",") if n.strip()}
    client = caldav.DAVClient(url=url, username=source["username"], password=source["password"])
    principal = client.principal()
    out = []
    for cal in principal.calendars():
        name = (cal.name or "").strip()
        if wanted and name.lower() not in wanted:
            continue
        for item in cal.search(start=window_start, end=window_end, event=True, expand=False):
            out.extend(events_from_ical(item.data, window_start, window_end,
                                        source["name"], source["color"] == "red", tz))
    return out


def fetch_all(calendars, days_ahead, tz):
    now = dt.datetime.now(tz)
    window_start = dt.datetime.combine(now.date(), dt.time.min, tzinfo=tz)
    window_end = window_start + dt.timedelta(days=max(1, days_ahead) + 1)
    result = FetchResult()
    for source in calendars:
        if not source.get("enabled", True):
            continue
        try:
            if source["kind"] == "caldav":
                events = _fetch_caldav(source, window_start, window_end, tz)
            else:
                events = _fetch_ics(source, window_start, window_end, tz)
            result.events.extend(events)
        except Exception as exc:  # one bad calendar shouldn't blank the screen
            log.exception("Calendar %s failed", source["name"])
            result.errors[source["name"]] = _friendly_error(exc)
    result.events.sort(key=lambda e: (e.start.date(), not e.all_day, e.start, e.title.lower()))
    return result


def _friendly_error(exc):
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        code = exc.response.status_code
        if code in (401, 403):
            return f"Access denied ({code}). Check the link or password."
        if code == 404:
            return "Calendar not found (404). The link may have been reset."
        return f"Server error ({code})."
    if isinstance(exc, requests.ConnectionError):
        return "Could not connect. Check the Pi's network connection."
    if isinstance(exc, requests.Timeout):
        return "Timed out waiting for the calendar server."
    name = type(exc).__name__
    if "Authorization" in name or "Unauthorized" in str(exc):
        return "Login failed. iCloud needs an app-specific password."
    return f"{name}: {exc}"[:200]
