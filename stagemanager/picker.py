"""Jendela kecil untuk memilih window mana yang dipantau di sidebar."""
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gtk, Gdk, Pango

from . import windows


class Picker(Gtk.Window):
    def __init__(self, screen, is_pinned, on_pin, on_unpin, x, y):
        super().__init__(title="Pilih window yang dipantau")
        self.wscreen = screen
        self._is_pinned = is_pinned
        self._on_pin = on_pin
        self._on_unpin = on_unpin
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.set_default_size(420, 360)
        self.move(x, y)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.set_border_width(10)
        self.add(outer)

        hint = Gtk.Label(label="Centang window yang mau dipantau di sidebar.", xalign=0)
        outer.pack_start(hint, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        scroll.add(self.list_box)
        outer.pack_start(scroll, True, True, 0)

        close = Gtk.Button(label="Selesai")
        close.connect("clicked", lambda *_: self.hide())
        outer.pack_start(close, False, False, 0)

        self.connect("delete-event", lambda *_: self.hide() or True)
        self.connect("show", lambda *_: self.rebuild())
        screen.connect("window-opened", lambda *_: self._maybe_rebuild())
        screen.connect("window-closed", lambda *_: self._maybe_rebuild())

    def _maybe_rebuild(self):
        if self.get_visible():
            self.rebuild()

    def rebuild(self):
        for child in self.list_box.get_children():
            self.list_box.remove(child)
        wins = windows.candidates(self.wscreen)
        if not wins:
            self.list_box.pack_start(Gtk.Label(label="Tidak ada window."), False, False, 0)
        for win in wins:
            check = Gtk.CheckButton(label=windows.label_of(win))
            check.get_child().set_ellipsize(Pango.EllipsizeMode.END)
            check.set_active(self._is_pinned(win))
            check.connect("toggled", self._toggled, win)
            self.list_box.pack_start(check, False, False, 0)
        self.list_box.show_all()

    def _toggled(self, button, win):
        if button.get_active():
            self._on_pin(win)
        else:
            self._on_unpin(win)
