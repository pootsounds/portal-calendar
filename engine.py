"""Background worker: fetch calendars, render, push to the panel."""
import datetime as dt
import hashlib
import logging
import threading

import calendars
import display as disp
import render as renderer
import weather as wx

log = logging.getLogger(__name__)

WEATHER_EVERY = dt.timedelta(minutes=30)
WEATHER_STALE = dt.timedelta(hours=6)     # older than this is not shown


def _hhmm(value):
    h, m = value.split(":")
    return dt.time(int(h), int(m))


def in_quiet_hours(display_cfg, now):
    if not display_cfg.get("quiet_enabled"):
        return False
    try:
        start, end = _hhmm(display_cfg["quiet_start"]), _hhmm(display_cfg["quiet_end"])
    except (ValueError, KeyError):
        return False
    t = now.time()
    return (start <= t < end) if start <= end else (t >= start or t < end)


class Engine:
    def __init__(self, cfg):
        self.cfg = cfg
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._jobs = set()           # "refresh", "clear"
        self.events_by_cal = {}      # last good events per calendar name
        self.errors = {}
        self.status = "Starting up"
        self.busy = False
        self.last_sync = None
        self.last_display = None
        self.display_error = ""
        self.rendered = None
        self.preview_version = 0
        self._screen_hash = None
        self.weather = None          # last good weather.Weather
        self.weather_error = ""
        self._weather_key = None     # (lat, lon, units) the cached weather is for

    # ------------------------------------------------------------ public API
    def request(self, job):
        with self._lock:
            self._jobs.add(job)
        self._wake.set()

    def start(self):
        threading.Thread(target=self._run, name="engine", daemon=True).start()

    def events(self):
        out = [e for evs in self.events_by_cal.values() for e in evs]
        out.sort(key=lambda e: (e.start.date(), not e.all_day, e.start, e.title.lower()))
        return out

    def rerender_preview(self):
        """Re-draw with cached events (used after settings changes)."""
        snap = self.cfg.snapshot()
        tz = calendars.local_tz(snap["appearance"]["timezone"])
        now = dt.datetime.now(tz)
        size = disp.canvas_size(snap["display"]["driver"], snap["display"]["rotation"])
        self._set_rendered(renderer.render(self.events(), snap, now, size, self.errors,
                                           weather=self.current_weather(snap, now)))

    # ------------------------------------------------------------ weather
    def current_weather(self, snap, now):
        w = snap.get("weather") or {}
        if (w.get("lat"), w.get("lon"), w.get("units")) != self._weather_key or self.weather is None:
            return None
        if now - self.weather.fetched > WEATHER_STALE:
            return None
        return self.weather

    def _update_weather(self, snap, now, force):
        w = snap.get("weather") or {}
        key = (w.get("lat"), w.get("lon"), w.get("units"))
        if w.get("lat") is None or w.get("lon") is None:
            self.weather, self._weather_key, self.weather_error = None, None, ""
            return
        if key != self._weather_key:
            self.weather = None
        fresh = (self.weather is not None and self.weather.day == now.date()
                 and now - self.weather.fetched < WEATHER_EVERY)
        if fresh and not force:
            return
        try:
            self.weather = wx.fetch(w["lat"], w["lon"], w.get("units"), now)
            self._weather_key = key
            self.weather_error = ""
        except Exception as exc:   # keep the last good weather
            log.warning("Weather update failed: %s", exc)
            self.weather_error = "Couldn't get the weather from Open-Meteo. Keeping the last forecast."

    def status_dict(self):
        fmt = lambda t: t.strftime("%a %d %b, %H:%M") if t else "never"
        return {
            "status": self.status,
            "busy": self.busy,
            "last_sync": fmt(self.last_sync),
            "last_display": fmt(self.last_display),
            "errors": self.errors,
            "display_error": self.display_error,
            "weather_error": self.weather_error,
            "preview_version": self.preview_version,
            "description": self.rendered.description if self.rendered else "",
        }

    # ------------------------------------------------------------ worker
    def _set_rendered(self, rendered):
        self.rendered = rendered
        self.preview_version += 1

    def _run(self):
        self._cycle(force=False)
        while True:
            self._wake.wait(timeout=self._seconds_to_next())
            self._wake.clear()
            with self._lock:
                jobs, self._jobs = self._jobs, set()
            try:
                if "clear" in jobs:
                    self._clear()
                else:
                    self._cycle(force="refresh" in jobs)
            except Exception:
                log.exception("Update cycle failed")
                self.status = "Update failed - see logs (journalctl -u portal-calendar)"
                self.busy = False

    def _seconds_to_next(self):
        snap = self.cfg.snapshot()
        tz = calendars.local_tz(snap["appearance"]["timezone"])
        now = dt.datetime.now(tz)
        step = max(5, int(snap["display"]["refresh_minutes"])) * 60
        since_midnight = now.hour * 3600 + now.minute * 60 + now.second
        to_slot = step - (since_midnight % step)
        to_midnight = 86400 - since_midnight + 5
        return max(30, min(to_slot + 5, to_midnight))

    def _clear(self):
        snap = self.cfg.snapshot()
        self.busy, self.status = True, "Clearing the display (about 20 seconds)"
        panel = disp.Display(snap["display"]["driver"], snap["display"]["simulate"])
        ok = panel.clear()
        self.display_error = panel.last_error
        self._screen_hash = None
        self.busy = False
        self.status = "Display cleared" if ok else "Clearing the display failed"

    def _cycle(self, force):
        snap = self.cfg.snapshot()
        tz = calendars.local_tz(snap["appearance"]["timezone"])
        now = dt.datetime.now(tz)
        if not force and in_quiet_hours(snap["display"], now):
            self.status = f"Quiet hours until {snap['display']['quiet_end']}"
            return

        self.busy, self.status = True, "Syncing calendars"
        days = int(snap["appearance"]["days_ahead"])
        result = calendars.fetch_all(snap["calendars"], days, tz)
        enabled = {c["name"] for c in snap["calendars"] if c.get("enabled", True)}
        fresh = {}
        for e in result.events:
            fresh.setdefault(e.calendar, []).append(e)
        for name in enabled:
            if name in fresh or name not in result.errors:
                self.events_by_cal[name] = fresh.get(name, [])
            # on error: keep the previous good events for that calendar
        for name in list(self.events_by_cal):
            if name not in enabled:
                del self.events_by_cal[name]
        self.errors = result.errors
        self.last_sync = now
        if snap["appearance"].get("layout", "rail") == "rail":
            self._update_weather(snap, now, force)
        weather = self.current_weather(snap, now)

        size = disp.canvas_size(snap["display"]["driver"], snap["display"]["rotation"])
        events = self.events()
        # Compare without the "updated" stamp so we only redraw on real changes.
        probe = renderer.render(events, snap, now, size, self.errors, show_stamp=False, weather=weather)
        digest = hashlib.sha1(probe.preview.tobytes()).hexdigest()
        if not force and digest == self._screen_hash:
            self.busy = False
            self.status = "Up to date - no changes to show"
            return

        rendered = renderer.render(events, snap, now, size, self.errors, weather=weather)
        self._set_rendered(rendered)
        self.status = "Updating the e-ink display (about 20 seconds)"
        panel = disp.Display(snap["display"]["driver"], snap["display"]["simulate"])
        ok = panel.show(rendered.black, rendered.red, snap["display"]["rotation"])
        self.display_error = panel.last_error
        self.busy = False
        if ok:
            self._screen_hash = digest
            self.last_display = now
            self.status = "Preview updated (simulate mode)" if snap["display"]["simulate"] else "Display updated"
        else:
            self.status = "Display update failed"
