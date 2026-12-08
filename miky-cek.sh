#!/usr/bin/env bash
# Dijalankan cron setiap 1 menit (dari akun pengguna yang memiliki Hermes).
# Membangunkan Miky HANYA kalau ada chat/tugas baru. Tanpa pekerjaan = 0 token.
DIR=/opt/petra-office-v2
exec 9>"/tmp/miky-cek-$(id -u).lock"
flock -n 9 || exit 0                      # Miky masih bekerja dari putaran sebelumnya
python3 "$DIR/office.py" ada || exit 0    # tidak ada pekerjaan -> selesai
HERMES=$(cat "$DIR/.hermes-path" 2>/dev/null)
[ -x "$HERMES" ] || HERMES=$(command -v hermes || ls "$HOME/.local/bin/hermes" /usr/local/bin/hermes 2>/dev/null | head -1)
[ -x "$HERMES" ] || { echo "$(date '+%F %T') hermes tidak ditemukan"; exit 1; }
echo "$(date '+%F %T') ada pekerjaan, membangunkan Miky"
cd "$HOME"
timeout 20m "$HERMES" -z "Kamu Miky, Direktur Operasional Petra AI. Baca file $DIR/MIKY.md lalu jalankan rutinitas kantor di dalamnya sekarang juga, sampai semua chat Owner terbalas dan tugas yang bisa dikerjakan selesai. Gunakan alat python3 $DIR/office.py sesuai panduan."
echo "$(date '+%F %T') selesai (kode $?)"
