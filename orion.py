#!/usr/bin/env python3
"""ORION - editor video panjang kantor Petra AI.

Pakai (dijalankan Miky, sebaiknya di latar belakang):
  /opt/orion-venv/bin/python /opt/petra-office-v2/orion.py SUMBER [--judul "..."] [--margin 0.3] [--transkrip]

SUMBER: link Google Drive (dibagikan "Siapa saja yang memiliki link") atau path file di VPS.
Hasil disimpan di data/media/<nama>/ lalu dilaporkan ke kantor dengan link unduh.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
MEDIA = DATA / "media"
WIB = timezone(timedelta(hours=7))
VENV_BIN = Path(sys.executable).parent


def office(*args):
    subprocess.run(["python3", str(BASE / "office.py"), *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def status(state, note):
    office("status", "--agen", "ORION", "--state", state, "--catatan", note)


def durasi(path):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                             capture_output=True, text=True, check=True).stdout
        return float(json.loads(out)["format"]["duration"])
    except Exception:
        return 0.0


def menit(d):
    m, s = divmod(int(round(d)), 60)
    j, m = divmod(m, 60)
    return f"{j}:{m:02d}:{s:02d}" if j else f"{m}:{s:02d}"


def slug(s):
    return (re.sub(r"[^a-zA-Z0-9]+", "-", s.lower()).strip("-") or "video")[:40]


def srt_time(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sumber")
    ap.add_argument("--judul", default="")
    ap.add_argument("--margin", default="0.3")
    ap.add_argument("--transkrip", action="store_true")
    a = ap.parse_args()

    judul = a.judul or "Video " + datetime.now(WIB).strftime("%d-%m %H:%M")
    folder = MEDIA / f"{datetime.now(WIB).strftime('%Y%m%d-%H%M')}-{slug(judul)}"
    folder.mkdir(parents=True, exist_ok=True)
    asli = folder / "asli.mp4"
    hasil = folder / "hasil.mp4"
    rel = folder.relative_to(DATA).as_posix()
    t0 = time.time()
    try:
        # 1) ambil video
        status("bekerja", f"Mengunduh video: {judul}")
        if re.match(r"https?://", a.sumber):
            r = subprocess.run([str(VENV_BIN / "gdown"), "--fuzzy", a.sumber, "-O", str(asli)], capture_output=True, text=True)
            if r.returncode != 0 or not asli.exists():
                raise RuntimeError("Gagal mengunduh dari Google Drive. Pastikan link dibagikan ke 'Siapa saja yang memiliki link'.\n" + r.stderr[-600:])
        else:
            src = Path(a.sumber)
            if not src.exists():
                raise RuntimeError(f"File tidak ditemukan: {src}")
            shutil.copy(src, asli)
        d0 = durasi(asli)

        # 2) potong bagian diam
        status("bekerja", f"Memotong bagian diam ({menit(d0)}): {judul}")
        r = subprocess.run([str(VENV_BIN / "auto-editor"), str(asli), "--margin", f"{a.margin}s", "--no-open", "-o", str(hasil)],
                           capture_output=True, text=True)
        if r.returncode != 0 or not hasil.exists():
            raise RuntimeError("auto-editor gagal:\n" + (r.stderr or r.stdout)[-800:])
        d1 = durasi(hasil)

        # 3) transkrip + subtitle (opsional, lama di VPS kecil)
        srt_note = ""
        if a.transkrip:
            status("bekerja", f"Membuat transkrip & subtitle: {judul}")
            from faster_whisper import WhisperModel
            model = WhisperModel("small", device="cpu", compute_type="int8")
            segs, _ = model.transcribe(str(hasil), language="id", vad_filter=True)
            lines, teks = [], []
            for i, s in enumerate(segs, 1):
                lines.append(f"{i}\n{srt_time(s.start)} --> {srt_time(s.end)}\n{s.text.strip()}\n")
                teks.append(f"[{menit(s.start)}] {s.text.strip()}")
            (folder / "subtitle.srt").write_text("\n".join(lines), encoding="utf-8")
            (folder / "transkrip.txt").write_text("\n".join(teks), encoding="utf-8")
            srt_note = (f"\nSubtitle: /{rel}/subtitle.srt\nTranskrip: /{rel}/transkrip.txt\n"
                        "Cek transkrip untuk kalimat yang diulang; minta ORION memotong bagian itu kalau perlu.")

        hemat = max(0.0, d0 - d1)
        isi = (f"Durasi asli {menit(d0)} -> hasil {menit(d1)} (bagian diam dibuang {menit(hemat)}).\n"
               f"Video hasil: /{rel}/hasil.mp4\nVideo asli: /{rel}/asli.mp4{srt_note}\n"
               f"Waktu proses {menit(time.time() - t0)}.")
        office("lapor", "--divisi", "2", "--judul", f"Video selesai diedit: {judul}", "--status", "butuh-owner", "--isi", isi)
        status("siaga", f"Selesai: {judul}")
        print(isi)
    except Exception as e:
        office("lapor", "--divisi", "2", "--judul", f"Edit video gagal: {judul}", "--status", "gagal", "--isi", str(e)[:1500])
        status("siaga", "Edit terakhir gagal, lihat laporan")
        print("GAGAL:", e, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
