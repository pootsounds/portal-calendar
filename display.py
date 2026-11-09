"""Thin wrapper around Waveshare's `waveshare_epd` drivers for black/red panels."""
import importlib
import logging
import threading

from config import DRIVERS

log = logging.getLogger(__name__)
_hw_lock = threading.Lock()


def native_size(driver):
    _, w, h = DRIVERS.get(driver, DRIVERS["epd7in5b_V2"])
    return w, h


def canvas_size(driver, rotation):
    """Size of the image we draw on, after the user's rotation."""
    w, h = native_size(driver)
    # Waveshare lists small panels as portrait (w < h); treat the long side as width.
    if w < h:
        w, h = h, w
    return (h, w) if rotation in (90, 270) else (w, h)


def to_native(img, rotation):
    return img.rotate(rotation, expand=True) if rotation else img


class Display:
    def __init__(self, driver, simulate):
        self.driver = driver
        self.simulate = simulate
        self.last_error = ""

    def _epd(self):
        module = importlib.import_module(f"waveshare_epd.{self.driver}")
        return module.EPD()

    def show(self, black, red, rotation):
        """black/red are mode '1' images (0 = ink, 255 = paper) at canvas size."""
        if self.simulate:
            log.info("Simulate mode: skipping hardware refresh")
            return True
        black, red = to_native(black, rotation), to_native(red, rotation)
        with _hw_lock:
            try:
                epd = self._epd()
                epd.init()
                epd.display(epd.getbuffer(black), epd.getbuffer(red))
                epd.sleep()  # important: leaving the panel powered can damage it
                self.last_error = ""
                return True
            except Exception as exc:
                log.exception("Display refresh failed")
                self.last_error = f"{type(exc).__name__}: {exc}"[:200]
                return False

    def clear(self):
        if self.simulate:
            return True
        with _hw_lock:
            try:
                epd = self._epd()
                epd.init()
                epd.Clear()
                epd.sleep()
                self.last_error = ""
                return True
            except Exception as exc:
                log.exception("Display clear failed")
                self.last_error = f"{type(exc).__name__}: {exc}"[:200]
                return False
