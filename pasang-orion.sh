#!/usr/bin/env bash
# Memasang alat edit video untuk ORION (jalankan sebagai root, sekali saja).
set -e
DIR=/opt/petra-office-v2
VENV=/opt/orion-venv
[ "$(id -u)" = 0 ] || { echo "Jalankan sebagai root."; exit 1; }
HUSER=$(stat -c %U "$DIR/data")
echo "[1/4] Memasang ffmpeg..."
apt-get update -qq && apt-get install -y -qq ffmpeg python3-venv >/dev/null
echo "[2/4] Membuat lingkungan Python ORION..."
[ -d "$VENV" ] || python3 -m venv "$VENV"
"$VENV/bin/pip" install -q --upgrade pip
"$VENV/bin/pip" install -q auto-editor gdown
echo "[3/4] Memasang pengenal suara untuk transkrip (bisa beberapa menit)..."
"$VENV/bin/pip" install -q faster-whisper || echo "   (transkrip dilewati: faster-whisper gagal dipasang, potong-diam tetap jalan)"
chown -R "$HUSER:$HUSER" "$VENV"
echo "   Mengunduh model transkrip bahasa Indonesia (sekitar 500 MB, sekali saja)..."
sudo -u "$HUSER" -H "$VENV/bin/python" -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8'); print('   model siap')" || echo "   (model akan diunduh saat transkrip pertama)"
mkdir -p "$DIR/data/media" && chown -R "$HUSER:$HUSER" "$DIR/data/media"
echo "[4/4] Cek versi:"
ffmpeg -version | head -1
"$VENV/bin/auto-editor" --version 2>/dev/null | head -1 || true
"$VENV/bin/python" -c "import gdown; print('gdown', gdown.__version__)"
echo "Selesai. ORION siap mengedit video."
