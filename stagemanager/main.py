"""Entry point: python3 -m stagemanager.main"""
import os
import signal
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Wnck", "3.0")
from gi.repository import Gtk, Wnck


def main():
    if os.environ.get("XDG_SESSION_TYPE", "x11") != "x11":
        print("Peringatan: aplikasi ini butuh sesi X11, bukan Wayland.", file=sys.stderr)

    # Harus dipanggil sebelum Wnck.Screen dibuat, supaya bisa pindah workspace.
    Wnck.set_client_type(Wnck.ClientType.PAGER)
    screen = Wnck.Screen.get_default()
    screen.force_update()

    from .sidebar import Sidebar

    sidebar = Sidebar(screen)
    sidebar.show_all()
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    Gtk.main()


if __name__ == "__main__":
    main()
