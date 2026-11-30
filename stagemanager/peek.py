"""Intip window di workspace lain supaya preview-nya tetap ada.

xfwm4 menyembunyikan window di workspace lain, jadi isinya tidak bisa di-capture.
Triknya: sesaat membawa window ke workspace aktif di posisi yang hampir seluruhnya
di luar layar (xfwm4 menyisakan sekitar 28 px di tepi kiri), capture, lalu
kembalikan ke workspace dan posisi semula. Satu intipan berlangsung < 1 detik.
"""
import gi

gi.require_version("Wnck", "3.0")
from gi.repository import Wnck, GLib

from . import capture

MASK_XY = Wnck.WindowMoveResizeMask.X | Wnck.WindowMoveResizeMask.Y
PREP_MS = 50      # jeda antara set posisi (saat masih tersembunyi) dan pindah ke workspace aktif
SETTLE_MS = 220   # waktu bagi app untuk menggambar ulang setelah ditampilkan
RETRY_MS = 160
MAX_TRIES = 6


def is_black(pixbuf, samples=600):
    """True kalau gambar (hampir) hitam polos, tanda window belum menggambar."""
    n = pixbuf.get_n_channels()
    stride = pixbuf.get_rowstride()
    w, h = pixbuf.get_width(), pixbuf.get_height()
    px = pixbuf.get_pixels()
    side = int(samples ** 0.5) + 1
    for j in range(side):
        y = min(h - 1, j * h // side)
        for i in range(side):
            x = min(w - 1, i * w // side)
            o = y * stride + x * n
            if px[o] > 3 or px[o + 1] > 3 or px[o + 2] > 3:
                return False
    return True


class Peeker:
    def __init__(self, screen):
        self.screen = screen
        self.busy = False

    def start(self, win, done):
        """Mulai satu intipan. done(pixbuf_atau_None) dipanggil setelah window dikembalikan."""
        if self.busy:
            return False
        active = self.screen.get_active_workspace()
        ws0 = win.get_workspace()
        if (active is None or ws0 is None or win.is_minimized() or win.is_maximized()
                or win.is_fullscreen() or win.is_pinned() or win.is_sticky()
                or win.is_on_workspace(active)):
            return False
        self.busy = True
        self._win, self._ws0, self._done = win, ws0, done
        self._geo = win.get_geometry()
        self._tries = 0
        x, y, w, h = self._geo
        win.set_geometry(Wnck.WindowGravity.STATIC, MASK_XY, -w, y, w, h)
        GLib.timeout_add(PREP_MS, self._show, active)
        return True

    def _show(self, active):
        try:
            self._win.move_to_workspace(active)
        except Exception:
            self._finish(None)
            return False
        GLib.timeout_add(SETTLE_MS, self._grab)
        return False

    def _grab(self):
        self._tries += 1
        pb = capture.grab(self._win.get_xid())
        if pb is not None and not is_black(pb):
            self._finish(pb)
        elif self._tries >= MAX_TRIES:
            self._finish(None)
        else:
            GLib.timeout_add(RETRY_MS, self._grab)
        return False

    def _finish(self, pixbuf):
        win = self._win
        try:
            win.move_to_workspace(self._ws0)
            x, y, w, h = self._geo
            win.set_geometry(Wnck.WindowGravity.STATIC, MASK_XY, x, y, w, h)
        except Exception:
            pass
        self.busy = False
        done, self._done = self._done, None
        if done is not None:
            done(pixbuf)

    def abort(self):
        """Kembalikan window kalau app ditutup di tengah intipan."""
        if self.busy:
            self._finish(None)
