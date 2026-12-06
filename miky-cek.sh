#!/usr/bin/env bash
# Dijalankan cron setiap 5 menit. Membangunkan Miky HANYA kalau ada chat/tugas baru.
# Kalau tidak ada pekerjaan, skrip berhenti tanpa memanggil AI (0 token).
DIR=/opt/petra-office-v2
exec 9>/tmp/miky-cek.lock
flock -n 9 || exit 0                      # Miky masih bekerja dari putaran sebelumnya
python3 "$DIR/office.py" ada || exit 0    # tidak ada pekerjaan -> selesai
HERMES=$(command -v hermes || ls "$HOME/.local/bin/hermes" /usr/local/bin/hermes 2>/dev/null | head -1)
[ -x "$HERMES" ] || { echo "$(date '+%F %T') hermes tidak ditemukan"; exit 1; }
echo "$(date '+%F %T') ada pekerjaan, membangunkan Miky"
timeout 20m "$HERMES" -z "Kamu Miky, Direktur Operasional Petra AI. Baca file $DIR/MIKY.md lalu jalankan rutinitas kantor di dalamnya sekarang juga, sampai semua chat Owner terbalas dan tugas yang bisa dikerjakan selesai. Gunakan alat python3 $DIR/office.py sesuai panduan." 
echo "$(date '+%F %T') selesai (kode $?)"
