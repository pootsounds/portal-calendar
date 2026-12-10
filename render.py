"""Draw the calendar as a minimal test-chamber sign for a black/red e-ink panel.

Layout (portrait):
    ───────────────────────────
    NOVEMBER
    15                      (huge, condensed)
    15/30             MONDAY
    ───────────────────────────
    ||||||||||||||| (tally: one bar per day so far, today in red)
    upcoming events
    ───────────────────────────
    [ ][ ][ ][ ][ ]   pictogram tiles: outlined when lit,
    [ ][ ][ ][ ][ ]   dotted grey when not
    footer mark / logo.png

Everything is drawn in exactly three colours (paper, black, red) with
antialiasing off, then split into the two 1-bit layers the panel wants.
All pictograms are original drawings made from simple shapes.
"""
import calendar as pycal
import datetime as dt
import math
import os
from dataclasses import dataclass
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFont

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PAPER = (255, 255, 255)
BLACK = (0, 0, 0)
RED = (196, 24, 24)
LOGO_PATH = os.path.join(BASE_DIR, "logo.png")

FONTS = {
    # Tall condensed signage face. install.sh downloads Barlow Condensed (SIL OFL).
    "display": [
        os.path.join(BASE_DIR, "fonts", "BarlowCondensed-Medium.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf",
        "C:/Windows/Fonts/bahnschrift.ttf",
        "C:/Windows/Fonts/arialn.ttf",
        "DejaVuSansCondensed.ttf",
    ],
    # Small text: one weight heavier, so ~2px strokes don't come out uneven on 1-bit.
    "text": [
        os.path.join(BASE_DIR, "fonts", "BarlowCondensed-Medium.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf",
        "C:/Windows/Fonts/arialn.ttf",
        "DejaVuSansCondensed.ttf",
    ],
    # Day tags and times.
    "strong": [
        os.path.join(BASE_DIR, "fonts", "BarlowCondensed-SemiBold.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf",
        "C:/Windows/Fonts/arialnb.ttf",
        "DejaVuSansCondensed-Bold.ttf",
    ],
    # Desk calendar layout: the Smith Vault pair (fonts.py prepares these).
    "serif": [
        os.path.join(BASE_DIR, "fonts", "Cormorant-Bold.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "C:/Windows/Fonts/georgiab.ttf",
        "DejaVuSerif-Bold.ttf",
    ],
    "serif_it": [
        os.path.join(BASE_DIR, "fonts", "Cormorant-SemiBoldItalic.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-BoldItalic.ttf",
        "C:/Windows/Fonts/georgiaz.ttf",
        "DejaVuSerif-BoldItalic.ttf",
    ],
    "sans": [
        os.path.join(BASE_DIR, "fonts", "Manrope-SemiBold.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "DejaVuSans.ttf",
    ],
    "sans_bold": [
        os.path.join(BASE_DIR, "fonts", "Manrope-Bold.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "DejaVuSans-Bold.ttf",
    ],
    "sans_xbold": [
        os.path.join(BASE_DIR, "fonts", "Manrope-ExtraBold.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "DejaVuSans-Bold.ttf",
    ],
}

LAYOUTS = ("rail", "portal")   # Desk calendar (Margin Rail) / Portal sign

CAKE_WORDS = ("birthday", "bday", "cake", "party", "anniversary", "celebrat")
TRAVEL_WORDS = ("flight", "fly ", "airport", "trip", "travel", "hotel", "vacation", "holiday")


@dataclass
class Rendered:
    black: Image.Image      # mode "1": 0 = black ink
    red: Image.Image        # mode "1": 0 = red ink
    preview: Image.Image    # RGB, what the panel should look like
    description: str        # text alternative for the preview


# ---------------------------------------------------------------- fonts / text

@lru_cache(maxsize=256)
def font(kind, size):
    size = max(8, int(size))
    for path in FONTS[kind]:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def text_w(d, text, f):
    return d.textlength(text, font=f)


def cap_h(f):
    """Height of a capital/digit above the baseline."""
    return -f.getbbox("H0", anchor="ls")[1]


def ellipsize(d, text, f, max_w):
    if text_w(d, text, f) <= max_w:
        return text
    while text and text_w(d, text + "…", f) > max_w:
        text = text[:-1]
    return (text.rstrip() + "…") if text else ""


def fit(d, text, kind, max_w, max_h, lo=8, hi=600):
    """Largest font whose caps fit max_h and text fits max_w."""
    best = font(kind, lo)
    while lo <= hi:
        mid = (lo + hi) // 2
        f = font(kind, mid)
        if text_w(d, text, f) <= max_w and cap_h(f) <= max_h:
            best, lo = f, mid + 1
        else:
            hi = mid - 1
    return best


def fmt_time(t, clock_24h):
    if clock_24h:
        return t.strftime("%H:%M")
    hour = t.hour % 12 or 12
    suffix = "A" if t.hour < 12 else "P"
    return f"{hour}:{t.minute:02d}{suffix}" if t.minute else f"{hour}{suffix}"


TEXT_STYLES = ("smooth", "pixel")


def _draw(img):
    """ImageDraw for this canvas. Text is antialiased unless the style is 'pixel';
    to_panel_colours() later turns the grey edge pixels into panel colours."""
    d = ImageDraw.Draw(img)
    d.fontmode = "1" if img.info.get("text_style") == "pixel" else "L"
    return d


_RED_SPAN = RED[0] - RED[1]   # how much redder than green our red ink is


def to_panel_colours(img, style):
    """Snap every pixel to paper/black/red.

    Red is judged by *redness* (red minus green) and black by *darkness*, so the
    grey edges of black letters never turn red, and pink edges of red letters
    never turn black.
      smooth: text drawn antialiased, then cut at 50% - clean, even letter shapes
      pixel:  text drawn straight to 1-bit by FreeType (the old, blockier look)
    """
    if style == "pixel":
        return img
    r, g, _ = img.split()
    redness = ImageChops.subtract(r, g).point([min(255, v * 255 // _RED_SPAN) for v in range(256)])
    # Red ink is dark too; count it as paper when deciding where black goes.
    darkness_src = ImageChops.lighter(img.convert("L"), redness)
    black_ink = darkness_src.point([255 if v < 128 else 0 for v in range(256)])
    red_ink = redness.point([255 if v >= 128 else 0 for v in range(256)])
    out = Image.new("RGB", img.size, PAPER)
    out.paste(RED, (0, 0) + img.size, red_ink)
    out.paste(BLACK, (0, 0) + img.size, black_ink)
    return out


# ---------------------------------------------------------------- pictograms
# Each glyph draws on an "L" mask inside (x0, y0, x1, y1):
#   255 = black ink, 128 = red ink, 0 = erase.

INK, REDINK = 255, 128


def _box(x0, y0, x1, y1):
    w, h = x1 - x0, y1 - y0
    return (lambda u, v: (x0 + u * w, y0 + v * h)), w, h


def glyph_cube(d, x0, y0, x1, y1, lw):
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    r = min(x1 - x0, y1 - y0) / 2
    k = 0.866 * r
    d.polygon([(cx, cy - r), (cx + k, cy - r / 2), (cx + k, cy + r / 2),
               (cx, cy + r), (cx - k, cy + r / 2), (cx - k, cy - r / 2)], fill=INK)
    for px, py in ((cx, cy + r), (cx - k, cy - r / 2), (cx + k, cy - r / 2)):
        d.line([(cx, cy), (px, py)], fill=0, width=lw)
    i, fy = 0.5, cy - r / 2
    d.polygon([(cx, fy - r * i / 2), (cx + k * i, fy), (cx, fy + r * i / 2), (cx - k * i, fy)], fill=0)


def glyph_clock(d, x0, y0, x1, y1, lw):
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    r = min(x1 - x0, y1 - y0) / 2
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=INK, width=lw)
    for a in range(12):
        ang = math.radians(a * 30)
        r0 = r * (0.72 if a % 3 == 0 else 0.82)
        d.line([(cx + r0 * math.sin(ang), cy - r0 * math.cos(ang)),
                (cx + r * 0.9 * math.sin(ang), cy - r * 0.9 * math.cos(ang))], fill=INK, width=max(1, lw // 2))
    d.line([(cx, cy), (cx, cy - r * 0.6)], fill=INK, width=lw)
    d.line([(cx, cy), (cx + r * 0.45, cy + r * 0.15)], fill=INK, width=lw)


def _figure(d, P, w, lw, head, joints, limbs):
    hr = w * 0.085
    hx, hy = P(*head)
    d.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], fill=INK)
    for limb in limbs:
        d.line([P(*joints[j]) for j in limb], fill=INK, width=int(lw * 1.5), joint="curve")


def glyph_people(d, x0, y0, x1, y1, lw):
    P, w, h = _box(x0, y0, x1, y1)
    for ox in (-0.2, 0.0, 0.2):
        j = {"n": (0.5 + ox, 0.36), "hip": (0.5 + ox, 0.68), "la": (0.38 + ox, 0.6), "ra": (0.62 + ox, 0.6),
             "lf": (0.42 + ox, 0.98), "rf": (0.58 + ox, 0.98)}
        _figure(d, P, w, lw * 0.8, (0.5 + ox, 0.2), j,
                [("n", "hip"), ("n", "la"), ("n", "ra"), ("hip", "lf"), ("hip", "rf")])


def glyph_runner(d, x0, y0, x1, y1, lw):
    P, w, h = _box(x0, y0, x1, y1)
    j = {"n": (0.6, 0.3), "hip": (0.47, 0.6), "le": (0.36, 0.38), "lh": (0.24, 0.5),
         "re": (0.75, 0.46), "rh": (0.86, 0.34), "lk": (0.66, 0.74), "lf": (0.6, 0.97),
         "rk": (0.32, 0.72), "rf": (0.12, 0.7)}
    _figure(d, P, w, lw, (0.66, 0.15), j,
            [("n", "hip"), ("n", "le", "lh"), ("n", "re", "rh"), ("hip", "lk", "lf"), ("hip", "rk", "rf")])
    for v in (0.3, 0.45):
        d.line([P(0.0, v), P(0.16, v)], fill=INK, width=max(1, lw // 2))


def glyph_moon(d, x0, y0, x1, y1, lw):
    P, w, h = _box(x0, y0, x1, y1)
    d.ellipse([*P(0.1, 0.15), *P(0.8, 0.85)], fill=INK)
    d.ellipse([*P(0.3, 0.02), *P(0.98, 0.7)], fill=0)
    for (u, v, r) in ((0.78, 0.72, 0.07), (0.88, 0.86, 0.04)):
        cx, cy = P(u, v)
        rr = r * w
        d.polygon([(cx, cy - rr), (cx + rr * 0.3, cy - rr * 0.3), (cx + rr, cy), (cx + rr * 0.3, cy + rr * 0.3),
                   (cx, cy + rr), (cx - rr * 0.3, cy + rr * 0.3), (cx - rr, cy), (cx - rr * 0.3, cy - rr * 0.3)],
                  fill=INK)


def glyph_cake(d, x0, y0, x1, y1, lw):
    P, w, h = _box(x0, y0, x1, y1)
    # a wedge of layer cake, seen from the side, with a red cherry
    d.polygon([P(0.06, 0.5), P(0.94, 0.38), P(0.94, 0.92), P(0.06, 0.92)], fill=INK)
    d.line([P(0.06, 0.7), P(0.94, 0.66)], fill=0, width=lw)
    d.polygon([P(0.06, 0.5), P(0.94, 0.38), P(0.94, 0.47), P(0.06, 0.58)], fill=0)
    d.line([P(0.06, 0.54), P(0.94, 0.42)], fill=INK, width=max(1, lw // 2))
    cx, cy = P(0.56, 0.3)
    r = w * 0.12
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=REDINK)
    d.line([(cx, cy - r), P(0.64, 0.06)], fill=INK, width=max(1, lw // 2))


def glyph_plane(d, x0, y0, x1, y1, lw):
    P, w, h = _box(x0, y0, x1, y1)
    d.line([P(0.5, 0.04), P(0.5, 0.94)], fill=INK, width=int(w * 0.13))
    d.polygon([P(0.5, 0.32), P(0.96, 0.58), P(0.96, 0.66), P(0.5, 0.54), P(0.04, 0.66), P(0.04, 0.58)], fill=INK)
    d.polygon([P(0.5, 0.78), P(0.74, 0.92), P(0.74, 0.97), P(0.5, 0.9), P(0.26, 0.97), P(0.26, 0.92)], fill=INK)


def glyph_bell(d, x0, y0, x1, y1, lw):
    P, w, h = _box(x0, y0, x1, y1)
    d.pieslice([*P(0.22, 0.12), *P(0.78, 0.72)], 180, 360, fill=INK)
    d.polygon([P(0.22, 0.42), P(0.78, 0.42), P(0.88, 0.76), P(0.12, 0.76)], fill=INK)
    d.rectangle([*P(0.06, 0.76), *P(0.94, 0.84)], fill=INK)
    d.ellipse([*P(0.42, 0.84), *P(0.58, 0.98)], fill=INK)
    d.ellipse([*P(0.45, 0.04), *P(0.55, 0.14)], fill=INK)


def glyph_sun(d, x0, y0, x1, y1, lw):
    P, w, h = _box(x0, y0, x1, y1)
    cx, cy = P(0.5, 0.5)
    r = w * 0.2
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=INK)
    for a in range(8):
        ang = math.radians(a * 45)
        d.line([(cx + w * 0.31 * math.cos(ang), cy + w * 0.31 * math.sin(ang)),
                (cx + w * 0.47 * math.cos(ang), cy + w * 0.47 * math.sin(ang))], fill=INK, width=lw)


def glyph_warning(d, x0, y0, x1, y1, lw):
    P, w, h = _box(x0, y0, x1, y1)
    d.polygon([P(0.5, 0.04), P(0.98, 0.94), P(0.02, 0.94)], fill=REDINK)
    bw = max(lw, w * 0.1)
    cx = (x0 + x1) / 2
    d.rectangle([cx - bw / 2, y0 + h * 0.36, cx + bw / 2, y0 + h * 0.68], fill=0)
    d.rectangle([cx - bw / 2, y0 + h * 0.76, cx + bw / 2, y0 + h * 0.76 + bw], fill=0)


# key, glyph, description of when it lights up
ICONS = [
    ("cube", glyph_cube, "something is scheduled today"),
    ("clock", glyph_clock, "an appointment starts within two hours"),
    ("people", glyph_people, "busy day, three or more events"),
    ("runner", glyph_runner, "back-to-back appointments"),
    ("moon", glyph_moon, "an evening appointment"),
    ("cake", glyph_cake, "a celebration today or tomorrow"),
    ("plane", glyph_plane, "travel today or tomorrow"),
    ("bell", glyph_bell, "an all-day event today"),
    ("sun", glyph_sun, "no timed appointments today"),
    ("warning", glyph_warning, "a high-priority item today"),
]


def _pattern(w, h):
    """50% checkerboard: reads as grey on e-ink, like an unlit sign panel."""
    return Image.frombytes("L", (w, h), bytes(
        255 if (x + y) % 2 == 0 else 0 for y in range(h) for x in range(w)))


def _dotted_rect(d, x0, y0, x1, y1, step):
    for x in range(int(x0), int(x1) + 1, step):
        d.point([(x, y0), (x, y1)], fill=BLACK)
    for y in range(int(y0), int(y1) + 1, step):
        d.point([(x0, y), (x1, y)], fill=BLACK)


ICON_DIR = os.path.join(BASE_DIR, "icons")


def _ink_masks(image, size):
    """RGBA/RGB image -> (black mask, red mask) at size: dark pixels black, red pixels red."""
    image = image.convert("RGBA")
    flat = Image.new("RGB", image.size, PAPER)
    flat.paste(image, mask=image.split()[3])
    flat = flat.resize(size, Image.LANCZOS)
    r, g, _ = flat.split()
    red = ImageChops.multiply(r.point([255 if v > 150 else 0 for v in range(256)]),
                              g.point([255 if v < 110 else 0 for v in range(256)]))
    dark = flat.convert("L").point([255 if v < 128 else 0 for v in range(256)])
    return ImageChops.subtract(dark, red), red


def custom_icon(key, lit):
    """Your own art: icons/<key>_on.png + icons/<key>_off.png, or just icons/<key>.png
    (then the unlit version is made by dotting it out). Returns (image, needs_dither) or None."""
    for name, dither in ((f"{key}_{'on' if lit else 'off'}.png", False), (f"{key}.png", not lit)):
        path = os.path.join(ICON_DIR, name)
        if os.path.exists(path):
            try:
                return Image.open(path), dither
            except OSError:
                return None
    return None


def draw_tile(img, x, y, size, glyph, lit, lw, key=None):
    size = int(size)
    custom = custom_icon(key, lit) if key else None
    if custom:
        art, dither = custom
        black_mask, red_mask = _ink_masks(art, (size, size))
        box = (x, y, x + size, y + size)
        if dither:
            img.paste(BLACK, box, ImageChops.multiply(ImageChops.lighter(black_mask, red_mask), _pattern(size, size)))
        else:
            img.paste(BLACK, box, black_mask)
            img.paste(RED, box, red_mask)
        return
    pad = int(size * 0.17)
    mask = Image.new("L", (size, size), 0)
    glyph(ImageDraw.Draw(mask), pad, pad, size - pad, size - pad, lw)
    black_mask = mask.point([255 if v > 192 else 0 for v in range(256)])
    red_mask = mask.point([255 if 64 < v <= 192 else 0 for v in range(256)])
    d = ImageDraw.Draw(img)
    box = (x, y, x + size, y + size)
    if lit:
        d.rectangle([x, y, x + size - 1, y + size - 1], outline=BLACK, width=max(2, lw // 2 + 1))
        img.paste(BLACK, box, black_mask)
        img.paste(RED, box, red_mask)
    else:
        _dotted_rect(d, x, y, x + size - 1, y + size - 1, 3)
        any_ink = ImageChops.lighter(black_mask, red_mask)
        img.paste(BLACK, box, ImageChops.multiply(any_ink, _pattern(size, size)))


# ---------------------------------------------------------------- data helpers

def events_on(events, day, tz):
    start = dt.datetime.combine(day, dt.time.min, tzinfo=tz)
    end = start + dt.timedelta(days=1)
    return [e for e in events if e.start < end and (e.end > start or e.start == start)]


def _keywords(ap):
    return [k.strip().lower() for k in ap.get("red_keywords", "").split(",") if k.strip()]


def is_red(event, keywords, red_all_day):
    if event.red or (red_all_day and event.all_day):
        return True
    title = event.title.lower()
    return any(k in title for k in keywords)


def icon_states(events, now, tz, keywords):
    today = events_on(events, now.date(), tz)
    tomorrow = events_on(events, now.date() + dt.timedelta(days=1), tz)
    timed = sorted((e for e in today if not e.all_day), key=lambda e: e.start)
    soon = now + dt.timedelta(hours=2)
    back_to_back = any(b.start - a.end <= dt.timedelta(minutes=15)
                       for a, b in zip(timed, timed[1:]))
    has = lambda evs, words: any(w in (" " + e.title.lower() + " ") for e in evs for w in words)
    return {
        "cube": bool(today),
        "clock": any(now <= e.start <= soon for e in timed),
        "people": len(today) >= 3,
        "runner": back_to_back,
        "moon": any(e.start.hour >= 18 for e in timed),
        "cake": has(today + tomorrow, CAKE_WORDS),
        "plane": has(today + tomorrow, TRAVEL_WORDS),
        "bell": any(e.all_day for e in today),
        "sun": not timed,
        "warning": bool(keywords) and has(today, keywords),
    }


# ---------------------------------------------------------------- blocks

def date_fonts(s):
    return font("display", 50 * s), font("display", 38 * s)


def date_fixed_height(s):
    mf, ff = date_fonts(s)
    return int(3 * s + 16 * s + cap_h(mf) + 26 * s + 40 * s + cap_h(ff) + 10 * s + 2 * s + 16 * s + 28 * s)


def draw_date_block(img, x0, y0, x1, now, s, num_cap):
    d = _draw(img)
    mf, ff = date_fonts(s)
    y = y0
    d.rectangle([x0, y, x1, y + max(2, int(3 * s)) - 1], fill=BLACK)
    y += int(3 * s + 16 * s) + cap_h(mf)
    d.text((x0, y), now.strftime("%B").upper(), font=mf, fill=BLACK, anchor="ls")
    y += int(26 * s)

    day = f"{now.day:02d}"
    nf = fit(d, day, "display", x1 - x0, num_cap)
    y += cap_h(nf)
    d.text((x0 - nf.getbbox(day, anchor="ls")[0], y), day, font=nf, fill=BLACK, anchor="ls")
    y += int(40 * s)

    days_in_month = pycal.monthrange(now.year, now.month)[1]
    y += cap_h(ff)
    d.text((x0, y), f"{now.day:02d}/{days_in_month:02d}", font=ff, fill=BLACK, anchor="ls")
    d.text((x1, y), now.strftime("%A").upper(), font=ff, fill=BLACK, anchor="rs")
    y += int(10 * s)
    d.rectangle([x0, y, x1, y + max(1, int(2 * s)) - 1], fill=BLACK)
    y += int(2 * s + 16 * s)

    # Tally: one bar per day so far, today's in red.
    pitch = min(7 * s, (x1 - x0) / days_in_month)
    bar = max(2, int(pitch * 0.58))
    th = int(28 * s)
    for i in range(now.day):
        bx = int(x0 + i * pitch)
        d.rectangle([bx, y, bx + bar - 1, y + th], fill=RED if i + 1 == now.day else BLACK)
    return y + th


def agenda_lines(ap):
    try:
        return max(0, int(ap.get("agenda_lines", 4)))
    except (TypeError, ValueError):
        return 4


def row_height(s):
    return int(cap_h(font("text", 27 * s)) * 1.8)


def draw_agenda(img, box, events, now, tz, ap, s, limit=None):
    d = _draw(img)
    x0, y0, x1, y1 = box
    keywords = _keywords(ap)
    clock_24h = ap.get("clock_24h", False)
    red_all_day = ap.get("red_all_day", True)
    tf = font("text", 27 * s)
    tagf = font("strong", 21 * s)
    timef = font("strong", 25 * s)
    row_h = row_height(s)
    gap = max(4, int(12 * s))
    max_rows = max(0, (y1 - y0) // row_h)
    if limit is not None:
        max_rows = min(max_rows, limit)
    if max_rows == 0:
        return []

    rows = []          # (tag, event or message)
    today_all = events_on(events, now.date(), tz)
    for offset in range(int(ap.get("days_ahead", 4)) + 1):
        day = now.date() + dt.timedelta(days=offset)
        evs = events_on(events, day, tz)
        if offset == 0:
            evs = [e for e in evs if e.all_day or e.end > now]
            if not evs:
                rows.append(("TODAY", "All tests complete." if today_all else "No tests scheduled.", day))
                continue
        tag = "TODAY" if offset == 0 else ("TMRW" if offset == 1 else day.strftime("%a").upper())
        for e in evs:
            rows.append((tag, e, day))
            tag = ""

    if len(rows) > max_rows:
        hidden = len(rows) - (max_rows - 1)
        rows = rows[:max_rows - 1] + [("", f"+ {hidden} more", None)]

    tag_w = max([text_w(d, r[0], tagf) for r in rows] + [0]) + gap
    time_w = max(text_w(d, "00:00" if clock_24h else "12:00P", timef), text_w(d, "ALL DAY", tagf)) + gap
    described = []
    y = y0
    for tag, item, day in rows:
        base = y + (row_h + cap_h(tf)) / 2
        if tag:
            d.text((x0, base), tag, font=tagf, fill=BLACK, anchor="ls")
        if isinstance(item, str):
            d.text((x0 + tag_w, base), item, font=tf, fill=BLACK, anchor="ls")
            described.append(f"{tag.title() + ': ' if tag else ''}{item}")
        else:
            colour = RED if is_red(item, keywords, red_all_day) else BLACK
            day_start = dt.datetime.combine(day, dt.time.min, tzinfo=tz)
            if item.all_day:
                when = "ALL DAY"
                d.text((x0 + tag_w, base), when, font=tagf, fill=colour, anchor="ls")
            elif item.start < day_start:
                when = "CONT."
                d.text((x0 + tag_w, base), when, font=tagf, fill=colour, anchor="ls")
            else:
                when = fmt_time(item.start, clock_24h)
                d.text((x0 + tag_w, base), when, font=timef, fill=colour, anchor="ls")
            title = ellipsize(d, item.title, tf, x1 - x0 - tag_w - time_w)
            d.text((x0 + tag_w + time_w, base), title, font=tf, fill=colour, anchor="ls")
            described.append(f"{tag.title() + ': ' if tag else ''}{when.lower()} {item.title}")
        y += row_h
    return described


def draw_icon_grid(img, x0, y0, x1, tile, states, s):
    gap = (x1 - x0 - 5 * tile) / 4
    lw = max(2, int(3 * s))
    for i, (key, glyph, _) in enumerate(ICONS):
        r, c = divmod(i, 5)
        draw_tile(img, int(x0 + c * (tile + gap)), int(y0 + r * (tile + gap)), tile, glyph, states[key], lw, key)


def draw_footer(img, box, ap, now, s, errors, show_stamp):
    d = _draw(img)
    x0, y0, x1, y1 = box
    h = y1 - y0
    small = font("text", 19 * s)
    right = ""
    colour = BLACK
    if errors:
        right, colour = f"! {len(errors)} CALENDAR{'S' if len(errors) > 1 else ''} NOT SYNCING", RED
    elif show_stamp:
        right = "UPDATED " + fmt_time(now, ap.get("clock_24h", False))
    right_w = text_w(d, right, small) if right else 0
    if right:
        d.text((x1, y1), right, font=small, fill=colour, anchor="rs")

    max_w = x1 - x0 - right_w - 12 * s
    if os.path.exists(LOGO_PATH):
        try:
            logo = Image.open(LOGO_PATH)
            scale = min(max_w / logo.width, h / logo.height)
            size = (max(1, int(logo.width * scale)), max(1, int(logo.height * scale)))
            dark, reddish = _ink_masks(logo, size)
            logo = dark  # only its size is used below
            pos = (int(x0), int(y1 - logo.size[1]))
            img.paste(BLACK, pos + (pos[0] + logo.size[0], pos[1] + logo.size[1]), dark)
            img.paste(RED, pos + (pos[0] + logo.size[0], pos[1] + logo.size[1]), reddish)
            return
        except Exception:
            pass
    text = (ap.get("header_text") or "").upper()
    if not text:
        return
    # An original mark: three stacked bars like a tally, then the label.
    bar_h = max(2, int(h * 0.16))
    mark_w = int(h * 0.75)
    for i in range(3):
        by = y1 - h + i * (bar_h * 2) + int(h * 0.1)
        d.rectangle([x0 + i * int(h * 0.12), by, x0 + mark_w, by + bar_h - 1], fill=BLACK)
    tf = fit(d, text, "display", max_w - mark_w - 10 * s, h * 0.62, hi=int(h))
    d.text((x0 + mark_w + 10 * s, y1 - h * 0.12), text, font=tf, fill=BLACK, anchor="ls")


# ---------------------------------------------------------------- page

def render(events, cfg, now, size, errors=None, show_stamp=True, weather=None):
    W, H = size
    ap = cfg["appearance"]
    tz = now.tzinfo
    errors = errors or {}
    img = Image.new("RGB", (W, H), PAPER)
    text_style = ap.get("text_style", "smooth")
    if text_style not in TEXT_STYLES:
        text_style = "smooth"
    img.info["text_style"] = text_style

    if ap.get("layout", "rail") == "rail" and min(W, H) >= 200:
        import rail  # imported here because rail uses this module's helpers
        said = rail.render_rail(img, events, cfg, now, weather, errors, show_stamp)
        img = to_panel_colours(img, text_style)
        black, red = split_layers(img)
        description = (f"E-ink preview: {now.strftime('%A, %B')} {now.day}. " + ". ".join(said) + "."
                       + (f" Sync problem with: {', '.join(errors)}." if errors else ""))
        return Rendered(black=black, red=red, preview=img, description=description)

    d = _draw(img)
    s = min(W, H) / 480
    states = icon_states(events, now, tz, _keywords(ap))
    show_icons = ap.get("show_icons", True)
    compact = min(W, H) < 200
    landscape = W >= H * 1.15

    if compact:
        s = min(W, H) / 330
        m = max(4, int(10 * s))
        split = int(W * 0.42)
        num_cap = H - 2 * m - date_fixed_height(s)
        draw_date_block(img, m, m, split - m, now, s, max(20, num_cap))
        described = draw_agenda(img, (split + m, m, W - m, H - m), events, now, tz, ap, s)
    elif landscape:
        m = int(30 * s)
        split = int(W * 0.46)
        num_cap = min(int(260 * s), H - 2 * m - date_fixed_height(s))
        draw_date_block(img, m, m, split - m, now, s, num_cap)
        rx0, rx1 = split + m, W - m
        foot_h = int(36 * s)
        tile = int(min((rx1 - rx0) / 5.6, 74 * s))
        grid_h = 2 * tile + (rx1 - rx0 - 5 * tile) // 4 if show_icons else 0
        foot_top = H - m - foot_h
        grid_top = foot_top - int(20 * s) - grid_h
        d.rectangle([rx0, m, rx1, m + max(2, int(3 * s)) - 1], fill=BLACK)
        agenda_bottom = grid_top - int(16 * s) if show_icons else foot_top - int(16 * s)
        described = draw_agenda(img, (rx0, m + int(20 * s), rx1, agenda_bottom), events, now, tz, ap, s)
        if show_icons:
            d.rectangle([rx0, grid_top - int(12 * s), rx1, grid_top - int(12 * s) + max(1, int(2 * s)) - 1], fill=BLACK)
            draw_icon_grid(img, rx0, grid_top, rx1, tile, states, s)
        draw_footer(img, (rx0, foot_top, rx1, H - m), ap, now, s, errors, show_stamp)
    else:
        mx, my = int(36 * s), int(30 * s)
        x0, x1 = mx, W - mx
        foot_h = int(40 * s)
        foot_top = H - my - foot_h
        tile = int(min((x1 - x0) / 5.5, 72 * s))
        grid_h = 2 * tile + (x1 - x0 - 5 * tile) // 4 if show_icons else 0
        grid_top = foot_top - int(22 * s) - grid_h
        rule_y = grid_top - int(14 * s) if show_icons else foot_top - int(14 * s)
        lines = agenda_lines(ap)
        min_agenda = int(row_height(s) * lines + 30 * s) if lines else 0
        num_cap = rule_y - my - date_fixed_height(s) - min_agenda
        num_cap = max(int(110 * s), min(int(300 * s), num_cap))
        top = draw_date_block(img, x0, my, x1, now, s, num_cap)
        described = draw_agenda(img, (x0, top + int(22 * s), x1, rule_y - int(8 * s)), events, now, tz, ap, s,
                                limit=lines) if lines else []
        if show_icons:
            d.rectangle([x0, rule_y, x1, rule_y + max(1, int(2 * s)) - 1], fill=BLACK)
            draw_icon_grid(img, x0, grid_top, x1, tile, states, s)
        draw_footer(img, (x0, foot_top, x1, H - my), ap, now, s, errors, show_stamp)

    img = to_panel_colours(img, text_style)
    black, red = split_layers(img)
    lit = [desc for key, _, desc in ICONS if states[key]]
    description = (f"E-ink preview: {now.strftime('%A, %B')} {now.day}, "
                   f"day {now.day} of {pycal.monthrange(now.year, now.month)[1]}. "
                   + (f"Lit symbols: {'; '.join(lit)}. " if lit and show_icons and not compact else "")
                   + ("Upcoming: " + "; ".join(x.rstrip(".") for x in described) + "." if described else "")
                   + (f" Sync problem with: {', '.join(errors)}." if errors else ""))
    return Rendered(black=black, red=red, preview=img, description=description)


def split_layers(img):
    r, g, _ = img.split()
    black = r.point([0 if v < 100 else 255 for v in range(256)], "1")
    red_ink = ImageChops.multiply(r.point([255 if v >= 100 else 0 for v in range(256)]),
                                  g.point([255 if v < 100 else 0 for v in range(256)]))
    red = ImageChops.invert(red_ink).point(list(range(256)), "1")
    return black, red
