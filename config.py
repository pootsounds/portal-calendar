"""Settings storage: a single JSON file, merged over defaults."""
import copy
import json
import os
import secrets
import threading
import uuid

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.environ.get("PORTAL_CAL_CONFIG", os.path.join(BASE_DIR, "config.json"))

# Waveshare black/red (and black/yellow) panels with their native size (width, height).
# The name is the module inside the `waveshare_epd` package.
DRIVERS = {
    "epd7in5b_V2": ("7.5in B V2 (800x480)", 800, 480),
    "epd7in5b_HD": ("7.5in B HD (880x528)", 880, 528),
    "epd5in83b_V2": ("5.83in B V2 (648x480)", 648, 480),
    "epd4in2b_V2": ("4.2in B V2 (400x300)", 400, 300),
    "epd2in9b_V4": ("2.9in B V4 (296x128)", 128, 296),
    "epd2in9b_V3": ("2.9in B V3 (296x128)", 128, 296),
    "epd2in7b_V2": ("2.7in B V2 (264x176)", 176, 264),
    "epd2in13b_V4": ("2.13in B V4 (250x122)", 122, 250),
}

DEFAULTS = {
    "display": {
        "driver": "epd7in5b_V2",
        "rotation": 90,            # 0/90/180/270; 90 or 270 = portrait on a landscape panel
        "simulate": False,         # True = no hardware, preview only
        "refresh_minutes": 15,
        "quiet_enabled": True,
        "quiet_start": "23:00",
        "quiet_end": "06:00",
    },
    "appearance": {
        "layout": "rail",                      # "rail" = Desk calendar, "portal" = Portal sign
        "timeline_start": 7,                   # desk calendar: first hour on the timeline
        "timeline_end": 22,                    # ...and last (it grows to fit early/late events)
        "countdowns": "12-25 Christmas\n01-01 New Year",   # MM-DD (yearly) or YYYY-MM-DD, then a name
        "header_text": "ENRICHMENT CENTER",   # footer text (ignored if logo.png exists)
        "agenda_lines": 4,                     # event lines in portrait; 0 = date sign only
        "days_ahead": 4,
        "clock_24h": False,
        "text_style": "smooth",                # "smooth" or "pixel"
        "show_icons": True,
        "red_all_day": True,
        "red_keywords": "birthday, deadline, urgent, due",
        "timezone": "",            # blank = Pi system time zone
    },
    "calendars": [],
    "weather": {                   # Open-Meteo: free, no key. Blank place = no weather.
        "place": "",
        "place_label": "",         # what Open-Meteo matched, e.g. "Chicago, Illinois"
        "lat": None,
        "lon": None,
        "units": "fahrenheit",     # or "celsius"
    },
    "updates": {
        "repo": "",                # blank = updater.DEFAULT_REPO
        "branch": "main",
    },
    "web": {
        "password_hash": "",
        "secret_key": "",
    },
}

CALENDAR_DEFAULTS = {
    "id": "",
    "name": "Calendar",
    "kind": "ics",                 # "ics" (Google/iCloud link) or "caldav" (iCloud login)
    "url": "",
    "username": "",
    "password": "",
    "calendar_filter": "",         # caldav: only calendars whose names are listed (comma separated)
    "color": "black",              # "black" or "red"
    "enabled": True,
}


def _merge(defaults, data):
    out = copy.deepcopy(defaults)
    for key, value in (data or {}).items():
        if isinstance(out.get(key), dict) and isinstance(value, dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


class Config:
    def __init__(self, path=CONFIG_PATH):
        self.path = path
        self._lock = threading.RLock()
        self.data = self._load()

    def _load(self):
        data = {}
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8") as fh:
                data = json.load(fh)
        cfg = _merge(DEFAULTS, data)
        cfg["calendars"] = [_merge(CALENDAR_DEFAULTS, c) for c in cfg.get("calendars", [])]
        if not cfg["web"]["secret_key"]:
            cfg["web"]["secret_key"] = secrets.token_hex(32)
            self.data = cfg
            self.save()
        return cfg

    def save(self):
        with self._lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.data, fh, indent=2)
            os.replace(tmp, self.path)
            try:
                os.chmod(self.path, 0o600)  # holds calendar passwords
            except OSError:
                pass

    def snapshot(self):
        with self._lock:
            return copy.deepcopy(self.data)

    def update(self, fn):
        """Apply fn(data) under the lock and save."""
        with self._lock:
            fn(self.data)
            self.save()

    @staticmethod
    def new_calendar(**fields):
        cal = _merge(CALENDAR_DEFAULTS, fields)
        cal["id"] = uuid.uuid4().hex[:10]
        return cal
