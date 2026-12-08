#!/usr/bin/env bash
# Dijalankan cron setiap 1 menit (dari akun pengguna yang memiliki Hermes).
# Membangunkan Miky HANYA kalau ada chat/tugas baru. Tanpa pekerjaan = 0 token.
DIR=/opt/petra-office-v2
exec 9>"/tmp/miky-cek-$(id -u).lock"
flock -n 9 || exit 0                      # Miky masih bekerja dari putaran sebelumnya
# Render video yang sudah disetujui Owner (tanpa AI, berjalan di latar belakang)
for f in "$DIR"/data/media/*/disetujui; do
  [ -e "$f" ] || continue
  d=$(dirname "$f")
  [ -e "$d/render.done" ] || [ -e "$d/render.lock" ] && continue
  echo "$(date '+%F %T') merender $d"
  nohup /opt/orion-venv/bin/python "$DIR/orion.py" render "$d" >> "$d/render.log" 2>&1 &
done
python3 "$DIR/office.py" ada || exit 0    # tidak ada pekerjaan -> selesai
# Pakai rumah & lingkungan login yang sama seperti saat pemilik Hermes login ke terminal
HOME=$(getent passwd "$(id -un)" | cut -d: -f6); export HOME; cd "$HOME"
HERMES=$(cat "$DIR/.hermes-path" 2>/dev/null)
[ -x "$HERMES" ] || HERMES=$(bash -lc 'command -v hermes' 2>/dev/null)
[ -x "$HERMES" ] || { echo "$(date '+%F %T') hermes tidak ditemukan"; exit 1; }
echo "$(date '+%F %T') ada pekerjaan, membangunkan Miky"
PROMPT="Kamu Miky, Direktur Operasional Petra AI. Baca file $DIR/MIKY.md lalu jalankan rutinitas kantor di dalamnya sekarang juga, sampai semua chat Owner terbalas dan tugas yang bisa dikerjakan selesai. Gunakan alat python3 $DIR/office.py sesuai panduan."
python3 "$DIR/office.py" status --miky --state bekerja --catatan "Sedang membaca dan membalas pesan Owner" >/dev/null 2>&1
timeout 20m bash -lc '"$0" -z "$1"' "$HERMES" "$PROMPT"
RC=$?
python3 "$DIR/office.py" siaga-kalau-lupa >/dev/null 2>&1
echo "$(date '+%F %T') selesai (kode $RC)"
