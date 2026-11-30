"""Sidebar kiri bertipe DOCK: kartu thumbnail window yang dipilih user.

- Background transparan (butuh compositor) dan tinggi mengikuti jumlah kartu.
- Default: kecil dan sebagian keluar dari tepi kiri layar (hemat ruang).
- Saat di-hover: membesar dan masuk penuh; menciut lagi setelah pointer pergi.
"""
import json
import os
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gtk, Gdk, GdkX11, GLib, Pango  # noqa: F401 (GdkX11 untuk get_xid)

from . import capture, windows
from .peek import Peeker
from .picker import Picker
from .thumbnail import Thumb

WIDTH = 220               # lebar saat di-hover (besar)
COLLAPSED_W = 150         # lebar saat kecil
HIDDEN_FRACTION = 0.5     # bagian sidebar kecil yang tersembunyi di luar tepi kiri layar
COLLAPSE_DELAY_MS = 400   # jeda sebelum menciut setelah pointer pergi
REFRESH_MS = 300
ANIM_MS = 180            # durasi animasi geser masuk/keluar
SAVE_DELAY_MS = 600      # jeda simpan config setelah zoom berubah
PEEK_INTERVAL_S = 6      # seberapa sering preview window di workspace lain disegarkan
PEEK_RETRY_S = 20        # jeda sebelum mencoba lagi kalau intipan gagal
TOP_MARGIN = 8
CONFIG = os.path.expanduser("~/.config/stagemanager/config.json")

CSS = b"""
.sidebar { background-color: rgba(0, 0, 0, 0); }
.sidebar scrolledwindow, .sidebar viewport { background-color: rgba(0, 0, 0, 0); }
.sidebar label { color: #dddddd; }
.empty-hint { background-color: rgba(30, 30, 34, 0.88); border-radius: 8px;
              padding: 8px; margin: 4px 8px; }
.thumb { background-color: rgba(30, 30, 34, 0.88); border-radius: 8px;
         padding: 6px; margin: 4px 8px; }
.thumb.active { background-color: rgba(52, 82, 127, 0.92); }
.thumb.stale image { opacity: 0.8; }
.thumb .note { font-size: 85%; color: #aaaaaa; }
.thumb .goto { font-size: 85%; padding: 2px 6px; }
.chk { background-color: rgba(30, 30, 34, 0.88); border-radius: 8px;
        padding: 4px 8px; margin: 0 8px; }
"""


class Sidebar(Gtk.Window):
    def __init__(self, screen):
        super().__init__(title="StageManagerSidebar")
        self.wscreen = screen
        self.thumbs = {}  # xid -> Thumb
        self.saved = self._load()
        self.expanded = False
        self._collapse_id = None
        self._anim_id = None
        self._save_id = None
        self._cur_x = 0.0
        self._peek_info = {}   # xid -> (waktu intipan terakhir, berhasil?)
        self.peeker = Peeker(screen)

        display = Gdk.Display.get_default()
        mon = display.get_primary_monitor() or display.get_monitor(0)
        geo, work = mon.get_geometry(), mon.get_workarea()
        self.mon_x, self.work_y, self.work_h = geo.x, work.y, work.height
        self._cur_x = float(self._target_x())

        # Transparan: pakai visual RGBA (kalau compositor aktif).
        visual = self.get_screen().get_rgba_visual()
        if visual is not None:
            self.set_visual(visual)
        self.set_app_paintable(True)

        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.get_style_context().add_class("sidebar")
        self.set_default_size(COLLAPSED_W, 1)
        self.move(self._target_x(), work.y + TOP_MARGIN)
        self.stick()

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.add(root)
        self.add_btn = Gtk.Button(label="＋")
        self.add_btn.set_margin_start(8)
        self.add_btn.set_margin_end(8)
        root.pack_start(self.add_btn, False, False, 0)
        self.add_btn.connect("clicked", self._open_picker)

        self.single_chk = Gtk.CheckButton(label="Satu workspace")
        self.single_chk.set_tooltip_text(
            "Aktif: klik kartu membawa window ke workspace ini (semua tetap live), "
            "bukan pindah workspace."
        )
        self.single_chk.set_active(self.single)
        self.single_chk.connect("toggled", self._on_single_toggled)
        self.peek_chk = Gtk.CheckButton(label="Intip workspace lain")
        self.peek_chk.set_tooltip_text(
            "Aktif: window di workspace lain sesaat dibawa ke luar layar untuk difoto, "
            "supaya previewnya tetap ada dan diperbarui."
        )
        self.peek_chk.set_active(self.peek)
        self.peek_chk.connect("toggled", self._on_peek_toggled)
        for chk in (self.single_chk, self.peek_chk):
            lbl = chk.get_child()
            if isinstance(lbl, Gtk.Label):
                lbl.set_ellipsize(Pango.EllipsizeMode.END)
        self.chk_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.chk_wrap.get_style_context().add_class("chk")
        self.chk_wrap.pack_start(self.single_chk, True, True, 0)
        self.chk_wrap.pack_start(self.peek_chk, True, True, 0)
        self.chk_wrap.set_no_show_all(True)
        self.single_chk.set_no_show_all(False)
        root.pack_start(self.chk_wrap, False, False, 0)

        self.empty = Gtk.Label(label="Belum ada window\nyang dipantau.")
        self.empty.set_justify(Gtk.Justification.CENTER)
        self.empty.get_style_context().add_class("empty-hint")
        # Supaya show_all() di main tidak memunculkannya lagi; visibilitas diatur _update_empty().
        self.empty.set_no_show_all(True)
        root.pack_start(self.empty, False, False, 0)

        # Tinggi daftar mengikuti isi, maksimal setinggi area kerja layar.
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_height(True)
        scroll.set_max_content_height(work.height - 80)
        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        scroll.add(self.list_box)
        root.pack_start(scroll, False, False, 0)

        self.picker = Picker(
            screen, self.is_pinned, self.pin, self.unpin, geo.x + WIDTH + 10, work.y + 40
        )
        self.picker.connect("hide", lambda *_: self._schedule_collapse())

        self.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("enter-notify-event", self._on_enter)
        self.connect("leave-notify-event", self._on_leave)

        screen.connect("window-opened", self._on_opened)
        screen.connect("window-closed", self._on_closed)
        screen.connect("active-window-changed", lambda *_: self._sync_active())
        self.connect("destroy", lambda *_: self.peeker.abort())
        self.connect("destroy", Gtk.main_quit)

        for win in windows.candidates(screen):
            self._auto_pin(win)
        self._apply_state()
        GLib.timeout_add(REFRESH_MS, self._tick)

    # --- mode kecil / besar --------------------------------------------
    def _target_width(self):
        return WIDTH if self.expanded else COLLAPSED_W

    def _target_x(self):
        if self.expanded:
            return self.mon_x
        return self.mon_x - int(COLLAPSED_W * HIDDEN_FRACTION)

    def _set_expanded(self, value):
        if value == self.expanded:
            return
        self.expanded = value
        self._apply_state()
        self._animate()

    def _apply_state(self):
        compact = not self.expanded
        self.chk_wrap.set_visible(self.expanded)
        self.single_chk.set_visible(True)
        self.peek_chk.set_visible(True)
        for thumb in self.thumbs.values():
            thumb.set_compact(compact)
        self.add_btn.set_label("＋ Pilih window" if self.expanded else "＋")
        self._update_empty()
        self._fit()

    def _on_enter(self, _widget, _event):
        self._cancel_collapse()
        self._set_expanded(True)
        return False

    def _on_leave(self, _widget, event):
        if event.detail == Gdk.NotifyType.INFERIOR:  # pindah ke widget anak, bukan keluar
            return False
        self._schedule_collapse()
        return False

    def _schedule_collapse(self):
        self._cancel_collapse()
        self._collapse_id = GLib.timeout_add(COLLAPSE_DELAY_MS, self._maybe_collapse)

    def _cancel_collapse(self):
        if self._collapse_id is not None:
            GLib.source_remove(self._collapse_id)
            self._collapse_id = None

    def _maybe_collapse(self):
        self._collapse_id = None
        if self.picker.get_visible() or self._pointer_inside():
            return False
        self._set_expanded(False)
        return False

    def _pointer_inside(self):
        seat = Gdk.Display.get_default().get_default_seat()
        _screen, px, py = seat.get_pointer().get_position()
        x, y = self.get_position()
        return (x <= px < x + self.get_allocated_width()
                and y <= py < y + self.get_allocated_height())

    # --- tinggi dinamis -------------------------------------------------
    def _fit(self):
        """Pas dengan isi (lebar sesuai mode), tengahkan vertikal, tempel ke tepi kiri."""
        width = self._target_width()
        self.set_size_request(width, -1)
        # Pakai tinggi *natural* (bukan minimum): area scroll punya minimum hampir nol.
        _, nat_h = self.get_preferred_height_for_width(width)
        nat_h = max(1, nat_h)  # sebelum ditampilkan, tinggi bisa 0
        if self.get_allocated_width() != width or abs(self.get_allocated_height() - nat_h) > 1:
            self.resize(width, nat_h)
        target_y = self.work_y + max(TOP_MARGIN, (self.work_h - nat_h) // 2)
        target_x = int(round(self._cur_x))
        cur_x, cur_y = self.get_position()
        if abs(cur_y - target_y) > 1 or cur_x != target_x:
            self.move(target_x, target_y)

    # --- pilihan window -------------------------------------------------
    def is_pinned(self, win):
        return win.get_xid() in self.thumbs

    def pin(self, win):
        xid = win.get_xid()
        if xid in self.thumbs:
            return
        if self.single and not win.is_minimized():
            windows.move_here(self.wscreen, win)
        thumb = Thumb(win, self._open_window, self.unpin, self._view_changed)
        thumb.set_compact(not self.expanded)
        saved_view = self.views.get("\t".join(windows.key_of(win)))
        if saved_view:
            thumb.restore_view(*saved_view)
        win.connect("name-changed", lambda *_: thumb.refresh_title())
        self.thumbs[xid] = thumb
        self.list_box.pack_start(thumb, False, False, 0)
        thumb.show_all()
        self.saved.add(windows.key_of(win))
        self._save()
        self._sync_active()
        self._update_empty()
        self._fit()

    def unpin(self, win):
        thumb = self.thumbs.pop(win.get_xid(), None)
        if thumb is not None:
            self.list_box.remove(thumb)
        self.saved.discard(windows.key_of(win))
        self._save()
        self._update_empty()
        self._fit()
        if self.picker.get_visible():
            self.picker.rebuild()

    def _auto_pin(self, win):
        """Pin otomatis kalau cocok dengan pilihan sesi sebelumnya."""
        if windows.key_of(win) in self.saved and win.get_xid() not in self.thumbs:
            self.pin(win)

    # --- sinyal Wnck ----------------------------------------------------
    def _on_opened(self, _screen, win):
        if windows.is_candidate(win):
            GLib.timeout_add(500, lambda: self._auto_pin(win) or False)

    def _on_closed(self, _screen, win):
        thumb = self.thumbs.pop(win.get_xid(), None)
        if thumb is not None:
            self.list_box.remove(thumb)
            self._update_empty()
            self._fit()

    def _sync_active(self):
        active = self.wscreen.get_active_window()
        axid = active.get_xid() if active is not None else None
        for xid, thumb in self.thumbs.items():
            thumb.set_active(xid == axid)

    def _update_empty(self):
        self.empty.set_visible(self.expanded and not self.thumbs)

    # --- refresh thumbnail ---------------------------------------------
    def _tick(self):
        for xid, thumb in list(self.thumbs.items()):
            live = windows.is_live(self.wscreen, thumb.win)
            frame = capture.grab(xid) if live else None
            thumb.set_frame(frame, live and frame is not None)
            other = windows.other_workspace(self.wscreen, thumb.win)
            goto_text = None
            if other:
                if self.single:
                    goto_text = ("← WS%d" if not self.expanded else "Bawa dari Workspace %d") % other
                else:
                    goto_text = ("→ WS%d" if not self.expanded else "Pergi ke Workspace %d") % other
            thumb.set_goto(goto_text)
            note = None
            if other:
                self._maybe_peek(xid, thumb)
                last, ok = self._peek_info.get(xid, (0, True))
                if thumb.has_frame():
                    pass
                elif not self.peek:
                    note = "Aktifkan 'Intip workspace lain' untuk preview"
                elif not ok:
                    note = "Preview belum tersedia"
            elif not thumb.has_frame():
                note = windows.why_not_live(self.wscreen, thumb.win) or "Tidak bisa di-capture"
            thumb.set_note(note)
        self._fit()
        return True

    # --- picker & config ------------------------------------------------
    def _open_picker(self, *_):
        self._cancel_collapse()
        self._set_expanded(True)
        self.picker.show_all()
        self.picker.present()

    def _load(self):
        self.views = {}
        self.single = False
        self.peek = True
        try:
            with open(CONFIG) as f:
                data = json.load(f)
        except (OSError, ValueError):
            return set()
        if not isinstance(data, dict):
            return set()
        for k, v in (data.get("views") or {}).items():
            if isinstance(v, list) and len(v) == 3:
                self.views[k] = v
        self.single = bool(data.get("single_workspace", False))
        self.peek = bool(data.get("peek_other", True))
        return {tuple(k) for k in data.get("pinned", [])}

    def _save(self):
        try:
            os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
            with open(CONFIG, "w") as f:
                json.dump(
                    {
                        "pinned": [list(k) for k in sorted(self.saved)],
                        "views": self.views,
                        "single_workspace": self.single,
                        "peek_other": self.peek,
                    },
                    f, indent=2,
                )
        except OSError:
            pass

    def _save_later(self):
        if self._save_id is None:
            self._save_id = GLib.timeout_add(SAVE_DELAY_MS, self._save_now)

    def _save_now(self):
        self._save_id = None
        self._save()
        return False

    # --- zoom tersimpan ---------------------------------------------------
    def _view_changed(self, thumb):
        key = "\t".join(windows.key_of(thumb.win))
        z, cx, cy = thumb.view_state()
        if z > 1.0001:
            self.views[key] = [round(z, 3), round(cx, 4), round(cy, 4)]
        else:
            self.views.pop(key, None)
        self._save_later()

    # --- animasi geser ----------------------------------------------------
    def _animate(self):
        if self._anim_id is not None:
            GLib.source_remove(self._anim_id)
        self._anim_from = self._cur_x
        self._anim_to = float(self._target_x())
        self._anim_t0 = GLib.get_monotonic_time()
        self._anim_id = GLib.timeout_add(16, self._anim_step)

    def _anim_step(self):
        t = (GLib.get_monotonic_time() - self._anim_t0) / 1000.0 / ANIM_MS
        if t >= 1.0:
            self._cur_x = self._anim_to
            self._anim_id = None
            self._fit()
            return False
        e = 1.0 - (1.0 - t) ** 3  # ease-out
        self._cur_x = self._anim_from + (self._anim_to - self._anim_from) * e
        self._fit()
        return True

    # --- mode satu workspace ------------------------------------------------
    def _open_window(self, win, timestamp=0):
        if self.single:
            windows.bring_here(self.wscreen, win, timestamp)
        else:
            windows.goto(win, timestamp)

    def _on_single_toggled(self, chk):
        self.single = chk.get_active()
        self._save()
        if self.single:
            for thumb in self.thumbs.values():
                if not thumb.win.is_minimized():
                    windows.move_here(self.wscreen, thumb.win)

    # --- intip window di workspace lain -------------------------------------
    def _maybe_peek(self, xid, thumb):
        if not self.peek or self.peeker.busy:
            return
        last, ok = self._peek_info.get(xid, (0, True))
        gap = PEEK_INTERVAL_S if ok else PEEK_RETRY_S
        now = time.monotonic()
        if last and now - last < gap:
            return
        self._peek_info[xid] = (now, ok)
        self.peeker.start(thumb.win, lambda pb, x=xid, t=thumb: self._peek_done(x, t, pb))

    def _peek_done(self, xid, thumb, pixbuf):
        if pixbuf is not None and xid in self.thumbs:
            thumb.set_frame(pixbuf, False)
        self._peek_info[xid] = (time.monotonic(), pixbuf is not None)

    def _on_peek_toggled(self, chk):
        self.peek = chk.get_active()
        self._save()
