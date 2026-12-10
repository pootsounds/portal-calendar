"""Tests for the Desk calendar (Margin Rail) layout, weather parsing and settings.

Run:  python -m unittest discover -s tests
No network: weather and geocoding are stubbed.
"""
import datetime as dt
import os
import sys
import tempfile
import unittest
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import rail      # noqa: E402
import render    # noqa: E402
import weather   # noqa: E402
from calendars import Event  # noqa: E402

TZ = ZoneInfo("America/Chicago")
NOW = dt.datetime(2026, 12, 9, 12, 47, tzinfo=TZ)


def at(h, m=0, day=9):
    return dt.datetime(2026, 12, day, h, m, tzinfo=TZ)


def cfg(**ap):
    base = {"layout": "rail", "clock_24h": False, "red_all_day": False, "red_keywords": "",
            "text_style": "smooth", "timeline_start": 7, "timeline_end": 22,
            "countdowns": "12-25 Christmas\n01-01 New Year"}
    base.update(ap)
    return {"display": {"refresh_minutes": 15}, "appearance": base,
            "calendars": [{"name": "Brian", "enabled": True}]}


EVENTS = [
    Event("Trash day", at(0), at(0, 0, 10), True, "Brian"),
    Event("Standup", at(8, 30), at(9), False, "Brian", location="Work"),
    Event("Dentist", at(14, 15), at(15, 15), False, "Brian", location="Main St."),
    Event("Planning", at(10, 0, 10), at(11, 0, 10), False, "Brian"),
]

WEATHER = weather.Weather(41, 45, 28, "Clear", dt.time(7, 12), dt.time(16, 38), NOW.date(), NOW)


def colours(img):
    return {c for _, c in img.getcolors(1 << 20)}


class CountdownTests(unittest.TestCase):
    def test_yearly_and_one_off(self):
        got = rail.upcoming_countdowns("12-25 Christmas\n01-01 New Year\n2027-01-30 Ski trip\n2025-01-01 Past",
                                       NOW.date())
        self.assertEqual(got, [(16, "Christmas"), (23, "New Year"), (52, "Ski trip")])

    def test_today_counts_and_limit(self):
        got = rail.upcoming_countdowns("12-09 Today thing\n12-10 A\n12-11 B\n12-12 C", NOW.date())
        self.assertEqual(got[0], (0, "Today thing"))
        self.assertEqual(len(got), 3)

    def test_leap_day(self):
        got = rail.upcoming_countdowns("02-29 Leap", dt.date(2027, 3, 1))
        self.assertEqual(got, [((dt.date(2028, 2, 29) - dt.date(2027, 3, 1)).days, "Leap")])

    def test_bad_lines_reported(self):
        _, bad = rail.parse_countdowns("12-25 Christmas\nnot a date\n13-40 Nope\n\n2027/01/30 Slash ok")
        self.assertEqual(bad, [2, 3])


class ColumnTests(unittest.TestCase):
    def test_overlaps_side_by_side(self):
        out = rail.assign_columns([(10.5, 11.5, "a"), (10.75, 11.25, "b"), (12, 13, "c")])
        self.assertEqual([(e, col, cols) for _, _, e, col, cols in out],
                         [("a", 0, 2), ("b", 1, 2), ("c", 0, 1)])


class WeatherTests(unittest.TestCase):
    SAMPLE = {  # real Open-Meteo answer shape, Dec 2026
        "current": {"time": "2026-12-09T18:45", "interval": 900, "temperature_2m": 35.1, "weather_code": 0},
        "daily": {"time": ["2026-12-09", "2026-12-10"], "temperature_2m_max": [45.7, 42.0],
                  "temperature_2m_min": [30.4, 31.2], "sunrise": ["2026-12-09T07:06", "2026-12-10T07:07"],
                  "sunset": ["2026-12-09T16:19", "2026-12-10T16:19"], "weather_code": [3, 51]},
    }

    def test_parse(self):
        w = weather.parse(self.SAMPLE, NOW)
        self.assertEqual((w.temp, w.high, w.low, w.text), (35, 46, 30, "Clear"))
        self.assertEqual((w.sunrise, w.sunset, w.day), (dt.time(7, 6), dt.time(16, 19), dt.date(2026, 12, 9)))


class RenderTests(unittest.TestCase):
    def test_portrait_three_colours_and_description(self):
        r = render.render(EVENTS, cfg(), NOW, (480, 800), {}, True, WEATHER)
        self.assertEqual(r.preview.size, (480, 800))
        self.assertLessEqual(colours(r.preview), {render.PAPER, render.BLACK, render.RED})
        self.assertIn(render.RED, colours(r.preview))
        for words in ("Weather 41 degrees", "sunrise 7:12", "16 days to Christmas", "All day: Trash day",
                      "Tomorrow: 10a Planning", "2:15p Dentist (next)", "8:30a Standup (done)"):
            self.assertIn(words, r.description)
        self.assertEqual(r.black.mode, "1")

    def test_landscape_empty_and_no_weather(self):
        r = render.render([], cfg(countdowns=""), NOW, (800, 480), {"Work": "down"}, True, None)
        self.assertEqual(r.preview.size, (800, 480))
        self.assertIn("Tomorrow: nothing scheduled", r.description)
        self.assertIn("Sync problem with: Work", r.description)

    def test_multi_calendar_and_early_event(self):
        c = cfg()
        c["calendars"] = [{"name": "Brian", "enabled": True}, {"name": "Family", "enabled": True}]
        evs = EVENTS + [Event("Gym", at(5, 30), at(6, 30), False, "Family"),
                        Event("Late call", at(23), at(23, 45), False, "Brian")]
        r = render.render(evs, c, NOW, (480, 800), {}, True, WEATHER)
        self.assertIn("5:30a Gym", r.description)

    def test_now_line_is_quantised(self):
        a = render.render(EVENTS, cfg(), NOW.replace(minute=46), (480, 800), {}, False, WEATHER)
        b = render.render(EVENTS, cfg(), NOW.replace(minute=50), (480, 800), {}, False, WEATHER)
        self.assertEqual(a.preview.tobytes(), b.preview.tobytes())

    def test_portal_layout_still_works(self):
        c = cfg(layout="portal", agenda_lines=4, days_ahead=4, show_icons=True, header_text="X")
        r = render.render(EVENTS, c, NOW, (480, 800), {}, True)
        self.assertIn("Lit symbols", r.description)

    def test_small_panel_falls_back_to_portal(self):
        r = render.render(EVENTS, cfg(), NOW, (296, 128), {}, True, WEATHER)
        self.assertEqual(r.preview.size, (296, 128))


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["PORTAL_CAL_CONFIG"] = os.path.join(self.tmp.name, "config.json")
        for name in ("app", "config", "engine"):
            sys.modules.pop(name, None)
        import app as app_mod
        self.app = app_mod
        self.client = app_mod.app.test_client()
        self.client.get("/")
        with self.client.session_transaction() as s:
            self.csrf = s["csrf"]

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.pop("PORTAL_CAL_CONFIG", None)

    def form(self, **over):
        snap = self.app.cfg.snapshot()
        d, a = snap["display"], snap["appearance"]
        f = {"csrf": self.csrf, "driver": d["driver"], "rotation": "90", "refresh_minutes": "15",
             "quiet_enabled": "1", "quiet_start": "23:00", "quiet_end": "06:00", "simulate": "1",
             "header_text": "", "agenda_lines": "4", "days_ahead": "4", "red_keywords": "",
             "timezone": "", "layout": "rail", "timeline_start": "7", "timeline_end": "22",
             "countdowns": a["countdowns"], "weather_place": "", "weather_units": "fahrenheit"}
        f.update(over)
        return f

    def test_saves_desk_settings_and_geocodes(self):
        with mock.patch.object(self.app.wx, "geocode", return_value=("Chicago, Illinois", 41.85, -87.65)), \
             mock.patch.object(self.app.engine, "request"):
            r = self.client.post("/settings", data=self.form(
                weather_place="60601", timeline_start="6", timeline_end="21",
                countdowns="12-25 Christmas\r\n2027-01-30 Ski trip"))
        self.assertEqual(r.status_code, 302)
        snap = self.app.cfg.snapshot()
        self.assertEqual((snap["weather"]["lat"], snap["weather"]["place_label"]), (41.85, "Chicago, Illinois"))
        self.assertEqual((snap["appearance"]["timeline_start"], snap["appearance"]["timeline_end"]), (6, 21))
        self.assertEqual(snap["appearance"]["countdowns"], "12-25 Christmas\n2027-01-30 Ski trip")

    def test_rejects_bad_input(self):
        with mock.patch.object(self.app.wx, "geocode", return_value=None):
            r = self.client.post("/settings", data=self.form(
                weather_place="Nowhereville", timeline_start="20", timeline_end="8", countdowns="soon Party"))
        self.assertEqual(r.status_code, 400)
        body = r.get_data(as_text=True)
        self.assertIn("Couldn&#39;t find that place", body)
        self.assertIn("has to end after it starts", body)
        self.assertIn("Line 1 of the countdowns", body)


if __name__ == "__main__":
    unittest.main()
