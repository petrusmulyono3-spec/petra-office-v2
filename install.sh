#!/usr/bin/env bash
# Pemasang Kantor Petra AI v2. Jalankan sebagai root dari /opt/petra-office-v2:
#   bash install.sh
# Aman diulang. Kantor lama (petra-office) tidak disentuh.
set -euo pipefail
DIR=/opt/petra-office-v2
DOMAIN="${OFFICE_DOMAIN:-kantor.petrusmulyono.tech}"
PORT="${OFFICE_PORT:-8765}"
CADDY=/etc/caddy/Caddyfile

[ "$(id -u)" = 0 ] || { echo "Jalankan sebagai root."; exit 1; }
cd "$DIR"
command -v python3 >/dev/null || { echo "python3 tidak ada."; exit 1; }

# 1) Password kantor
if [ ! -f .env ]; then
  while true; do
    read -rsp "Buat password kantor (min 8 karakter): " P1; echo
    read -rsp "Ulangi password: " P2; echo
    [ "$P1" = "$P2" ] && [ ${#P1} -ge 8 ] && break
    echo "Password tidak sama atau kurang dari 8 karakter. Coba lagi."
  done
  umask 077
  printf 'OFFICE_PASSWORD=%s\nOFFICE_SECRET=%s\nOFFICE_HOST=127.0.0.1\nOFFICE_PORT=%s\n' \
    "$P1" "$(python3 -c 'import secrets;print(secrets.token_hex(32))')" "$PORT" > .env
  unset P1 P2
  echo "[1/4] Password tersimpan di $DIR/.env"
else
  echo "[1/4] .env sudah ada, password lama dipakai."
fi

# 2) Cek port
if ss -tln | grep -q ":$PORT " && ! systemctl is-active --quiet petra-office-v2; then
  echo "Port $PORT sudah dipakai program lain. Batal."; exit 1
fi

# 3) Layanan systemd
cp petra-office-v2.service /etc/systemd/system/petra-office-v2.service
systemctl daemon-reload
systemctl enable --now petra-office-v2 >/dev/null 2>&1
systemctl restart petra-office-v2
sleep 2
curl -fsS "http://127.0.0.1:$PORT/health" >/dev/null && echo "[2/4] Kantor v2 berjalan di port $PORT" || { echo "Kantor gagal menyala:"; journalctl -u petra-office-v2 -n 20 --no-pager; exit 1; }

# 4) Caddy: tambah alamat uji (dengan cadangan + validasi)
if grep -q "^$DOMAIN" "$CADDY"; then
  echo "[3/4] $DOMAIN sudah ada di Caddyfile, dilewati."
else
  BK="$CADDY.bak.v2-$(date +%Y%m%d_%H%M%S)"
  cp "$CADDY" "$BK"
  printf '\n%s {\n    reverse_proxy 127.0.0.1:%s\n}\n' "$DOMAIN" "$PORT" >> "$CADDY"
  if caddy validate --config "$CADDY" --adapter caddyfile >/dev/null 2>&1; then
    systemctl reload caddy
    echo "[3/4] $DOMAIN ditambahkan ke Caddy (cadangan: $BK)"
  else
    cp "$BK" "$CADDY"
    echo "Caddyfile tidak valid, dikembalikan ke cadangan. Batal."; exit 1
  fi
fi

echo "[4/4] Selesai. Buka: https://$DOMAIN"
echo "Sertifikat https bisa butuh 1-2 menit pada pembukaan pertama."
