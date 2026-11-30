# Stage Manager Linux (Xubuntu / XFCE) — Plan

## Tujuan
Sidebar di sisi kiri layar yang menampilkan thumbnail window yang sedang berjalan.
Klik thumbnail akan pindah ke workspace tempat window itu berada dan mengaktifkannya.
Preview dibuat live untuk window yang terlihat. Prioritas: **fungsional dulu, UI boleh biasa**.

## Ruang Lingkup MVP
- Sidebar kiri lebar tetap (sekitar 200 px), tinggi penuh layar.
- Daftar window normal (tanpa dock, panel, desktop).
- Thumbnail per window + judul + ikon app.
- Klik thumbnail: `pindah workspace` lalu `aktifkan window`.
- Refresh thumbnail berkala (3-5 FPS cukup).
- Ruang kiri layar dicadangkan (strut) supaya window lain tidak tertimpa.

## Di Luar Lingkup (nanti)
- Animasi halus, grouping per app, drag and drop.
- Wayland, multi-monitor yang rumit.
- Preview live untuk window di workspace lain (window manager meng-unmap, lihat Risiko).

## Tech Stack
- Python 3 + GTK3 (PyGObject) untuk UI.
- libwnck3 (`gir1.2-wnck-3.0`) untuk daftar window, workspace, aktivasi.
- Gdk / Cairo untuk capture dan render thumbnail.
- Opsional: python-xlib, `wmctrl` / `xdotool` sebagai fallback.
- Target: X11 (Xubuntu default), compositor xfwm4 aktif.

## Struktur Proyek
```
Stage-Manager-Linux/
  plan.md
  README.md
  requirements.txt
  stagemanager/
    __init__.py
    main.py        # entry point, GTK app
    sidebar.py     # window sidebar, strut, layout
    windows.py     # wrapper libwnck: list, filter, activate
    capture.py     # capture thumbnail per window
    thumbnail.py   # widget thumbnail (gambar + judul + ikon)
  scripts/
    install-deps.sh
```

## Arsitektur Singkat
1. `windows.py` mengambil `Wnck.Screen`, lalu mendengarkan sinyal `window-opened`, `window-closed`, `active-window-changed`, `workspace-changed`.
2. `sidebar.py` membuat window GTK bertipe DOCK, posisi x=0, tinggi penuh, lalu memasang `_NET_WM_STRUT_PARTIAL` (left = lebar sidebar).
3. Setiap window Wnck dibuatkan satu widget thumbnail.
4. Timer (`GLib.timeout_add`) memanggil `capture.py` untuk memperbarui gambar thumbnail.
5. Klik thumbnail memanggil `activate_window(win)`:
   - ambil `win.get_workspace()`, panggil `workspace.activate(timestamp)`
   - lalu `win.activate(timestamp)`
   - kalau window minimized, `win.unminimize(timestamp)` dulu.

## Strategi Capture
- Utama: `Gdk.pixbuf_get_from_window` pada `GdkX11.X11Window.foreign_new_for_display(display, xid)`, lalu scale ke lebar thumbnail.
- Window di workspace lain: tampilkan **frame terakhir yang tersimpan** (cache), tandai redup supaya jelas bukan live.
- Fallback kalau capture gagal: tampilkan ikon app besar.

## Milestone
### M1 — Daftar window (tanpa thumbnail)
- [ ] Setup proyek, venv, install dependensi.
- [ ] Window sidebar kiri bertipe DOCK + strut jalan.
- [ ] Tampilkan daftar judul + ikon dari Wnck.
- [ ] Update daftar saat window dibuka / ditutup.
- **Selesai kalau:** sidebar muncul, window lain tidak menimpanya, daftar akurat.

### M2 — Klik untuk pindah
- [ ] Klik item: pindah workspace + aktifkan window.
- [ ] Tangani window minimized.
- [ ] Sorot item untuk window yang sedang aktif.
- **Selesai kalau:** klik item mana pun membawa ke window yang benar di workspace yang benar.

### M3 — Thumbnail live
- [ ] Capture thumbnail window yang terlihat.
- [ ] Timer refresh 3-5 FPS, hanya untuk window yang terlihat.
- [ ] Cache frame terakhir untuk window di workspace lain.
- **Selesai kalau:** thumbnail bergerak saat isi window berubah, CPU tetap rendah.

### M4 — Kerapian
- [ ] Sembunyikan window sidebar sendiri dari daftar.
- [ ] Filter window utility / dialog kecil.
- [ ] Autostart (`~/.config/autostart/stagemanager.desktop`).
- [ ] README dan skrip install dependensi.

## Setup Dependensi (Xubuntu)
```
sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-wnck-3.0 \
  gir1.2-gdkpixbuf-2.0 python3-xlib wmctrl xdotool
```
Cek sesi X11: `echo $XDG_SESSION_TYPE` (harus `x11`).
Aktifkan compositor: Settings → Window Manager Tweaks → Compositor.

## Risiko dan Catatan
| Risiko | Dampak | Mitigasi |
|---|---|---|
| Window di workspace lain di-unmap oleh WM | Tidak bisa capture live | Tampilkan frame cache, tandai redup |
| Capture berat di CPU | Lag | FPS rendah, hanya window terlihat, ukuran kecil |
| Strut tidak dipatuhi xfwm4 | Window menimpa sidebar | Cek `xprop`, set `_NET_WM_STRUT_PARTIAL` benar |
| Capture hitam tanpa compositor | Thumbnail kosong | Wajibkan compositor aktif |
| Wayland | Seluruh pendekatan gagal | Pakai sesi X11 |

## Opsi Lanjutan (setelah fungsional)
- Mode "tanpa workspace" ala Stage Manager asli: semua window di satu workspace, klik thumbnail menukar window aktif ke tengah. Semua window tetap ter-map sehingga preview live jalan di semuanya.
- Grouping thumbnail per app.
- Pindah ke Qt/QML bila butuh animasi halus.

## Langkah Berikutnya
1. Kerjakan M1 (sidebar + daftar window).
2. Uji strut dan perilaku dock di xfwm4.
3. Lanjut M2 dan M3 berurutan.

## Status (30 Nov 2026)
- M1, M2, M3 sudah ditulis (kode lengkap di `stagemanager/`), lolos kompilasi dan jalan 8 detik tanpa error di `DISPLAY=:0`.
- Tambahan dari rencana awal: **picker** (`picker.py`) untuk memilih window yang dipantau; pilihan disimpan di `~/.config/stagemanager/config.json`.
- Belum diuji manual oleh user: strut (window lain tidak menimpa sidebar), thumbnail tidak hitam, pindah workspace.
- Sisa M4: filter window kecil, autostart, rapikan UI.
