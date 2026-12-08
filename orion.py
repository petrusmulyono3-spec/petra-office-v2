#!/usr/bin/env python3
"""ORION - editor video panjang kantor Petra AI.

Alur:
  1. siapkan SUMBER --judul "..."   unduh video, transkrip, deteksi diam / salah ucap / perintah
                                     "Miky, hapus bagian ini", tulis rencana_awal.json, minta Miky
                                     menyempurnakan rencana (tugas baru di kantor)
  2. rencana FOLDER                  (dipanggil Miky) periksa rencana.json lalu kirim ke Owner untuk disetujui
  3. render FOLDER                   (otomatis setelah Owner menekan "Setujui") potong video sesuai rencana

Pakai python dari /opt/orion-venv. SUMBER: link Google Drive ("Siapa saja yang memiliki link") atau path file.
"""
import argparse
import difflib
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
SILENCE_DB = "-35dB"
SILENCE_MIN = 1.0      # detik diam minimal yang dibuang
MARGIN = 0.25          # sisa jeda di tiap sisi potongan


# ---------------- util ----------------
def office(*args):
    subprocess.run(["python3", str(BASE / "office.py"), *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def status(state, note):
    office("status", "--agen", "ORION", "--state", state, "--catatan", note)


def lapor(judul, st, isi, folder=None, jenis=None):
    args = ["lapor", "--divisi", "2", "--judul", judul, "--status", st, "--isi", isi]
    if folder:
        args += ["--folder", folder]
    if jenis:
        args += ["--jenis", jenis]
    office(*args)


def durasi(path):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                             capture_output=True, text=True, check=True).stdout
        return float(json.loads(out)["format"]["duration"])
    except Exception:
        return 0.0


def mmss(d):
    m, s = divmod(int(round(d)), 60)
    j, m = divmod(m, 60)
    return f"{j}:{m:02d}:{s:02d}" if j else f"{m}:{s:02d}"


def slug(s):
    return (re.sub(r"[^a-zA-Z0-9]+", "-", s.lower()).strip("-") or "video")[:40]


def norm(t):
    return re.sub(r"[^a-z0-9 ]+", " ", t.lower()).split()


def merge(iv):
    out = []
    for a, b in sorted((float(a), float(b)) for a, b in iv if b > a):
        if out and a <= out[-1][1] + 0.05:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def rel(folder):
    return "/" + Path(folder).relative_to(DATA).as_posix()


# ---------------- deteksi ----------------
def deteksi_diam(video):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-vn", "-af",
                        f"silencedetect=noise={SILENCE_DB}:d={SILENCE_MIN}", "-f", "null", "-"],
                       capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    total = durasi(video)
    if len(ends) < len(starts):
        ends.append(total)
    out = []
    for a, b in zip(starts, ends):
        a2, b2 = a + MARGIN, b - MARGIN
        if b2 - a2 >= 0.4:
            out.append([round(a2, 2), round(b2, 2)])
    return out


PERINTAH = re.compile(r"\b(miky|miki|mikki|mickey)?\s*(tolong\s+)?(hapus|potong|buang)\s+(bagian|yang)\s+(ini|tadi|itu)\b")


def deteksi_dari_transkrip(segs):
    """Perintah 'Miky, hapus bagian ini' dan kalimat yang diulang (salah ucap)."""
    hapus = []
    for i, s in enumerate(segs):
        if PERINTAH.search(" ".join(norm(s["t"]))):
            mulai = s["s"]
            if i > 0 and s["s"] - segs[i - 1]["e"] < 15:
                mulai = segs[i - 1]["s"]
            hapus.append({"mulai": round(mulai, 2), "selesai": round(s["e"], 2),
                          "alasan": "Perintah hapus dari Owner: \"" + s["t"].strip()[:80] + "\""})
    for i in range(len(segs) - 1):
        a = norm(segs[i]["t"])[:7]
        for j in (i + 1, i + 2):
            if j >= len(segs) or len(a) < 3:
                continue
            b = norm(segs[j]["t"])[:7]
            if segs[j]["s"] - segs[i]["e"] < 20 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.7:
                hapus.append({"mulai": round(segs[i]["s"], 2), "selesai": round(segs[j]["s"] - 0.05, 2),
                              "alasan": "Kalimat diulang (versi pertama dibuang): \"" + segs[i]["t"].strip()[:60] + "\""})
                break
    return hapus


def transkrip(video):
    from faster_whisper import WhisperModel
    model = WhisperModel("small", device="cpu", compute_type="int8")
    segs, _ = model.transcribe(str(video), language="id", vad_filter=True)
    return [{"s": round(s.start, 2), "e": round(s.end, 2), "t": s.text.strip()} for s in segs]


# ---------------- perintah ----------------
def cmd_siapkan(a):
    judul = a.judul or "Video " + datetime.now(WIB).strftime("%d-%m %H:%M")
    folder = MEDIA / f"{datetime.now(WIB).strftime('%Y%m%d-%H%M')}-{slug(judul)}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "info.json").write_text(json.dumps({"judul": judul, "sumber": a.sumber}, ensure_ascii=False), encoding="utf-8")
    asli = folder / "asli.mp4"
    t0 = time.time()
    try:
        status("bekerja", f"Mengunduh video: {judul}")
        if re.match(r"https?://", a.sumber):
            r = subprocess.run([str(VENV_BIN / "gdown"), "--fuzzy", a.sumber, "-O", str(asli)], capture_output=True, text=True)
            if r.returncode != 0 or not asli.exists():
                raise RuntimeError("Gagal mengunduh dari Google Drive. Pastikan link dibagikan ke 'Siapa saja yang memiliki link'.\n" + r.stderr[-600:])
        else:
            if not Path(a.sumber).exists():
                raise RuntimeError(f"File tidak ditemukan: {a.sumber}")
            shutil.copy(a.sumber, asli)
        total = durasi(asli)

        status("bekerja", f"Mencari bagian diam ({mmss(total)}): {judul}")
        diam = deteksi_diam(asli)

        segs = []
        if not a.tanpa_transkrip:
            status("bekerja", f"Membuat transkrip ({mmss(total)}), bisa lama: {judul}")
            segs = transkrip(asli)
        (folder / "transkrip.json").write_text(json.dumps(segs, ensure_ascii=False, indent=1), encoding="utf-8")
        (folder / "transkrip.txt").write_text("\n".join(f"[{s['s']:.1f}-{s['e']:.1f}] {s['t']}" for s in segs), encoding="utf-8")

        rencana = {"judul": judul, "durasi": round(total, 2), "diam": diam,
                   "hapus": deteksi_dari_transkrip(segs), "grafis": [], "efek": [], "shorts": []}
        (folder / "rencana_awal.json").write_text(json.dumps(rencana, ensure_ascii=False, indent=1), encoding="utf-8")
        shutil.copy(folder / "rencana_awal.json", folder / "rencana.json")

        if segs:
            office("tugas-baru", "--divisi", "2", "--prioritas", "tinggi", "--judul", f"Susun rencana edit: {judul}", "--isi",
                   f"Folder: {folder}\nBaca {folder}/transkrip.txt dan {folder}/rencana.json. Sempurnakan rencana.json sesuai "
                   f"panduan 'Rencana edit video' di MIKY.md (hapus, grafis, efek, shorts), lalu jalankan:\n"
                   f"/opt/orion-venv/bin/python {BASE}/orion.py rencana {folder}")
        else:
            cmd_rencana(argparse.Namespace(folder=str(folder)))
        status("siaga", f"Transkrip siap: {judul}")
        print(f"Siap: {rel(folder)} | durasi {mmss(total)} | {len(segs)} kalimat | {len(diam)} jeda diam | waktu {mmss(time.time()-t0)}")
    except Exception as e:
        lapor(f"Edit video gagal: {judul}", "gagal", str(e)[:1500])
        status("siaga", "Edit terakhir gagal, lihat laporan")
        print("GAGAL:", e, file=sys.stderr)
        sys.exit(1)


def potongan(r):
    return merge([(d[0], d[1]) for d in r.get("diam", [])] + [(h["mulai"], h["selesai"]) for h in r.get("hapus", [])])


def cmd_rencana(a):
    folder = Path(a.folder).resolve()
    r = json.loads((folder / "rencana.json").read_text(encoding="utf-8"))
    for k in ("diam", "hapus", "grafis", "efek", "shorts"):
        r.setdefault(k, [])
    (folder / "rencana.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    total = r.get("durasi") or durasi(folder / "asli.mp4")
    buang = sum(b - a for a, b in potongan(r))
    baris = [f"Durasi asli {mmss(total)} -> perkiraan hasil {mmss(total - buang)}.",
             f"Bagian diam dibuang: {len(r['diam'])} jeda.",
             f"Bagian lain yang dibuang ({len(r['hapus'])}):"]
    baris += [f"- {mmss(h['mulai'])}-{mmss(h['selesai'])}: {h.get('alasan','')}" for h in r["hapus"]] or ["- (tidak ada)"]
    if r["grafis"]:
        baris += [f"Motion graphics ({len(r['grafis'])}):"] + [f"- {mmss(g.get('waktu',0))}: {g.get('jenis','teks')} \"{g.get('teks','')}\"" for g in r["grafis"]]
    if r["efek"]:
        baris += [f"Efek suara ({len(r['efek'])}):"] + [f"- {mmss(e.get('waktu',0))}: {e.get('jenis','')}" for e in r["efek"]]
    if r["shorts"]:
        baris += [f"Calon Shorts ({len(r['shorts'])}):"] + [f"- {mmss(s.get('mulai',0))}-{mmss(s.get('selesai',0))}: {s.get('judul','')} | hook: {s.get('hook','')}" for s in r["shorts"]]
    if Path(folder / "transkrip.txt").stat().st_size if (folder / "transkrip.txt").exists() else 0:
        baris += ["", f"Transkrip: {rel(folder)}/transkrip.txt"]
    baris += ["Tekan 'Setujui & render' kalau rencana ini sudah benar."]
    lapor(f"Rencana edit siap ditinjau: {r.get('judul','video')}", "butuh-owner", "\n".join(baris), folder=folder.name, jenis="rencana")
    print("\n".join(baris))


def cmd_render(a):
    folder = Path(a.folder).resolve()
    lock = folder / "render.lock"
    if lock.exists() or (folder / "render.done").exists():
        return
    lock.write_text(str(time.time()))
    r = json.loads((folder / "rencana.json").read_text(encoding="utf-8"))
    judul = r.get("judul", folder.name)
    asli, hasil = folder / "asli.mp4", folder / "hasil.mp4"
    t0 = time.time()
    try:
        status("bekerja", f"Merender video: {judul}")
        total = durasi(asli)
        keep, pos = [], 0.0
        for a_, b_ in potongan(r):
            if a_ > pos:
                keep.append((pos, a_))
            pos = max(pos, b_)
        if pos < total:
            keep.append((pos, total))
        keep = [(a_, b_) for a_, b_ in keep if b_ - a_ > 0.15]
        expr = "+".join(f"between(t,{a_:.3f},{b_:.3f})" for a_, b_ in keep)
        script = folder / "filter.txt"
        script.write_text(f"[0:v]select='{expr}',setpts=N/FRAME_RATE/TB[v];[0:a]aselect='{expr}',asetpts=N/SR/TB[a]")
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(asli), "-filter_complex_script", str(script),
               "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
               "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(hasil)]
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode != 0 or not hasil.exists():
            raise RuntimeError("Render gagal:\n" + p.stderr[-800:])
        d1 = durasi(hasil)
        (folder / "render.done").write_text(datetime.now(WIB).isoformat())
        f = rel(folder)
        isi = (f"Durasi asli {mmss(total)} -> hasil {mmss(d1)} (dibuang {mmss(total - d1)}).\n"
               f"Video hasil: {f}/hasil.mp4\nTranskrip: {f}/transkrip.txt\nWaktu render {mmss(time.time() - t0)}.")
        lapor(f"Video selesai diedit: {judul}", "berhasil", isi, folder=folder.name, jenis="hasil")
        status("siaga", f"Selesai: {judul}")
    except Exception as e:
        lapor(f"Render gagal: {judul}", "gagal", str(e)[:1500], folder=folder.name)
        status("siaga", "Render terakhir gagal, lihat laporan")
        sys.exit(1)
    finally:
        lock.unlink(missing_ok=True)


def main():
    if len(sys.argv) > 1 and sys.argv[1] not in ("siapkan", "rencana", "render", "-h", "--help"):
        sys.argv.insert(1, "siapkan")   # kompatibel: orion.py LINK --judul ...
    ap = argparse.ArgumentParser(description="ORION editor video")
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("siapkan"); s.add_argument("sumber"); s.add_argument("--judul", default="")
    s.add_argument("--tanpa-transkrip", action="store_true"); s.add_argument("--transkrip", action="store_true", help=argparse.SUPPRESS)
    s.set_defaults(f=cmd_siapkan)
    r = sp.add_parser("rencana"); r.add_argument("folder"); r.set_defaults(f=cmd_rencana)
    d = sp.add_parser("render"); d.add_argument("folder"); d.set_defaults(f=cmd_render)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
