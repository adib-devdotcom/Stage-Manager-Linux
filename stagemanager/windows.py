"""Wrapper tipis di atas libwnck: daftar window, status live, dan aktivasi."""
import gi

gi.require_version("Wnck", "3.0")
from gi.repository import Wnck

# Judul window milik aplikasi ini sendiri (supaya tidak muncul di daftar pilihan).
OWN_TITLES = {"StageManagerSidebar", "Pilih window yang dipantau"}


def is_candidate(win):
    """Window normal milik user yang layak dipantau."""
    if win.get_name() in OWN_TITLES:
        return False
    if win.get_window_type() != Wnck.WindowType.NORMAL:
        return False
    if win.is_skip_tasklist():
        return False
    return True


def candidates(screen):
    return [w for w in screen.get_windows() if is_candidate(w)]


def key_of(win):
    """Kunci untuk mengingat pilihan antar sesi: (kelas app, judul window)."""
    return (win.get_class_group_name() or "", win.get_name() or "")


def label_of(win):
    app = win.get_class_group_name() or win.get_application().get_name()
    return "%s — %s" % (app, win.get_name())


def is_live(screen, win):
    """True kalau isi window bisa di-capture sekarang (terlihat di workspace aktif)."""
    if win.is_minimized():
        return False
    ws = screen.get_active_workspace()
    if ws is None:
        return True
    return win.is_pinned() or win.is_sticky() or win.is_on_workspace(ws)


def why_not_live(screen, win):
    """Alasan singkat kenapa window tidak bisa di-capture sekarang, atau None kalau bisa."""
    if win.is_minimized():
        return "Di-minimize"
    ws = win.get_workspace()
    if ws is not None and not is_live(screen, win):
        return "Workspace %d" % (ws.get_number() + 1)
    return None


def other_workspace(screen, win):
    """Nomor workspace (mulai 1) kalau window ada di workspace lain dan tidak di-minimize, kalau tidak None."""
    if win.is_minimized() or is_live(screen, win):
        return None
    ws = win.get_workspace()
    return ws.get_number() + 1 if ws is not None else None


def goto(win, timestamp=0):
    """Pindah ke workspace window itu, lalu aktifkan window-nya."""
    ws = win.get_workspace()
    if ws is not None:
        ws.activate(timestamp)
    if win.is_minimized():
        win.unminimize(timestamp)
    win.activate(timestamp)


def move_here(screen, win):
    """Bawa window ke workspace aktif (tanpa mengaktifkannya)."""
    ws = screen.get_active_workspace()
    if ws is None or win.is_pinned() or win.is_sticky() or win.is_on_workspace(ws):
        return
    win.move_to_workspace(ws)


def bring_here(screen, win, timestamp=0):
    """Mode satu workspace: bawa window ke workspace aktif lalu aktifkan."""
    move_here(screen, win)
    if win.is_minimized():
        win.unminimize(timestamp)
    win.activate(timestamp)
