"""Kartu thumbnail: ikon + judul + gambar live yang bisa di-zoom dan digeser.

Interaksi pada gambar:
  - scroll          : zoom in/out ke titik kursor
  - seret (kiri)    : geser area yang dipantau (saat di-zoom)
  - klik (tanpa seret): pindah ke window itu
  - klik tengah     : reset zoom
"""
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gtk, Gdk, GdkPixbuf, Pango

THUMB_W, THUMB_H = 190, 130        # ukuran saat sidebar di-hover (besar)
COMPACT_W, COMPACT_H = 120, 80     # ukuran saat sidebar kecil
MAX_ZOOM = 8.0
ZOOM_STEP = 1.25
DRAG_THRESHOLD = 4  # piksel; di bawah ini dianggap klik, bukan seret


class Thumb(Gtk.EventBox):
    def __init__(self, win, on_click, on_unpin, on_view=None):
        super().__init__()
        self.win = win
        self._on_click = on_click
        self._on_view = on_view
        self._full = None          # frame penuh terakhir (GdkPixbuf)
        self._max_w, self._max_h = THUMB_W, THUMB_H
        self.zoom = 1.0
        self.cx = self.cy = 0.5    # pusat area yang dilihat, pecahan 0..1
        self._press = None
        self._last = None
        self._moved = False

        self.get_style_context().add_class("thumb")
        self.set_tooltip_text("Scroll: zoom • Seret: geser • Klik: buka window • Klik tengah: reset")
        self.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.BUTTON1_MOTION_MASK
            | Gdk.EventMask.SCROLL_MASK
            | Gdk.EventMask.SMOOTH_SCROLL_MASK
        )
        self.connect("button-press-event", self._pressed)
        self.connect("button-release-event", self._released)
        self.connect("motion-notify-event", self._motion)
        self.connect("scroll-event", self._scroll)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.add(box)

        header = Gtk.Box(spacing=6)
        self.icon = Gtk.Image.new_from_pixbuf(win.get_mini_icon())
        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        theme = Gtk.IconTheme.get_default()
        icon_name = next(
            (n for n in ("go-jump-symbolic", "go-next-symbolic", "window-new-symbolic")
             if theme.has_icon(n)),
            "window-new-symbolic",
        )
        self.open_btn = Gtk.Button.new_from_icon_name(icon_name, Gtk.IconSize.MENU)
        self.open_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.open_btn.set_tooltip_text("Buka window ini")
        self.open_btn.connect("clicked", lambda *_: on_click(win, Gtk.get_current_event_time()))
        self.zoom_lbl = Gtk.Label()
        self.zoom_lbl.set_no_show_all(True)
        close = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU)
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.set_tooltip_text("Berhenti pantau window ini")
        close.connect("clicked", lambda *_: on_unpin(win))
        header.pack_start(self.icon, False, False, 0)
        header.pack_start(spacer, True, True, 0)
        header.pack_end(close, False, False, 0)
        header.pack_end(self.open_btn, False, False, 0)
        header.pack_end(self.zoom_lbl, False, False, 0)
        header.show_all()
        header.set_no_show_all(True)  # tampil/sembunyi diatur set_compact()
        self.header = header

        self.image = Gtk.Image()
        self.note = Gtk.Label()
        self.note.get_style_context().add_class("note")
        self.note.set_no_show_all(True)
        box.pack_start(header, False, False, 0)
        box.pack_start(self.image, False, False, 0)
        box.pack_start(self.note, False, False, 0)
        self.refresh_title()

    # --- tampilan -------------------------------------------------------
    def refresh_title(self):
        """Judul tidak ditampilkan di kartu (hemat ruang); muncul sebagai tooltip."""
        name = self.win.get_name() or "(tanpa judul)"
        self.set_tooltip_text(
            name + "\nScroll: zoom • Seret: geser • Klik: buka window • Klik tengah: reset"
        )

    def has_frame(self):
        return self._full is not None

    def view_state(self):
        return self.zoom, self.cx, self.cy

    def restore_view(self, zoom, cx, cy):
        """Pulihkan zoom/posisi dari config."""
        self.zoom = min(max(float(zoom), 1.0), MAX_ZOOM)
        self.cx, self.cy = float(cx), float(cy)
        self._clamp()
        if self._full is not None:
            self._render()

    def _notify_view(self):
        if self._on_view is not None:
            self._on_view(self)

    def set_note(self, text):
        """Keterangan kecil di bawah gambar (mis. kenapa belum ada preview); None = sembunyikan."""
        if text:
            self.note.set_text(text)
            self.note.show()
        else:
            self.note.hide()

    def set_goto(self, text):
        """Teks tooltip tombol buka (mis. 'Pergi ke Workspace 3'); None = default."""
        self.open_btn.set_tooltip_text(text or "Buka window ini")

    def set_compact(self, compact):
        """Mode kecil: gambar mungil tanpa judul/tombol. Mode besar: ukuran penuh + header."""
        self._max_w, self._max_h = (COMPACT_W, COMPACT_H) if compact else (THUMB_W, THUMB_H)
        self.header.set_visible(not compact)
        if self._full is not None:
            self._render()

    def set_active(self, active):
        ctx = self.get_style_context()
        if active:
            ctx.add_class("active")
        else:
            ctx.remove_class("active")

    def set_frame(self, full_pixbuf, live):
        """Simpan frame penuh terbaru (jika ada) lalu gambar ulang. live=False -> redup."""
        if full_pixbuf is not None:
            self._full = full_pixbuf
        if self._full is not None:
            self._render()
        else:
            icon = self.win.get_icon()
            if icon is not None:
                self.image.set_from_pixbuf(icon)
        ctx = self.get_style_context()
        if live:
            ctx.remove_class("stale")
        else:
            ctx.add_class("stale")

    def _region(self):
        """(x, y, lebar, tinggi) area yang dilihat sebagai pecahan 0..1, atau None."""
        if self.zoom <= 1.0001:
            return None
        size = 1.0 / self.zoom
        return self.cx - size / 2, self.cy - size / 2, size, size

    def _clamp(self):
        if self.zoom <= 1.0001:
            self.zoom, self.cx, self.cy = 1.0, 0.5, 0.5
            return
        half = 0.5 / self.zoom
        self.cx = min(max(self.cx, half), 1.0 - half)
        self.cy = min(max(self.cy, half), 1.0 - half)

    def _render(self):
        full = self._full
        fw, fh = full.get_width(), full.get_height()
        region = self._region()
        if region is None:
            src, sw, sh, upscale = full, fw, fh, False
        else:
            x, y, rw, rh = region
            px, py = max(0, int(x * fw)), max(0, int(y * fh))
            sw = max(1, min(int(rw * fw), fw - px))
            sh = max(1, min(int(rh * fh), fh - py))
            src, upscale = full.new_subpixbuf(px, py, sw, sh), True
        scale = min(self._max_w / sw, self._max_h / sh)
        if not upscale:
            scale = min(scale, 1.0)
        nw, nh = max(1, int(sw * scale)), max(1, int(sh * scale))
        self.image.set_from_pixbuf(src.scale_simple(nw, nh, GdkPixbuf.InterpType.BILINEAR))
        if self.zoom > 1.0001:
            self.zoom_lbl.set_text("×%.1f" % self.zoom)
            self.zoom_lbl.show()
        else:
            self.zoom_lbl.hide()

    # --- interaksi ------------------------------------------------------
    def _cursor_fraction(self, ex, ey):
        """Posisi kursor di dalam gambar yang tampil, sebagai pecahan 0..1."""
        pb = self.image.get_pixbuf()
        res = self.image.translate_coordinates(self, 0, 0)
        if pb is None or res is None:
            return 0.5, 0.5
        ox, oy = res[-2], res[-1]
        ox += (self.image.get_allocated_width() - pb.get_width()) / 2
        oy += (self.image.get_allocated_height() - pb.get_height()) / 2
        fx = (ex - ox) / max(1, pb.get_width())
        fy = (ey - oy) / max(1, pb.get_height())
        return min(max(fx, 0.0), 1.0), min(max(fy, 0.0), 1.0)

    def _scroll(self, _widget, event):
        if event.direction == Gdk.ScrollDirection.UP:
            steps = 1.0
        elif event.direction == Gdk.ScrollDirection.DOWN:
            steps = -1.0
        elif event.direction == Gdk.ScrollDirection.SMOOTH:
            steps = -event.get_scroll_deltas()[2]
        else:
            return False
        if steps == 0 or self._full is None:
            return True
        new_zoom = min(max(self.zoom * ZOOM_STEP ** steps, 1.0), MAX_ZOOM)
        if new_zoom == self.zoom:
            return True
        fx, fy = self._cursor_fraction(event.x, event.y)
        x, y, rw, rh = self._region() or (0.0, 0.0, 1.0, 1.0)
        under_x, under_y = x + fx * rw, y + fy * rh  # titik window di bawah kursor
        self.zoom = new_zoom
        size = 1.0 / new_zoom
        self.cx = under_x - fx * size + size / 2
        self.cy = under_y - fy * size + size / 2
        self._clamp()
        self._render()
        self._notify_view()
        return True

    def _pressed(self, _widget, event):
        if event.button == 1:
            self._press = self._last = (event.x_root, event.y_root)
            self._moved = False
        elif event.button == 2:
            self.zoom, self.cx, self.cy = 1.0, 0.5, 0.5
            if self._full is not None:
                self._render()
            self._notify_view()
        return False

    def _motion(self, _widget, event):
        if self._last is None:
            return False
        dx, dy = event.x_root - self._last[0], event.y_root - self._last[1]
        self._last = (event.x_root, event.y_root)
        if not self._moved:
            if (abs(event.x_root - self._press[0]) < DRAG_THRESHOLD
                    and abs(event.y_root - self._press[1]) < DRAG_THRESHOLD):
                return True
            self._moved = True
        pb = self.image.get_pixbuf()
        if self.zoom > 1.0001 and pb is not None and self._full is not None:
            size = 1.0 / self.zoom
            self.cx -= dx / max(1, pb.get_width()) * size
            self.cy -= dy / max(1, pb.get_height()) * size
            self._clamp()
            self._render()
            self._notify_view()
        return True

    def _released(self, _widget, event):
        if event.button == 1 and self._press is not None:
            if not self._moved:
                self._on_click(self.win, event.time)
            self._press = self._last = None
        return False
