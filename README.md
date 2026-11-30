# Stage Manager Linux

Sidebar kiri ala Stage Manager macOS untuk Xubuntu / XFCE (X11).

## Pakai
```
./scripts/install-deps.sh   # sekali saja
./run.sh
```
0. Sidebar default **kecil dan setengah tersembunyi** di tepi kiri layar. Arahkan mouse ke tepi
   kiri: sidebar membesar dan masuk penuh; menciut lagi setelah mouse pergi.
   (Atur `COLLAPSED_W`, `HIDDEN_FRACTION`, `WIDTH` di `stagemanager/sidebar.py`.)
1. Klik **＋ Pilih window**, centang window yang mau dipantau.
2. Thumbnail live muncul di sidebar (refresh sekitar 3 FPS).
3. Klik thumbnail: pindah ke workspace window itu dan aktifkan.
4. **Scroll** di atas thumbnail untuk zoom ke titik kursor (sampai ×8), **seret** untuk menggeser
   area yang dipantau, **klik tengah** untuk reset zoom. Label ×N di kartu menunjukkan level zoom.
5. Tombol ✕ di kartu: berhenti memantau window itu.

Pilihan disimpan di `~/.config/stagemanager/config.json` (dicocokkan dengan kelas app + judul window).

## Catatan
- Aktifkan compositor: Settings → Window Manager Tweaks → Compositor, kalau thumbnail hitam.
- Window di workspace lain atau yang di-minimize tampil redup dengan frame terakhir (bukan live).
- Lihat `plan.md` untuk rencana dan milestone.
