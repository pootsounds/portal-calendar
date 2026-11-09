"""Background worker: fetch calendars, render, push to the panel."""
import datetime as dt
import hashlib
import logging
import threading

import calendars
import display as disp
import render as renderer

log = logging.getLogger(__name__)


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
        size = disp.canvas_size(snap["display"]["driver"], snap["display"]["rotation"])
        self._set_rendered(renderer.render(self.events(), snap, dt.datetime.now(tz), size, self.errors))

    def status_dict(self):
        fmt = lambda t: t.strftime("%a %d %b, %H:%M") if t else "never"
        return {
            "status": self.status,
            "busy": self.busy,
            "last_sync": fmt(self.last_sync),
            "last_display": fmt(self.last_display),
            "errors": self.errors,
            "display_error": self.display_error,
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

        size = disp.canvas_size(snap["display"]["driver"], snap["display"]["rotation"])
        events = self.events()
        # Compare without the "updated" stamp so we only redraw on real changes.
        probe = renderer.render(events, snap, now, size, self.errors, show_stamp=False)
        digest = hashlib.sha1(probe.preview.tobytes()).hexdigest()
        if not force and digest == self._screen_hash:
            self.busy = False
            self.status = "Up to date - no changes to show"
            return

        rendered = renderer.render(events, snap, now, size, self.errors)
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
