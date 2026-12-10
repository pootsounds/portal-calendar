"""Portal-style e-ink calendar: web settings UI + display worker.

Run:  python app.py            (listens on port 8080)
      PORTAL_CAL_PORT=80 python app.py
"""
import calendar as calendar_mod
import copy
import datetime as dt
import hmac
import io
import logging
import os
import re
import secrets
from zoneinfo import ZoneInfo

from flask import (Flask, Response, abort, flash, jsonify, redirect,
                   render_template, request, send_file, send_from_directory, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from PIL import Image, ImageChops

import calendars
import fonts as fontprep
import rail
import render as renderer
import updater
import weather as wx
from config import DRIVERS, Config
from engine import Engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

cfg = Config()
engine = Engine(cfg)
app = Flask(__name__)
app.secret_key = cfg.data["web"]["secret_key"]
app.config["SESSION_COOKIE_SAMESITE"] = "Strict"
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024   # logo uploads

TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
ROTATIONS = [(0, "0° (landscape)"), (90, "90° (portrait)"), (180, "180° (landscape, flipped)"),
             (270, "270° (portrait, flipped)")]


# ------------------------------------------------------------------ security

@app.before_request
def guard():
    pw_hash = cfg.data["web"]["password_hash"]
    if pw_hash:
        auth = request.authorization
        if not auth or not check_password_hash(pw_hash, auth.password or ""):
            return Response("Password required.", 401,
                            {"WWW-Authenticate": 'Basic realm="Portal Calendar"'})
    if request.method == "POST":
        token = session.get("csrf", "")
        if not token or not hmac.compare_digest(token, request.form.get("csrf", "")):
            abort(400, "Form expired - reload the page and try again.")


@app.context_processor
def inject_csrf():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(24)
    return {"csrf": session["csrf"]}


# ------------------------------------------------------------------ pages

def page(errors=None, form_cfg=None, status=200):
    snap = form_cfg or cfg.snapshot()
    for c in snap["calendars"]:
        c["has_password"] = bool(c.get("password"))
        c["password"] = ""          # never send secrets back to the browser
    return render_template(
        "index.html", cfg=snap, drivers=DRIVERS, rotations=ROTATIONS,
        engine=engine.status_dict(), errors=errors or [],
        field_errors=dict(errors or []), new_cal=snap.get("new_cal", {}),
        open_cals={fid.split("-")[0] for fid, _ in (errors or [])},
        has_logo=os.path.exists(renderer.LOGO_PATH),
        update=dict(updater.state, version=updater.current_version(), repo=_repo()[0],
                    repo_custom=cfg.data.get("updates", {}).get("repo", "")),
        today=dt.date.today(),
        days_in_month=calendar_mod.monthrange(dt.date.today().year, dt.date.today().month)[1],
        has_password=bool(cfg.data["web"]["password_hash"]),
    ), status


@app.get("/")
def index():
    return page()


@app.get("/preview.png")
def preview():
    if engine.rendered is None:
        engine.rerender_preview()
    buf = io.BytesIO()
    engine.rendered.preview.save(buf, "PNG")
    buf.seek(0)
    resp = send_file(buf, mimetype="image/png")
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/fonts/<path:name>")
def fonts(name):
    # Lets the settings page use the same condensed face as the display, offline.
    return send_from_directory(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts"), name,
                               max_age=86400)


@app.get("/api/status")
def api_status():
    return jsonify(engine.status_dict())


# ------------------------------------------------------------------ settings

def _int(form, name, lo, hi, label, errors, field_id):
    try:
        v = int(form.get(name, ""))
        if lo <= v <= hi:
            return v
    except ValueError:
        pass
    errors.append((field_id, f"{label} must be a whole number from {lo} to {hi}."))
    return None


@app.post("/settings")
def save_settings():
    f = request.form
    errors = []
    proposed = cfg.snapshot()
    d, a = proposed["display"], proposed["appearance"]

    driver = f.get("driver", "")
    if driver in DRIVERS:
        d["driver"] = driver
    else:
        errors.append(("driver", "Choose a display model from the list."))
    try:
        rot = int(f.get("rotation", "0"))
        if rot not in (0, 90, 180, 270):
            raise ValueError
        d["rotation"] = rot
    except ValueError:
        errors.append(("rotation-0", "Choose a rotation."))
    d["simulate"] = "simulate" in f
    v = _int(f, "refresh_minutes", 5, 1440, "Refresh interval", errors, "refresh_minutes")
    if v is not None:
        d["refresh_minutes"] = v
    d["quiet_enabled"] = "quiet_enabled" in f
    for key, label in (("quiet_start", "Quiet hours start"), ("quiet_end", "Quiet hours end")):
        val = f.get(key, "").strip()
        d[key] = val
        if not TIME_RE.match(val):
            errors.append((key, f"{label} must be a time like 23:00."))

    a["header_text"] = f.get("header_text", "").strip()[:40]
    a["layout"] = f.get("layout") if f.get("layout") in renderer.LAYOUTS else "rail"
    ts = _int(f, "timeline_start", 0, 23, "Timeline start", errors, "timeline_start")
    te = _int(f, "timeline_end", 1, 24, "Timeline end", errors, "timeline_end")
    if ts is not None and te is not None:
        if te <= ts:
            errors.append(("timeline_end", "The timeline has to end after it starts."))
        a["timeline_start"], a["timeline_end"] = ts, te
    countdowns = "\n".join(line.strip() for line in f.get("countdowns", "").replace("\r", "").split("\n")).strip()[:1000]
    a["countdowns"] = countdowns
    _, bad = rail.parse_countdowns(countdowns)
    if bad:
        errors.append(("countdowns", f"Line {bad[0]} of the countdowns isn't understood. Start each line with a date, "
                                     "then the name, like “12-25 Christmas” or “2027-01-30 Ski trip”."))
    v = _int(f, "agenda_lines", 0, 8, "Event lines", errors, "agenda_lines")
    if v is not None:
        a["agenda_lines"] = v
    v = _int(f, "days_ahead", 0, 14, "Days to look ahead", errors, "days_ahead")
    if v is not None:
        a["days_ahead"] = v
    for key in ("clock_24h", "show_icons", "red_all_day"):
        a[key] = key in f
    a["text_style"] = "pixel" if f.get("text_style") == "pixel" else "smooth"
    a["red_keywords"] = f.get("red_keywords", "").strip()[:300]
    tz = f.get("timezone", "").strip()
    a["timezone"] = tz
    if tz:
        try:
            ZoneInfo(tz)
        except Exception:
            errors.append(("timezone", "Time zone not recognised. Use a name like America/Chicago, or leave blank."))

    w = proposed.setdefault("weather", {})
    w["units"] = "celsius" if f.get("weather_units") == "celsius" else "fahrenheit"
    place = f.get("weather_place", "").strip()[:80]
    if not place:
        w.update(place="", place_label="", lat=None, lon=None)
    elif place != w.get("place") or w.get("lat") is None:
        w["place"] = place
        try:
            found = wx.geocode(place)
        except Exception:
            found = False
        if found is False:
            errors.append(("weather_place", "Couldn't reach Open-Meteo to look up that place. Check the internet connection and try again."))
        elif found is None:
            errors.append(("weather_place", "Couldn't find that place. Try a city name, like “Springfield, Illinois”, or a 5-digit ZIP code."))
        else:
            w["place_label"], w["lat"], w["lon"] = found

    if errors:
        return page(errors, proposed, 400)

    def apply(data):
        data["display"], data["appearance"], data["weather"] = d, a, w
    cfg.update(apply)
    engine.rerender_preview()
    engine.request("refresh")
    flash("Settings saved. The display will update shortly.", "success")
    return redirect(url_for("index") + "#status")


@app.post("/password")
def set_password():
    new = request.form.get("new_password", "")
    confirm = request.form.get("confirm_password", "")
    if request.form.get("remove") == "1":
        cfg.update(lambda data: data["web"].__setitem__("password_hash", ""))
        flash("Password removed. Anyone on your network can open this page.", "success")
        return redirect(url_for("index") + "#status")
    errors = []
    if len(new) < 6:
        errors.append(("new_password", "Password must be at least 6 characters."))
    elif new != confirm:
        errors.append(("confirm_password", "The two passwords don't match."))
    if errors:
        return page(errors, None, 400)
    cfg.update(lambda data: data["web"].__setitem__("password_hash", generate_password_hash(new)))
    flash("Password set. Your browser will ask for it next time (any username works).", "success")
    return redirect(url_for("index") + "#status")


# ------------------------------------------------------------------ calendars

def _calendar_from_form(f, existing=None, prefix=""):
    errors = []
    cal = copy.deepcopy(existing) if existing else {}
    cal["name"] = f.get("name", "").strip()[:40]
    cal["kind"] = "caldav" if f.get("kind") == "caldav" else "ics"
    cal["url"] = f.get("url", "").strip()
    cal["username"] = f.get("username", "").strip()
    cal["calendar_filter"] = f.get("calendar_filter", "").strip()
    cal["color"] = "red" if f.get("color") == "red" else "black"
    cal["enabled"] = "enabled" in f if existing else True
    pw = f.get("password", "")
    if pw:
        cal["password"] = pw.replace(" ", "") if cal["kind"] == "caldav" else pw
    elif not existing:
        cal["password"] = ""

    if not cal["name"]:
        errors.append((prefix + "name", "Give the calendar a name."))
    others = [c["name"].lower() for c in cfg.data["calendars"] if not existing or c["id"] != existing["id"]]
    if cal["name"].lower() in others:
        errors.append((prefix + "name", "Another calendar already uses that name."))
    if cal["kind"] == "ics":
        if not re.match(r"^(https?|webcal)://", cal["url"], re.I):
            errors.append((prefix + "url", "Paste the calendar link. It starts with https:// or webcal://."))
    else:
        if cal["url"] and not cal["url"].lower().startswith("https://"):
            errors.append((prefix + "url", "Server address must start with https://, or leave it blank for iCloud."))
        if not cal["username"]:
            errors.append((prefix + "username", "Enter your Apple ID email."))
        if not cal.get("password"):
            errors.append((prefix + "password", "Enter an app-specific password."))
    return cal, errors


@app.post("/calendars")
def add_calendar():
    fields, errors = _calendar_from_form(request.form, prefix="new-")
    if errors:
        snap = cfg.snapshot()
        return page(errors, snap | {"new_cal": fields}, 400)
    cal = Config.new_calendar(**fields)
    cfg.update(lambda data: data["calendars"].append(cal))
    engine.request("refresh")
    flash(f"Added “{cal['name']}”. Syncing now.", "success")
    return redirect(url_for("index") + "#calendars")


def _find(cal_id):
    for c in cfg.data["calendars"]:
        if c["id"] == cal_id:
            return c
    abort(404)


@app.post("/calendars/<cal_id>")
def update_calendar(cal_id):
    existing = _find(cal_id)
    fields, errors = _calendar_from_form(request.form, existing, prefix=f"{cal_id}-")
    if errors:
        snap = cfg.snapshot()
        snap["calendars"] = [fields | {"id": cal_id} if c["id"] == cal_id else c for c in snap["calendars"]]
        return page(errors, snap, 400)

    def apply(data):
        data["calendars"] = [fields if c["id"] == cal_id else c for c in data["calendars"]]
    cfg.update(apply)
    engine.request("refresh")
    flash(f"Saved “{fields['name']}”.", "success")
    return redirect(url_for("index") + f"#cal-{cal_id}")


@app.post("/calendars/<cal_id>/delete")
def delete_calendar(cal_id):
    existing = _find(cal_id)
    cfg.update(lambda data: data.__setitem__(
        "calendars", [c for c in data["calendars"] if c["id"] != cal_id]))
    engine.request("refresh")
    flash(f"Removed “{existing['name']}”.", "success")
    return redirect(url_for("index") + "#calendars")


@app.post("/calendars/<cal_id>/test")
def test_calendar(cal_id):
    existing = copy.deepcopy(_find(cal_id))
    existing["enabled"] = True
    tz = calendars.local_tz(cfg.data["appearance"]["timezone"])
    result = calendars.fetch_all([existing], 7, tz)
    if result.errors:
        flash(f"“{existing['name']}” failed: {result.errors[existing['name']]}", "error")
    else:
        n = len(result.events)
        flash(f"“{existing['name']}” works: {n} event{'s' if n != 1 else ''} in the next 7 days.", "success")
    return redirect(url_for("index") + f"#cal-{cal_id}")


# ------------------------------------------------------------------ footer logo

@app.get("/logo.png")
def logo_file():
    if not os.path.exists(renderer.LOGO_PATH):
        abort(404)
    resp = send_file(renderer.LOGO_PATH, mimetype="image/png")
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.post("/logo")
def upload_logo():
    if request.form.get("remove") == "1":
        if os.path.exists(renderer.LOGO_PATH):
            os.remove(renderer.LOGO_PATH)
        engine.rerender_preview()
        engine.request("refresh")
        flash("Logo removed. The footer shows your footer text again.", "success")
        return redirect(url_for("index") + "#logo")

    upload = request.files.get("logo")
    if not upload or not upload.filename:
        return page([("logo", "Choose an image file to upload.")], None, 400)
    try:
        img = Image.open(upload.stream)
        img.load()
    except Exception:
        return page([("logo", "That file isn't an image this can read. Use PNG, JPG, GIF or WebP.")], None, 400)
    if img.width > 4000 or img.height > 4000:
        return page([("logo", "Image is too large. Keep it under 4000 pixels on each side.")], None, 400)
    img = img.convert("RGBA")
    # Trim empty margins so the logo fills the footer height.
    flat = Image.new("RGB", img.size, (255, 255, 255))
    flat.paste(img, mask=img.split()[3])
    box = ImageChops.difference(flat, Image.new("RGB", img.size, (255, 255, 255))).getbbox()
    if box:
        img = img.crop(box)
    tmp = renderer.LOGO_PATH + ".tmp"
    img.save(tmp, "PNG")
    os.replace(tmp, renderer.LOGO_PATH)
    engine.rerender_preview()
    engine.request("refresh")
    flash("Logo uploaded. Check the preview; the display will update shortly.", "success")
    return redirect(url_for("index") + "#logo")


@app.errorhandler(413)
def too_big(err):
    return page([("logo", "File is too big. Upload an image under 8 MB.")], None, 413)


# ------------------------------------------------------------------ updates

def _repo():
    up = cfg.data.get("updates", {})
    return (up.get("repo") or updater.DEFAULT_REPO), (up.get("branch") or "main")


@app.post("/updates/settings")
def update_settings():
    repo = request.form.get("repo", "").strip()
    if repo and not re.match(r"^https://[^\s]+$", repo):
        return page([("repo", "Use the repository's https:// address, for example https://github.com/you/portal-calendar.git")],
                    None, 400)
    cfg.update(lambda data: data.setdefault("updates", {}).__setitem__("repo", repo))
    flash("Update source saved.", "success")
    return redirect(url_for("index") + "#updates")


@app.post("/updates/check")
def update_check():
    repo, branch = _repo()
    result = updater.check(repo, branch)
    if result["error"]:
        flash(f"Couldn't check for updates: {result['error']}", "error")
    elif result["behind"]:
        flash(f"{result['behind']} update{'s' if result['behind'] != 1 else ''} available.", "success")
    else:
        flash("You're up to date.", "success")
    return redirect(url_for("index") + "#updates")


@app.post("/updates/apply")
def update_apply():
    repo, branch = _repo()
    if updater.apply(repo, branch):
        return render_template("restarting.html"), 202
    flash(f"Update failed: {updater.state['error']}", "error")
    return redirect(url_for("index") + "#updates")


# ------------------------------------------------------------------ actions

@app.post("/actions/<name>")
def action(name):
    if name not in ("refresh", "clear"):
        abort(404)
    engine.request(name)
    flash("Refreshing the display now. It takes about 20 seconds." if name == "refresh"
          else "Clearing the display. It takes about 20 seconds.", "success")
    return redirect(url_for("index") + "#status")


@app.errorhandler(400)
def bad_request(err):
    return render_template("error.html", message=err.description), 400


def ensure_fonts():
    """Download/prepare any missing font files (an update may need one install.sh didn't fetch)."""
    if fontprep.ensure_all():
        renderer.font.cache_clear()
        engine.rerender_preview()
        engine.request("refresh")


if __name__ == "__main__":
    import threading
    threading.Thread(target=ensure_fonts, name="fonts", daemon=True).start()
    engine.start()
    port = int(os.environ.get("PORTAL_CAL_PORT", "8080"))
    app.run(host="0.0.0.0", port=port, threaded=True)
