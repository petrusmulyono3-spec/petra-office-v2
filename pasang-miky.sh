#!/usr/bin/env bash
# Menyambungkan Miky ke kantor: menjadwalkan miky-cek.sh setiap 5 menit lewat cron.
set -e
DIR=/opt/petra-office-v2
LINE="*/5 * * * * $DIR/miky-cek.sh >> /var/log/miky-cek.log 2>&1"
chmod +x "$DIR/miky-cek.sh"
( crontab -l 2>/dev/null | grep -v 'miky-cek.sh' ; echo "$LINE" ) | crontab -
echo "[1/2] Jadwal cek kantor tiap 5 menit sudah dipasang:"
crontab -l | grep miky-cek
python3 "$DIR/office.py" status --miky --state siaga --catatan "Tersambung ke kantor, menunggu tugas" >/dev/null
echo "[2/2] Status Miky di kantor: siaga. Kirim chat dari kantor untuk mengujinya."
echo "Log pengecekan: tail -f /var/log/miky-cek.log"
