"""Download the fonts the display uses.

* Barlow Condensed - the condensed signage face for the Portal sign layout.
* Cormorant Garamond + Manrope - the serif/sans pair for the Desk calendar
  layout (the same pair the Smith Vault app uses).

Google ships Cormorant and Manrope only as variable fonts. Pillow on a Pi
handles fixed weights most reliably, so each weight we need is cut out once
with fontTools and saved as its own file. Cormorant also defaults to
old-style figures (a 9 that hangs below the line); while cutting, the digits
are switched to its lining figures so numbers sit on the baseline.

All fonts are SIL Open Font License. Nothing here is tracked by git.
"""
import logging
import os

log = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(BASE_DIR, "fonts")
SRC_DIR = os.path.join(FONT_DIR, "src")
GOOGLE = "https://raw.githubusercontent.com/google/fonts/main/ofl/"

BARLOW = ("BarlowCondensed-Medium.ttf", "BarlowCondensed-SemiBold.ttf", "BarlowCondensed-Regular.ttf")

# variable source file -> URL
SOURCES = {
    "CormorantGaramond-VF.ttf": GOOGLE + "cormorantgaramond/CormorantGaramond%5Bwght%5D.ttf",
    "CormorantGaramond-Italic-VF.ttf": GOOGLE + "cormorantgaramond/CormorantGaramond-Italic%5Bwght%5D.ttf",
    "Manrope-VF.ttf": GOOGLE + "manrope/Manrope%5Bwght%5D.ttf",
}

# static file -> (variable source, weight, switch to lining figures)
STATIC = {
    "Cormorant-Bold.ttf": ("CormorantGaramond-VF.ttf", 700, True),
    "Cormorant-SemiBold.ttf": ("CormorantGaramond-VF.ttf", 600, True),
    "Cormorant-SemiBoldItalic.ttf": ("CormorantGaramond-Italic-VF.ttf", 600, True),
    "Manrope-SemiBold.ttf": ("Manrope-VF.ttf", 600, False),
    "Manrope-Bold.ttf": ("Manrope-VF.ttf", 700, False),
    "Manrope-ExtraBold.ttf": ("Manrope-VF.ttf", 800, False),
}

DIGITS = "0123456789"


def _download(url, path):
    import requests
    resp = requests.get(url, timeout=120)
    resp.raise_for_status()
    with open(path + ".tmp", "wb") as fh:
        fh.write(resp.content)
    os.replace(path + ".tmp", path)


def make_static(src_path, weight, lining, out_path):
    """Cut one weight out of a variable font (and switch to lining figures)."""
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer

    font = instancer.instantiateVariableFont(TTFont(src_path), {"wght": weight})
    if lining:
        names = set(font.getGlyphOrder())
        for table in font["cmap"].tables:
            if not table.isUnicode():
                continue
            for ch in DIGITS:
                cp = ord(ch)
                glyph = table.cmap.get(cp)
                if glyph and glyph + ".lf" in names:
                    table.cmap[cp] = glyph + ".lf"
    font.save(out_path + ".tmp")
    os.replace(out_path + ".tmp", out_path)


def missing():
    names = list(BARLOW) + list(STATIC)
    return [n for n in names if not os.path.exists(os.path.join(FONT_DIR, n))]


def ensure_all():
    """Fetch/cut whatever is missing. Returns True if any new font file appeared."""
    os.makedirs(SRC_DIR, exist_ok=True)
    got = False
    for name in BARLOW:
        path = os.path.join(FONT_DIR, name)
        if os.path.exists(path):
            continue
        try:
            _download(GOOGLE + "barlowcondensed/" + name, path)
            got = True
            log.info("Downloaded font %s", name)
        except Exception as exc:
            log.warning("Couldn't download font %s: %s", name, exc)

    for name, (src, weight, lining) in STATIC.items():
        out = os.path.join(FONT_DIR, name)
        if os.path.exists(out):
            continue
        src_path = os.path.join(SRC_DIR, src)
        try:
            if not os.path.exists(src_path):
                _download(SOURCES[src], src_path)
            make_static(src_path, weight, lining, out)
            got = True
            log.info("Prepared font %s", name)
        except ImportError:
            log.warning("fontTools is missing, so %s can't be prepared. Run: pip install fonttools", name)
            break
        except Exception as exc:
            log.warning("Couldn't prepare font %s: %s", name, exc)
    return got
