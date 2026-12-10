"""Today's weather and sun times from Open-Meteo (free, no account or key).

https://open-meteo.com - data under CC BY 4.0.
"""
import datetime as dt
import logging
from dataclasses import dataclass

import requests

log = logging.getLogger(__name__)

FORECAST = "https://api.open-meteo.com/v1/forecast"
GEOCODE = "https://geocoding-api.open-meteo.com/v1/search"
UA = {"User-Agent": "portal-eink-calendar/1.0"}

# WMO weather codes -> a short word or two that fits the rail
CODES = {
    0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Freezing fog",
    51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 56: "Freezing drizzle", 57: "Freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain", 67: "Freezing rain",
    71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Showers", 81: "Showers", 82: "Heavy showers", 85: "Snow showers", 86: "Snow showers",
    95: "Thunderstorms", 96: "Storms, hail", 99: "Storms, hail",
}


@dataclass
class Weather:
    temp: int
    high: int
    low: int
    text: str
    sunrise: dt.time | None
    sunset: dt.time | None
    day: dt.date
    fetched: dt.datetime


def describe(code):
    try:
        return CODES.get(int(code), "")
    except (TypeError, ValueError):
        return ""


def parse(data, fetched):
    """Open-Meteo forecast JSON -> Weather for the location's 'today'."""
    cur, daily = data["current"], data["daily"]
    today = cur["time"][:10]
    i = daily["time"].index(today) if today in daily["time"] else 0

    def _clock(value):
        try:
            return dt.datetime.fromisoformat(value).time()
        except (TypeError, ValueError):
            return None

    return Weather(
        temp=round(cur["temperature_2m"]),
        high=round(daily["temperature_2m_max"][i]),
        low=round(daily["temperature_2m_min"][i]),
        text=describe(cur.get("weather_code", daily["weather_code"][i])),
        sunrise=_clock(daily["sunrise"][i]),
        sunset=_clock(daily["sunset"][i]),
        day=dt.date.fromisoformat(daily["time"][i]),
        fetched=fetched,
    )


def fetch(lat, lon, units, now):
    params = {
        "latitude": lat, "longitude": lon,
        "current": "temperature_2m,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min,sunrise,sunset,weather_code",
        "temperature_unit": "celsius" if units == "celsius" else "fahrenheit",
        "timezone": "auto", "forecast_days": 2,
    }
    resp = requests.get(FORECAST, params=params, timeout=20, headers=UA)
    resp.raise_for_status()
    return parse(resp.json(), now)


def geocode(query):
    """'Chicago' or a ZIP/postal code -> (label, lat, lon), or None if not found."""
    query = query.strip()
    params = {"name": query, "count": 1, "language": "en", "format": "json"}
    if query.isdigit() and len(query) == 5:
        params["countryCode"] = "US"
    resp = requests.get(GEOCODE, params=params, timeout=20, headers=UA)
    resp.raise_for_status()
    results = resp.json().get("results") or []
    if not results:
        return None
    r = results[0]
    label = ", ".join(x for x in (r.get("name"), r.get("admin1") or r.get("country")) if x)
    return label, round(float(r["latitude"]), 4), round(float(r["longitude"]), 4)
