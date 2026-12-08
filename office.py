#!/usr/bin/env python3
"""Alat kantor untuk Miky (Hermes). Semua perintah membaca/menulis folder data/.

Contoh:
  python3 office.py cek                      # ringkasan: chat belum dibalas + tugas menunggu
  python3 office.py chat                     # tampilkan pesan Owner yang belum dibalas
  python3 office.py balas "Siap, saya kerjakan."
  python3 office.py tugas                    # daftar tugas menunggu
  python3 office.py lihat <id>               # isi lengkap satu tugas
  python3 office.py selesai <id> "catatan hasil"
  python3 office.py lapor --divisi 1 --judul "Template kopi siap" --status berhasil --isi "..."
  python3 office.py status --divisi 1 --state bekerja --catatan "Membuat template es buah"
  python3 office.py status --miky --state bekerja --catatan "Mengerjakan tugas Owner"
  python3 office.py status --agen ATLAS --state bekerja --catatan "Riset tren minggu ini"
  python3 office.py briefing "Fokus hari ini: ..."
  python3 office.py tim                      # daftar agen & statusnya
States: aktif | bekerja | siaga | menunggu | selesai | macet
"""
import argparse
import json
import os
import re
import secrets
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("OFFICE_DATA", BASE / "data"))
WIB = timezone(timedelta(hours=7))
STATES = ["aktif", "bekerja", "siaga", "menunggu", "selesai", "macet"]


def now():
    return datetime.now(WIB).isoformat(timespec="seconds")


def ensure():
    for d in ("inbox", "done", "reports"):
        (DATA / d).mkdir(parents=True, exist_ok=True)


def read_md(p: Path):
    t = p.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", t, re.S)
    meta, body = {}, t
    if m:
        body = m.group(2)
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    return meta, body.strip()


def write_md(p: Path, meta: dict, body: str):
    head = "\n".join(f"{k}: {str(v).replace(chr(10), ' ').strip()}" for k, v in meta.items())
    p.write_text(f"---\n{head}\n---\n{body.strip()}\n", encoding="utf-8")


def slug(s):
    return (re.sub(r"[^a-zA-Z0-9]+", "-", s.lower()).strip("-") or "laporan")[:40]


def log(text, kind="info"):
    item = {"at": now(), "who": "Miky", "kind": kind, "text": text}
    with (DATA / "activity.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")


def load_status():
    try:
        return json.loads((DATA / "status.json").read_text(encoding="utf-8"))
    except Exception:
        return {"miky": {}, "divisi": {}}


def save_status(st):
    p = DATA / "status.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def chat_all():
    p = DATA / "chat.jsonl"
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except Exception:
            pass
    return out


def unanswered():
    msgs = chat_all()
    last_miky = max((i for i, m in enumerate(msgs) if m.get("from") == "Miky"), default=-1)
    return [m for m in msgs[last_miky + 1:] if m.get("from") == "Owner"]


def inbox():
    files = sorted((DATA / "inbox").glob("*.md"))
    items = []
    for f in files:
        meta, body = read_md(f)
        items.append((f.stem, meta, body))
    order = {"tinggi": 0, "normal": 1, "rendah": 2}
    items.sort(key=lambda x: (order.get(x[1].get("prioritas", "normal"), 1), x[0]))
    return items


def cmd_cek(a):
    u = unanswered()
    t = inbox()
    st = load_status()
    st["last_check"] = now()
    save_status(st)
    print(f"== Chat Owner belum dibalas: {len(u)}")
    for m in u:
        print(f"[{m.get('at','')}] ({m.get('via','ketik')}) {m.get('text','')}")
    print(f"\n== Tugas menunggu: {len(t)}")
    for tid, meta, _ in t:
        print(f"- {tid} | divisi {meta.get('divisi','0')} | {meta.get('prioritas','normal')} | {meta.get('title','')}")
    if not u and not t:
        print("\nTidak ada pekerjaan baru. Tidak perlu melakukan apa-apa.")


def cmd_ada(a):
    """Keluar dengan kode 0 kalau ada pekerjaan, 1 kalau tidak. Tanpa output, tanpa AI."""
    sys.exit(0 if (unanswered() or inbox()) else 1)


def cmd_chat(a):
    u = unanswered()
    if not u:
        print("Tidak ada pesan baru dari Owner.")
    for m in u:
        print(f"[{m.get('at','')}] Owner ({m.get('via','ketik')}): {m.get('text','')}")


def cmd_balas(a):
    text = " ".join(a.teks).strip()
    if not text:
        sys.exit("Teks balasan kosong.")
    msg = {"id": secrets.token_hex(6), "from": "Miky", "text": text, "via": "ketik", "at": now()}
    with (DATA / "chat.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(msg, ensure_ascii=False) + "\n")
    log("Membalas chat Owner", "chat")
    print("Balasan terkirim ke kantor.")


def cmd_tugas(a):
    t = inbox()
    if not t:
        print("Tidak ada tugas menunggu.")
    for tid, meta, body in t:
        print(f"- {tid}\n  judul: {meta.get('title','')}\n  divisi: {meta.get('divisi','0')}  prioritas: {meta.get('prioritas','normal')}\n  detail: {body[:300]}")


def find_task(tid):
    p = DATA / "inbox" / f"{tid}.md"
    if not p.exists():
        sys.exit(f"Tugas {tid} tidak ada di inbox.")
    return p


def cmd_lihat(a):
    meta, body = read_md(find_task(a.id))
    for k, v in meta.items():
        print(f"{k}: {v}")
    print("\n" + body)


def cmd_selesai(a):
    p = find_task(a.id)
    meta, body = read_md(p)
    meta["selesai"] = now()
    note = " ".join(a.catatan).strip()
    if note:
        body = body + "\n\n--- Hasil dari Miky ---\n" + note
    write_md(DATA / "done" / p.name, meta, body)
    p.unlink()
    log(f"Menyelesaikan tugas: {meta.get('title', a.id)}", "selesai")
    print(f"Tugas {a.id} ditandai selesai.")


def cmd_lapor(a):
    isi = a.isi
    if a.file:
        isi = Path(a.file).read_text(encoding="utf-8")
    if not isi:
        isi = sys.stdin.read() if not sys.stdin.isatty() else ""
    name = f"{datetime.now(WIB).strftime('%Y%m%d-%H%M%S')}-{slug(a.judul)}"
    meta = {"title": a.judul, "divisi": a.divisi, "status": a.status, "dibuat": now(), "dari": "Miky"}
    if a.folder:
        meta["folder"] = a.folder
    if a.jenis:
        meta["jenis"] = a.jenis
    write_md(DATA / "reports" / f"{name}.md", meta, isi or "(tanpa isi)")
    log(f"Mengirim laporan: {a.judul}", "laporan")
    print(f"Laporan tersimpan: {name}")


def cmd_status(a):
    st = load_status()
    entry = {"state": a.state, "note": a.catatan or "", "updated_at": now()}
    if a.miky:
        st["miky"] = entry
        who = "Miky"
    elif a.agen:
        st.setdefault("agen", {})[a.agen.upper()] = entry
        who = a.agen.upper()
    else:
        st.setdefault("divisi", {})[str(a.divisi)] = entry
        who = f"Divisi {a.divisi}"
    save_status(st)
    log(f"Status {who}: {a.state}" + (f" — {a.catatan}" if a.catatan else ""), "status")
    print("Status diperbarui.")


def cmd_siaga_kalau_lupa(a):
    st = load_status()
    if (st.get("miky", {}).get("state") or "").lower() == "bekerja":
        st["miky"] = {"state": "siaga", "note": "Menunggu tugas dari Owner", "updated_at": now()}
        save_status(st)


DIVISI2 = [{'name': 'ATLAS', 'role': 'Riset Tren & Analitik Performa', 'divisi': '2'}, {'name': 'CLAUDE', 'role': 'Naskah, Narasi & Paket Konten', 'divisi': '2'}, {'name': 'EMERALD', 'role': 'Motion Graphics & Produksi Shorts', 'divisi': '2'}, {'name': 'ORION', 'role': 'Editor Video Panjang (potong diam, transkrip, subtitle)', 'divisi': '2'}, {'name': 'IRIS', 'role': 'Thumbnail, Branding & Quality Control', 'divisi': '2'}, {'name': 'RENO', 'role': 'SEO, Penjadwalan & Publikasi', 'divisi': '2'}]


def cmd_tim_divisi2(a):
    """Mengganti agen Divisi 2 dengan tim kreator standar; agen divisi lain tidak diubah."""
    p = DATA / "team.json"
    try:
        team = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        team = []
    team = [t for t in team if str(t.get("divisi")) != "2"] + DIVISI2
    p.write_text(json.dumps(team, ensure_ascii=False, indent=2), encoding="utf-8")
    log("Tim Divisi 2 diperbarui menjadi 7 agen", "status")
    print("Divisi 2 sekarang: " + ", ".join(t["name"] for t in DIVISI2))


def cmd_tugas_baru(a):
    name = f"{datetime.now(WIB).strftime('%Y%m%d-%H%M%S')}-{slug(a.judul)}"
    write_md(DATA / "inbox" / f"{name}.md", {"title": a.judul, "divisi": a.divisi, "prioritas": a.prioritas,
             "dibuat": now(), "dari": "ORION"}, a.isi or "(tanpa detail)")
    log(f"Membuat tugas: {a.judul}", "tugas")
    print(name)


def cmd_tim(a):
    try:
        team = json.loads((DATA / "team.json").read_text(encoding="utf-8"))
    except Exception:
        team = []
    st = load_status()
    for t in team:
        e = st.get("agen", {}).get(t["name"], {})
        print(f"- {t['name']:6} divisi {t['divisi']} | {t['role']} | {e.get('state','idle')} {e.get('note','')}")


def cmd_briefing(a):
    text = " ".join(a.teks).strip()
    st = load_status()
    st["briefing"] = {"text": text, "updated_at": now()}
    save_status(st)
    log("Memperbarui briefing harian", "briefing")
    print("Briefing diperbarui.")


def main():
    ensure()
    ap = argparse.ArgumentParser(description="Alat kantor Petra AI untuk Miky")
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("cek").set_defaults(f=cmd_cek)
    sp.add_parser("chat").set_defaults(f=cmd_chat)
    sp.add_parser("ada").set_defaults(f=cmd_ada)
    b = sp.add_parser("balas"); b.add_argument("teks", nargs="+"); b.set_defaults(f=cmd_balas)
    sp.add_parser("tugas").set_defaults(f=cmd_tugas)
    l = sp.add_parser("lihat"); l.add_argument("id"); l.set_defaults(f=cmd_lihat)
    s = sp.add_parser("selesai"); s.add_argument("id"); s.add_argument("catatan", nargs="*"); s.set_defaults(f=cmd_selesai)
    r = sp.add_parser("lapor")
    r.add_argument("--divisi", default="0", choices=["0", "1", "2", "3", "4"])
    r.add_argument("--judul", required=True)
    r.add_argument("--status", default="info", choices=["info", "berhasil", "gagal", "butuh-owner"])
    r.add_argument("--isi", default="")
    r.add_argument("--file")
    r.add_argument("--folder", default="")
    r.add_argument("--jenis", default="")
    r.set_defaults(f=cmd_lapor)
    st = sp.add_parser("status")
    g = st.add_mutually_exclusive_group(required=True)
    g.add_argument("--miky", action="store_true")
    g.add_argument("--divisi", choices=["1", "2", "3", "4"])
    g.add_argument("--agen", help="nama agen, mis. ATLAS")
    st.add_argument("--state", required=True, choices=STATES)
    st.add_argument("--catatan", default="")
    st.set_defaults(f=cmd_status)
    sp.add_parser("tim").set_defaults(f=cmd_tim)
    tb = sp.add_parser("tugas-baru"); tb.add_argument("--judul", required=True); tb.add_argument("--isi", default="")
    tb.add_argument("--divisi", default="0", choices=["0", "1", "2", "3", "4"]); tb.add_argument("--prioritas", default="normal", choices=["rendah", "normal", "tinggi"])
    tb.set_defaults(f=cmd_tugas_baru)
    sp.add_parser("tim-divisi2").set_defaults(f=cmd_tim_divisi2)
    sp.add_parser("siaga-kalau-lupa").set_defaults(f=cmd_siaga_kalau_lupa)
    bf = sp.add_parser("briefing"); bf.add_argument("teks", nargs="+"); bf.set_defaults(f=cmd_briefing)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
