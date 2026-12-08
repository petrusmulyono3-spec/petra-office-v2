#!/usr/bin/env bash
# Menyambungkan Miky (Hermes) ke kantor. Jalankan sebagai root:
#   cd /opt/petra-office-v2 && git pull && bash pasang-miky.sh
# Otomatis mencari Hermes, lalu menjalankan kantor + jadwal cek sebagai pengguna pemilik Hermes.
set -e
DIR=/opt/petra-office-v2
[ "$(id -u)" = 0 ] || { echo "Jalankan sebagai root."; exit 1; }

# 1) Cari Hermes
HERMES=""
for p in /root/.local/bin/hermes /usr/local/bin/hermes /home/*/.local/bin/hermes; do
  [ -x "$p" ] && { HERMES="$p"; break; }
done
[ -n "$HERMES" ] || { echo "Hermes tidak ditemukan di VPS ini. Batal."; exit 1; }
HUSER=$(stat -c %U "$HERMES")
HHOME=$(getent passwd "$HUSER" | cut -d: -f6)
echo "$HERMES" > "$DIR/.hermes-path"
echo "[1/4] Hermes ditemukan: $HERMES (pengguna: $HUSER)"

# 2) Data kantor dimiliki pengguna Hermes supaya Miky bisa membaca & membalas
mkdir -p "$DIR/data"
chown -R "$HUSER:$HUSER" "$DIR/data" "$DIR/.env" "$DIR/.hermes-path"
chmod 600 "$DIR/.env"
mkdir -p /etc/systemd/system/petra-office-v2.service.d
printf '[Service]\nUser=%s\nGroup=%s\n' "$HUSER" "$HUSER" > /etc/systemd/system/petra-office-v2.service.d/user.conf
systemctl daemon-reload
systemctl restart petra-office-v2
sleep 2
curl -fsS http://127.0.0.1:8765/health >/dev/null && echo "[2/4] Kantor berjalan sebagai pengguna $HUSER" || { echo "Kantor gagal menyala:"; journalctl -u petra-office-v2 -n 20 --no-pager; exit 1; }

# 3) Jadwal cek tiap 1 menit di crontab pengguna Hermes (hapus versi root lama kalau ada)
( crontab -l 2>/dev/null | grep -v 'miky-cek.sh' ) | crontab - 2>/dev/null || true
chmod +x "$DIR/miky-cek.sh"
LOG="$HHOME/miky-cek.log"
LINE="* * * * * $DIR/miky-cek.sh >> $LOG 2>&1"
( crontab -u "$HUSER" -l 2>/dev/null | grep -v 'miky-cek.sh' ; echo "$LINE" ) | crontab -u "$HUSER" -
echo "[3/4] Jadwal cek tiap 1 menit terpasang untuk pengguna $HUSER"

# 4) Status awal
sudo -u "$HUSER" python3 "$DIR/office.py" status --miky --state siaga --catatan "Tersambung ke kantor, menunggu tugas" >/dev/null
echo "[4/4] Selesai. Miky akan membaca pesan dalam 1-2 menit."
echo "Lihat log: tail -f $LOG"
