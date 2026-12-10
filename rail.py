"""The "Desk calendar" layout: a Margin Rail day page.

    ┌──────────┬──────────────────────────────┐
    │   DEC    │ ALL DAY          Trash day   │
    │    9     │  7a ┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈   │
    │Wednesday │  8a ┈┈┌──────────────────┐┈   │
    │  ── ◆ ── │  9a   │ Team standup Work│    │
    │ WEATHER  │       └──────────────────┘    │
    │   41°    │ 12p ●━━━━━━━━━━━━━━━━━━━━━━   │  red "now" line
    │ SUN      │  2p ┃▐ Dentist      Main St.┃ │  next event: red bar
    │ COUNTDOWN│ ...                            │
    │ 16 Xmas  │ ══════════════════════════════ │
    │ WEEK 50  │ TOMORROW  10:00 Planning      │
    └──────────┴──────────────────────────────┘

Cormorant Garamond for numbers and headings, Manrope for labels: the same
pair as the Smith Vault app. Red is kept for today's "now" line, the next
event and the nearest countdown, because red is the slow, costly ink.
"""
import datetime as dt
import math
import re

from render import (BLACK, PAPER, RED, _draw, _keywords, cap_h, ellipsize, events_on, fmt_time,
                    font, is_red, text_w)

# Calendar markers when more than one calendar is shown (two inks only, so shapes).
MARKERS = ("square", "dot", "ring_square", "disc", "diamond", "ring")


# ---------------------------------------------------------------- settings helpers

COUNTDOWN_RE = re.compile(r"^\s*(?:(\d{4})[-/])?(\d{1,2})[-/](\d{1,2})\s+(.+?)\s*$")


def parse_countdowns(text):
    """Lines like '12-25 Christmas' (every year) or '2027-01-30 Ski trip' (once).
    Returns [(year or None, month, day, name)] and a list of bad line numbers."""
    out, bad = [], []
    for n, line in enumerate((text or "").splitlines(), 1):
        if not line.strip():
            continue
        m = COUNTDOWN_RE.match(line)
        if not m:
            bad.append(n)
            continue
        year, month, day, name = m.groups()
        try:
            dt.date(int(year) if year else 2000, int(month), int(day))  # 2000 = leap year, allows 02-29
        except ValueError:
            bad.append(n)
            continue
        out.append((int(year) if year else None, int(month), int(day), name[:40]))
    return out, bad


def upcoming_countdowns(text, today, limit=3):
    """[(days, name)] soonest first, today included, past one-off dates dropped."""
    items, _ = parse_countdowns(text)
    found = []
    for year, month, day, name in items:
        if year:
            try:
                when = dt.date(year, month, day)
            except ValueError:
                continue
        else:
            when = None
            for y in range(today.year, today.year + 5):
                try:
                    cand = dt.date(y, month, day)
                except ValueError:      # 29 Feb in a non-leap year
                    continue
                if cand >= today:
                    when = cand
                    break
        if when and when >= today:
            found.append(((when - today).days, name))
    found.sort()
    return found[:limit]


def _int(value, default, lo, hi):
    try:
        v = int(value)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, v))


# ---------------------------------------------------------------- drawing helpers

def spaced(d, xy, text, f, track, fill, anchor="l"):
    """Letter-spaced small caps. anchor: l, m (centre) or r, on the baseline.
    Every letter lands on a whole pixel with a whole-pixel gap: fractional
    positions round differently per letter on 1-bit ink and make gaps uneven."""
    track = max(1, int(round(track)))
    widths = [int(round(gap_w(d, f) if ch == " " else text_w(d, ch, f))) for ch in text]
    total = sum(widths) + track * max(0, len(text) - 1)
    x, y = xy
    if anchor == "m":
        x -= total / 2
    elif anchor == "r":
        x -= total
    x = int(round(x))
    for ch, w in zip(text, widths):
        d.text((x, y), ch, font=f, fill=fill, anchor="ls")
        x += w + track
    return total


def spaced_w(d, text, f, track):
    track = max(1, int(round(track)))
    return sum(int(round(gap_w(d, f) if ch == " " else text_w(d, ch, f))) for ch in text) \
        + track * max(0, len(text) - 1)


# Word spacing. PIL without raqm lays text out without kerning, and Manrope's
# space is narrow; once the antialiased edges snap to black/white, words in
# small text run together ("Lunchwith"). Small text is drawn word by word with
# a gap of at least a third of the font size.

def gap_w(d, f):
    return max(text_w(d, " ", f), getattr(f, "size", 12) * 0.34)


def tw(d, text, f):
    words = text.split(" ")
    return sum(text_w(d, w, f) for w in words) + gap_w(d, f) * (len(words) - 1)


def put(d, xy, text, f, fill, anchor="ls"):
    """d.text with roomy word gaps. anchor: l/m/r + s (baseline) like PIL."""
    x, y = xy
    if anchor[0] == "m":
        x -= tw(d, text, f) / 2
    elif anchor[0] == "r":
        x -= tw(d, text, f)
    gap = gap_w(d, f)
    for w in text.split(" "):
        if w:
            d.text((int(round(x)), y), w, font=f, fill=fill, anchor="l" + anchor[1])
        x += text_w(d, w, f) + gap


def ell(d, text, f, max_w):
    """ellipsize() measured with the roomy word gaps."""
    if tw(d, text, f) <= max_w:
        return text
    while text and tw(d, text + "…", f) > max_w:
        text = text[:-1]
    return (text.rstrip() + "…") if text else ""


def dotted_h(d, x0, x1, y, step, fill=BLACK):
    for x in range(int(x0), int(x1) + 1, step):
        d.point((x, y), fill=fill)


def dotted_rect(d, x0, y0, x1, y1, step, width, fill=BLACK):
    for k in range(width):
        for x in range(int(x0), int(x1) + 1, step):
            d.point([(x, y0 + k), (x, y1 - k)], fill=fill)
        for y in range(int(y0), int(y1) + 1, step):
            d.point([(x0 + k, y), (x1 - k, y)], fill=fill)


def marker(d, kind, x, y, size, colour=BLACK):
    """Calendar marker with its top-left at (x, y)."""
    s = size
    if kind == "square":
        d.rectangle([x, y, x + s - 1, y + s - 1], fill=colour)
    elif kind == "dot":
        d.ellipse([x, y, x + s - 1, y + s - 1], fill=RED)
    elif kind == "ring_square":
        d.rectangle([x, y, x + s - 1, y + s - 1], outline=colour, width=max(1, s // 5))
    elif kind == "disc":
        d.ellipse([x, y, x + s - 1, y + s - 1], fill=colour)
    elif kind == "diamond":
        c = s / 2
        d.polygon([(x + c, y), (x + s, y + c), (x + c, y + s), (x, y + c)], fill=colour)
    else:
        d.ellipse([x, y, x + s - 1, y + s - 1], outline=colour, width=max(1, s // 5))


def diamond(d, cx, cy, r, fill):
    d.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=fill)


def short_time(t, clock_24h):
    """7:12 / 16:19 (no am/pm: sunrise is obviously morning)."""
    if clock_24h:
        return t.strftime("%H:%M")
    return f"{t.hour % 12 or 12}:{t.minute:02d}"


def time_range(e, clock_24h):
    a, b = fmt_time(e.start, clock_24h), fmt_time(e.end, clock_24h)
    if not clock_24h and a[-1] == b[-1]:
        a = a[:-1]
    return f"{a}–{b}".lower() if not clock_24h else f"{a}–{b}"


def hour_label(h, clock_24h):
    if clock_24h:
        return f"{h % 24:02d}"
    return f"{(h - 1) % 12 + 1}{'a' if h % 24 < 12 else 'p'}"


def assign_columns(items):
    """items: [(start, end, event)] sorted by start. Returns [(start, end, event, col, cols)]
    so overlapping events sit side by side."""
    out, cluster, cluster_end = [], [], None

    def flush():
        cols_end = []
        placed = []
        for a, b, e in cluster:
            for i, end in enumerate(cols_end):
                if end <= a:
                    cols_end[i] = b
                    placed.append((a, b, e, i))
                    break
            else:
                cols_end.append(b)
                placed.append((a, b, e, len(cols_end) - 1))
        out.extend((a, b, e, c, len(cols_end)) for a, b, e, c in placed)

    for a, b, e in items:
        if cluster and a >= cluster_end:
            flush()
            cluster, cluster_end = [], None
        cluster.append((a, b, e))
        cluster_end = b if cluster_end is None else max(cluster_end, b)
    if cluster:
        flush()
    return out


# ---------------------------------------------------------------- page

def render_rail(img, events, cfg, now, weather, errors, show_stamp):
    """Draw the whole page onto img (RGB, paper colour). Returns a text description."""
    W, H = img.size
    d = _draw(img)
    ap = cfg["appearance"]
    tz = now.tzinfo
    s = min(W, H) / 480
    clock_24h = ap.get("clock_24h", False)
    keywords = _keywords(ap)
    red_all_day = ap.get("red_all_day", True)
    today = now.date()
    said = []

    shown_cals = [c["name"] for c in cfg.get("calendars", []) if c.get("enabled", True)]
    markers = {name: MARKERS[i % len(MARKERS)] for i, name in enumerate(shown_cals)} if len(shown_cals) > 1 else {}

    # ------------------------------------------------ rail
    # Small text rules (the panel has no grey, so thin strokes break up):
    # Cormorant only for big numbers and the weekday; everything under ~20px is
    # Manrope Bold/ExtraBold at 14px or more, drawn with roomy word gaps.
    rail_w = int(round(164 * s)) if H > W else int(round(180 * s))
    pad = int(round(16 * s))
    cx = rail_w / 2
    inner = rail_w - 2 * pad
    hair = max(1, int(round(1 * s)))
    d.rectangle([rail_w - hair, 0, rail_w - 1, H], fill=BLACK)

    label_f = font("sans_xbold", 12 * s)
    track = 2 * s

    # what sits at the bottom of the rail, so sections above know where to stop
    small = font("sans_bold", 12 * s)
    bottom_txt, bottom_col = "", BLACK
    if errors:
        n = len(errors)
        bottom_txt, bottom_col = f"{n} CALENDAR{'S' if n > 1 else ''} NOT SYNCING", RED
    elif show_stamp:
        bottom_txt = "UPDATED " + fmt_time(now, clock_24h)
    legend_h = int(len(markers) * 20 * s + 12 * s) if markers else 0
    rail_floor = H - int(22 * s) - (int(26 * s) if bottom_txt else 0) - legend_h

    y = int(30 * s)
    mf = font("sans_xbold", 14 * s)
    y += cap_h(mf)
    spaced(d, (cx, y), now.strftime("%b").upper(), mf, 4 * s, BLACK, "m")

    nf = font("serif", 112 * s)
    day = str(now.day)
    if text_w(d, day, nf) > inner:
        nf = font("serif", 112 * s * inner / text_w(d, day, nf))
    y += int(14 * s) + cap_h(nf)
    d.text((cx, y), day, font=nf, fill=BLACK, anchor="ms")

    wd = now.strftime("%A")
    size = 30 * s
    wf = font("serif_it", size)
    while text_w(d, wd, wf) > inner + 6 * s and size > 12:
        size -= 1
        wf = font("serif_it", size)
    y += int(12 * s) + cap_h(wf)
    d.text((cx, y), wd, font=wf, fill=BLACK, anchor="ms")

    # ornament: rule ◆ rule
    y += int(26 * s)
    r = 4.5 * s
    d.rectangle([pad, y, cx - r - 7 * s, y + hair - 1], fill=BLACK)
    d.rectangle([cx + r + 7 * s, y, rail_w - pad, y + hair - 1], fill=BLACK)
    diamond(d, cx, y + hair / 2, r, RED)
    y += int(12 * s)

    def section_rule(yy):
        if not first[0]:
            d.rectangle([pad, yy, rail_w - pad, yy + hair - 1], fill=BLACK)
        first[0] = False

    first = [True]      # the first section sits right under the ornament: no rule above it

    def fits(need):
        return y + need <= rail_floor

    body = font("sans_bold", 15 * s)
    line_h = int(21 * s)

    w_ok = weather is not None and weather.day == today
    if w_ok and fits(int(104 * s)):
        first[0] = False
        y += int(14 * s) + cap_h(label_f)
        spaced(d, (cx, y), "WEATHER", label_f, track, BLACK, "m")
        tf = font("serif", 40 * s)
        y += int(8 * s) + cap_h(tf)
        temp = f"{weather.temp}°"
        d.text((cx + text_w(d, "°", tf) / 2, y), temp, font=tf, fill=BLACK, anchor="ms")
        if weather.text:
            y += line_h + int(2 * s)
            put(d, (cx, y), ell(d, weather.text, body, inner + 8 * s), body, BLACK, "ms")
        y += line_h
        hl = font("sans_bold", 14 * s)
        hi_lo = f"High {weather.high}°  Low {weather.low}°"
        if tw(d, hi_lo, hl) > inner + 8 * s:
            hi_lo = f"H {weather.high}°  L {weather.low}°"
        put(d, (cx, y), hi_lo, hl, BLACK, "ms")
        said.append(f"Weather {weather.temp} degrees, {weather.text.lower() or 'no conditions'}, "
                    f"high {weather.high}, low {weather.low}")
        y += int(16 * s)

    if w_ok and weather.sunrise and weather.sunset and fits(int(82 * s)):
        section_rule(y)
        y += int(16 * s) + cap_h(label_f)
        spaced(d, (cx, y), "SUN", label_f, track, BLACK, "m")
        y += int(6 * s)
        for word, t in (("Rise", weather.sunrise), ("Set", weather.sunset)):
            y += line_h
            put(d, (cx, y), f"{word} {short_time(t, clock_24h)}", body, BLACK, "ms")
        said.append(f"sunrise {short_time(weather.sunrise, clock_24h)}, sunset {short_time(weather.sunset, clock_24h)}")
        y += int(16 * s)

    counts = upcoming_countdowns(ap.get("countdowns", ""), today)
    row = int(26 * s)
    if counts:
        while counts and not fits(int(44 * s + len(counts) * row)):
            counts = counts[:-1]
    if counts:
        section_rule(y)
        y += int(16 * s) + cap_h(label_f)
        spaced(d, (cx, y), "COUNTDOWN", label_f, track, BLACK, "m")
        y += int(6 * s)
        numf = font("serif", 21 * s)
        num_w = max(text_w(d, str(n), numf) for n, _ in counts) + 8 * s
        num_w = max(num_w, 30 * s)
        for i, (days, name) in enumerate(counts):
            y += row
            colour = RED if i == 0 else BLACK
            if days == 0:
                diamond(d, pad + 7 * s, y - cap_h(body) / 2, 4.5 * s, colour)
                label = f"{name} today"
            else:
                d.text((pad, y), str(days), font=numf, fill=colour, anchor="ls")
                label = name
            put(d, (pad + num_w, y), ell(d, label, body, inner - num_w + 6 * s), body, BLACK, "ls")
        said.append("Countdown: " + ", ".join(f"{n} today" if k == 0 else f"{k} days to {n}" for k, n in counts))
        y += int(16 * s)

    if fits(int(40 * s)):
        section_rule(y)
        y += int(16 * s) + cap_h(label_f)
        week = now.isocalendar()[1]
        spaced(d, (cx, y), f"WEEK {week}", label_f, track, BLACK, "m")
        y += int(16 * s)

    if markers:
        ly = H - int(22 * s) - (int(26 * s) if bottom_txt else 0) - legend_h + int(12 * s)
        lf = font("sans_bold", 14 * s)
        ms = int(9 * s)
        for name, kind in markers.items():
            ly += int(20 * s)
            marker(d, kind, pad, ly - cap_h(lf) / 2 - ms / 2, ms)
            put(d, (pad + ms + 7 * s, ly), ell(d, name, lf, inner - ms - 7 * s), lf, BLACK, "ls")

    if bottom_txt:
        f = small
        while spaced_w(d, bottom_txt, f, 1 * s) > inner + 10 * s and getattr(f, "size", 8) > 10:
            f = font("sans_bold", getattr(f, "size", 9) - 1)
        spaced(d, (cx, H - int(22 * s)), bottom_txt, f, 1 * s, bottom_col, "m")

    # ------------------------------------------------ main column
    mx = int(round(18 * s))
    x0, x1 = rail_w + mx, W - mx
    top = int(30 * s)
    day_start = dt.datetime.combine(today, dt.time.min, tzinfo=tz)
    day_end = day_start + dt.timedelta(days=1)
    todays = events_on(events, today, tz)
    all_day = [e for e in todays if e.all_day or (e.start <= day_start and e.end >= day_end)]
    timed = [e for e in todays if e not in all_day]

    y = top
    if all_day:
        bh = int(34 * s)
        d.rectangle([x0, y, x1, y + bh], outline=BLACK, width=hair)
        lab = "ALL DAY"
        lw = spaced(d, (x0 + 10 * s, y + bh / 2 + cap_h(label_f) / 2), lab, label_f, track, BLACK)
        af = font("sans_bold", 15 * s)
        room = x1 - x0 - lw - 30 * s
        names = " · ".join(e.title for e in all_day)
        colour = RED if any(is_red(e, keywords, red_all_day) for e in all_day) else BLACK
        put(d, (x1 - 10 * s, y + bh / 2 + cap_h(af) / 2), ell(d, names, af, room), af, colour, "rs")
        said.append("All day: " + ", ".join(e.title for e in all_day))
        y += bh + int(26 * s)
    else:
        y += int(10 * s)

    # tomorrow block (from the bottom up)
    tomorrow = today + dt.timedelta(days=1)
    t_events = events_on(events, tomorrow, tz)
    t_events.sort(key=lambda e: (not e.all_day, e.start))
    t_rows = t_events[:3]
    more = len(t_events) - len(t_rows)
    if more:
        t_rows, more = t_events[:2], len(t_events) - 2
    t_row_h = int(26 * s)
    n_rows = max(1, len(t_rows) + (1 if more else 0))
    tm_top = H - int(24 * s) - n_rows * t_row_h - int(26 * s) - cap_h(label_f)
    d.rectangle([x0, tm_top, x1, tm_top + hair - 1], fill=BLACK)
    d.rectangle([x0, tm_top + 3 * hair, x1, tm_top + 4 * hair - 1], fill=BLACK)
    ty = tm_top + int(20 * s) + cap_h(label_f)
    spaced(d, (x0, ty), "TOMORROW", label_f, track, BLACK)
    ty += int(4 * s)
    tf = font("sans_xbold", 15 * s)
    tt = font("sans_bold", 15 * s)
    tcol = text_w(d, "10:00" if not clock_24h else "00:00", tf) + 14 * s
    if not t_rows:
        ty += t_row_h
        put(d, (x0, ty), "Nothing scheduled", tt, BLACK, "ls")
        said.append("Tomorrow: nothing scheduled")
    else:
        for e in t_rows:
            ty += t_row_h
            colour = RED if is_red(e, keywords, red_all_day) else BLACK
            tx = x0
            if e.calendar in markers:
                ms = int(9 * s)
                marker(d, markers[e.calendar], tx, ty - cap_h(tt) / 2 - ms / 2, ms)
                tx += ms + 7 * s
            if e.all_day or e.start.date() < tomorrow:
                spaced(d, (tx, ty), "ALL DAY", font("sans_xbold", 11 * s), 1 * s, colour)
            else:
                d.text((tx, ty), short_time(e.start, clock_24h), font=tf, fill=colour, anchor="ls")
            put(d, (tx + tcol, ty), ell(d, e.title, tt, x1 - tx - tcol), tt, colour, "ls")
        if more:
            ty += t_row_h
            put(d, (x0 + tcol, ty), f"+ {more} more", tt, BLACK, "ls")
        said.append("Tomorrow: " + "; ".join(
            ("all day " if e.all_day else fmt_time(e.start, clock_24h).lower() + " ") + e.title for e in t_events))

    # timeline
    hs = _int(ap.get("timeline_start"), 7, 0, 23)
    he = _int(ap.get("timeline_end"), 22, 1, 24)
    if he <= hs:
        hs, he = 7, 22

    def hours_of(t):
        return max(0.0, min(24.0, (t - day_start).total_seconds() / 3600))

    for e in timed:          # grow the window so nothing falls off the page
        hs = min(hs, int(math.floor(hours_of(e.start))))
        he = max(he, int(math.ceil(hours_of(e.end))))
    he = min(24, max(he, hs + 1))

    hl_f = font("sans_bold", 14 * s)
    lab_w = int(34 * s)
    L = x0 + int(46 * s)
    tl_top = y + int(6 * s)
    tl_bot = tm_top - int(26 * s)
    span = he - hs
    ph = (tl_bot - tl_top) / span
    every = 1 if ph >= 22 * s else (2 if ph * 2 >= 22 * s else 3)

    def ypos(hours):
        return tl_top + (hours - hs) * ph

    for h in range(hs, he + 1):
        yy = round(ypos(h))
        if (h - hs) % every:
            continue
        d.text((x0 + lab_w, yy + cap_h(hl_f) / 2), hour_label(h, clock_24h), font=hl_f, fill=BLACK, anchor="rs")
        dotted_h(d, x0 + lab_w + 10 * s, x1, yy, max(2, int(round(3 * s))))

    # "now" line, rounded down to the refresh step so the screen only changes when it has to
    step = _int(cfg.get("display", {}).get("refresh_minutes"), 15, 5, 60)
    nowq = now.replace(minute=now.minute - now.minute % step, second=0, microsecond=0)
    nh = hours_of(nowq)
    if hs <= nh <= he:
        yy = round(ypos(nh))
        lw = max(2, int(round(2 * s)))
        d.rectangle([L - 8 * s, yy - lw // 2, x1, yy - lw // 2 + lw - 1], fill=RED)
        rr = 5 * s
        d.ellipse([L - 8 * s - rr, yy - rr, L - 8 * s + rr, yy + rr], fill=RED)

    items = sorted(((hours_of(e.start), max(hours_of(e.end), hours_of(e.start) + 0.25), e) for e in timed),
                   key=lambda t: (t[0], -t[1]))
    nxt = next((e for _, _, e in items if e.end > now), None)
    min_h = 30 * s
    tit_f = font("sans_bold", 16 * s)
    sub_f = font("sans_bold", 13.5 * s)
    border = max(1, int(round(1.5 * s)))
    width_all = x1 - L
    for a, b, e, col, cols in assign_columns(items):
        bx0 = L + width_all * col / cols
        bx1 = L + width_all * (col + 1) / cols - (4 * s if cols > 1 and col < cols - 1 else 0)
        by0 = ypos(a)
        by1 = max(ypos(b), by0 + min_h)
        bx0, bx1, by0, by1 = int(bx0), int(bx1), int(by0), int(by1)
        is_next = e is nxt
        done = e.end <= now
        d.rectangle([bx0, by0, bx1, by1], fill=PAPER)
        if done:
            dotted_rect(d, bx0, by0, bx1, by1, 2, border)
        else:
            d.rectangle([bx0, by0, bx1, by1], outline=RED if is_next else BLACK, width=border)
        tx = bx0 + int(10 * s)
        if is_next:
            bar = int(6 * s)
            d.rectangle([bx0, by0, bx0 + bar - 1, by1], fill=RED)
            tx = bx0 + bar + int(9 * s)
        colour = RED if is_red(e, keywords, red_all_day) else BLACK
        room = bx1 - int(9 * s) - tx
        if e.calendar in markers:
            ms = int(8 * s)
        else:
            ms = 0
        right = e.location or time_range(e, clock_24h)
        tall = (by1 - by0) >= 50 * s
        if tall:
            base = by0 + int(9 * s) + cap_h(tit_f)
        else:
            base = (by0 + by1) / 2 + cap_h(tit_f) / 2
        if ms:
            marker(d, markers[e.calendar], tx, base - cap_h(tit_f) / 2 - ms / 2, ms)
            tx += ms + 7 * s
            room -= ms + 7 * s
        if tall:
            put(d, (tx, base), ell(d, e.title, tit_f, room), tit_f, colour, "ls")
            sub = time_range(e, clock_24h) + (f" · {e.location}" if e.location else "")
            if by0 + int(9 * s) + cap_h(tit_f) + int(21 * s) <= by1 - 4 * s:
                put(d, (tx, base + int(21 * s)), ell(d, sub, sub_f, room), sub_f, BLACK, "ls")
        else:
            rw = tw(d, right, sub_f)
            title_w = tw(d, e.title, tit_f)
            if title_w + rw + 14 * s <= room:
                put(d, (bx1 - int(9 * s), base), right, sub_f, BLACK, "rs")
                put(d, (tx, base), e.title, tit_f, colour, "ls")
            else:
                put(d, (tx, base), ell(d, e.title, tit_f, room), tit_f, colour, "ls")

    if timed:
        said.append("Today: " + "; ".join(
            f"{fmt_time(e.start, clock_24h).lower()} {e.title}"
            + (" (next)" if e is nxt else "") + (" (done)" if e.end <= now else "")
            for e in sorted(timed, key=lambda e: e.start)))
    elif not all_day:
        said.append("Today: nothing scheduled")
    return said
