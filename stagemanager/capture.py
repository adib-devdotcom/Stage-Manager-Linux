"""Capture isi sebuah window X11 (butuh compositor aktif)."""
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
from gi.repository import Gdk, GdkX11


def grab(xid):
    """Kembalikan GdkPixbuf berukuran penuh dari window, atau None kalau gagal.

    Pemotongan (zoom) dan pengecilan dilakukan oleh widget thumbnail.
    """
    display = Gdk.Display.get_default()
    pixbuf = None
    display.error_trap_push()
    try:
        gwin = GdkX11.X11Window.foreign_new_for_display(display, xid)
        if gwin is not None:
            w, h = gwin.get_width(), gwin.get_height()
            if w >= 2 and h >= 2 and gwin.is_viewable():
                pixbuf = Gdk.pixbuf_get_from_window(gwin, 0, 0, w, h)
    except Exception:
        pixbuf = None
    finally:
        display.flush()
        display.error_trap_pop_ignored()
    return pixbuf
