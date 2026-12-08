#!/usr/bin/env python3
"""Kantor AI Petra AI — server kecil tanpa dependensi (Python 3.10+).

Data disimpan sebagai file biasa di folder data/ supaya Miky (Hermes)
bisa membaca & menulisnya langsung, tanpa API key atau database.

  data/inbox/    tugas dari Owner yang belum dikerjakan (*.md)
  data/done/     tugas yang sudah diselesaikan Miky (*.md)
  data/reports/  laporan dari Miky (*.md)
  data/status.json  status Miky & tiap divisi

Jalankan:  OFFICE_PASSWORD=rahasia python3 server.py
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from datetime import datetime, timezone, timedelta
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("OFFICE_DATA", BASE / "data"))
STATIC = BASE / "static"
HOST = os.environ.get("OFFICE_HOST", "127.0.0.1")
PORT = int(os.environ.get("OFFICE_PORT", "8765"))
PASSWORD = os.environ.get("OFFICE_PASSWORD", "")
SECRET = (os.environ.get("OFFICE_SECRET") or hashlib.sha256(("petra" + PASSWORD).encode()).hexdigest()).encode()
WIB = timezone(timedelta(hours=7))
SESSION_DAYS = 30

DIVISI = {
    "0": "Miky (Direktur Operasional)",
    "1": "Divisi 1 · Produk Digital",
    "2": "Divisi 2 · Media",
    "3": "Divisi 3 · Affiliate",
    "4": "Divisi 4 · Game",
}


# Tim agen. Bisa diubah di data/team.json (nama, peran, divisi 0-4).
DEFAULT_TEAM = [
    {"name": "NOVA", "role": "Operations & Reporting", "divisi": "0"},
    {"name": "AXEL", "role": "Agen Produk Digital", "divisi": "1"},
    {"name": "VERA", "role": "Agen Produk Digital", "divisi": "1"},
    {"name": "NEXA", "role": "Agen Produk Digital", "divisi": "1"},
    {"name": "ARKA", "role": "Agen Produk Digital", "divisi": "1"},
    {"name": "ATLAS", "role": "Riset Tren & Analitik Performa", "divisi": "2"},
    {"name": "CLAUDE", "role": "Naskah, Narasi & Paket Konten", "divisi": "2"},
    {"name": "EMERALD", "role": "Motion Graphics & Produksi Shorts", "divisi": "2"},
    {"name": "ORION", "role": "Editor Video Panjang (potong diam, transkrip, subtitle)", "divisi": "2"},
    {"name": "IRIS", "role": "Thumbnail, Branding & Quality Control", "divisi": "2"},
    {"name": "RENO", "role": "SEO, Penjadwalan & Publikasi", "divisi": "2"},
]


def load_team():
    try:
        return json.loads((DATA / "team.json").read_text(encoding="utf-8"))
    except Exception:
        return DEFAULT_TEAM


def ensure_dirs():
    for d in ("inbox", "done", "reports"):
        (DATA / d).mkdir(parents=True, exist_ok=True)
    tm = DATA / "team.json"
    if not tm.exists():
        tm.write_text(json.dumps(DEFAULT_TEAM, ensure_ascii=False, indent=2), encoding="utf-8")
    st = DATA / "status.json"
    if not st.exists():
        st.write_text(json.dumps(default_status(), ensure_ascii=False, indent=2), encoding="utf-8")


def default_status():
    now = datetime.now(WIB).isoformat(timespec="seconds")
    return {
        "miky": {"state": "siaga", "note": "Menunggu tugas dari Owner", "updated_at": now},
        "divisi": {
            "1": {"state": "aktif", "note": "Template siap jual (F&B)", "updated_at": now},
            "2": {"state": "menunggu", "note": "Menunggu Divisi 1 selesai", "updated_at": now},
            "3": {"state": "menunggu", "note": "Menunggu giliran", "updated_at": now},
            "4": {"state": "menunggu", "note": "Menunggu giliran", "updated_at": now},
        },
    }


# ---------- file markdown dengan frontmatter sederhana ----------
FM = re.compile(r"^---\n(.*?)\n---\n?(.*)$", re.S)


def read_md(path: Path):
    text = path.read_text(encoding="utf-8", errors="replace")
    meta, body = {}, text
    m = FM.match(text)
    if m:
        body = m.group(2)
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    meta.setdefault("title", path.stem)
    meta["id"] = path.stem
    meta["body"] = body.strip()
    meta["mtime"] = path.stat().st_mtime
    return meta


def write_md(path: Path, meta: dict, body: str):
    clean = {k: str(v).replace("\n", " ").strip() for k, v in meta.items()}
    head = "\n".join(f"{k}: {v}" for k, v in clean.items())
    path.write_text(f"---\n{head}\n---\n{body.strip()}\n", encoding="utf-8")


def slugify(s: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s.lower()).strip("-")
    return (s or "tugas")[:40]


def list_md(folder: str, limit=50):
    p = DATA / folder
    files = sorted(p.glob("*.md"), key=lambda f: f.stat().st_mtime, reverse=True)[:limit]
    out = []
    for f in files:
        try:
            out.append(read_md(f))
        except Exception:
            continue
    return out


def log_activity(who: str, text: str, kind: str = "info"):
    item = {"at": datetime.now(WIB).isoformat(timespec="seconds"), "who": who, "kind": kind, "text": text}
    with (DATA / "activity.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")


def load_activity(limit=100):
    p = DATA / "activity.jsonl"
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]:
        try:
            out.append(json.loads(line))
        except Exception:
            continue
    return list(reversed(out))


def load_chat(limit=80):
    p = DATA / "chat.jsonl"
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]:
        try:
            out.append(json.loads(line))
        except Exception:
            continue
    return out


def append_chat(sender: str, text: str, via: str = "ketik"):
    msg = {"id": secrets.token_hex(6), "from": sender, "text": text,
           "via": via, "at": datetime.now(WIB).isoformat(timespec="seconds")}
    with (DATA / "chat.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(msg, ensure_ascii=False) + "\n")
    return msg


def set_miky(state, note):
    try:
        st = load_status()
        st["miky"] = {"state": state, "note": note, "updated_at": datetime.now(WIB).isoformat(timespec="seconds")}
        tmp = DATA / "status.tmp"
        tmp.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(DATA / "status.json")
    except Exception:
        pass


def load_status():
    try:
        return json.loads((DATA / "status.json").read_text(encoding="utf-8"))
    except Exception:
        return default_status()


# ---------- login berbasis cookie ----------
def make_token():
    exp = int(time.time()) + SESSION_DAYS * 86400
    nonce = secrets.token_hex(8)
    msg = f"{exp}.{nonce}"
    sig = hmac.new(SECRET, msg.encode(), hashlib.sha256).hexdigest()
    return f"{msg}.{sig}"


def valid_token(tok: str) -> bool:
    try:
        exp, nonce, sig = tok.split(".")
        good = hmac.new(SECRET, f"{exp}.{nonce}".encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(sig, good) and int(exp) > time.time()
    except Exception:
        return False


LOGIN_HTML = """<!doctype html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Masuk · Kantor Petra AI</title><link rel="icon" href="/favicon.ico">
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0f1420;color:#e8ecf4;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
form{background:#171e2e;border:1px solid #2a3348;padding:32px;border-radius:16px;width:min(340px,90vw)}
h1{font-size:20px;margin:0 0 4px}p{color:#8b95ab;margin:0 0 20px;font-size:14px}
input{width:100%;box-sizing:border-box;padding:12px;border-radius:10px;border:1px solid #2a3348;background:#0f1420;color:#e8ecf4;font-size:15px;margin-bottom:12px}
button{width:100%;padding:12px;border:0;border-radius:10px;background:#4f8cff;color:#fff;font-size:15px;font-weight:600;cursor:pointer}
.err{color:#ff7a7a;font-size:13px;margin-bottom:12px}</style></head><body>
<form method="post" action="/login"><h1>Kantor Petra AI</h1><p>Masukkan password Owner</p>{err}
<input type="password" name="password" placeholder="Password" autofocus required>
<button type="submit">Masuk</button></form></body></html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "PetraOffice/1.0"

    def log_message(self, fmt, *args):  # log ringkas
        print("[%s] %s" % (datetime.now(WIB).strftime("%H:%M:%S"), fmt % args))

    # --- util ---
    def send(self, code, body, ctype="application/json; charset=utf-8", headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, f: Path):
        size = f.stat().st_size
        ctype = {".mp4": "video/mp4", ".srt": "text/plain; charset=utf-8", ".txt": "text/plain; charset=utf-8",
                 ".mp3": "audio/mpeg", ".png": "image/png", ".jpg": "image/jpeg"}.get(f.suffix.lower(), "application/octet-stream")
        start, end = 0, size - 1
        rng = self.headers.get("Range", "")
        m = re.match(r"bytes=(\d*)-(\d*)", rng)
        if m and size:
            if m.group(1):
                start = int(m.group(1))
                end = int(m.group(2)) if m.group(2) else size - 1
            elif m.group(2):
                start = max(0, size - int(m.group(2)))
            end = min(end, size - 1)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if "unduh" in self.path:
            self.send_header("Content-Disposition", f'attachment; filename="{f.parent.name}-{f.name}"')
        self.end_headers()
        with f.open("rb") as fh:
            fh.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = fh.read(min(1024 * 1024, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return
                left -= len(chunk)

    def authed(self):
        if not PASSWORD:
            return True
        c = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        return "petra_session" in c and valid_token(c["petra_session"].value)

    def body(self):
        n = min(int(self.headers.get("Content-Length") or 0), 200_000)
        return self.rfile.read(n).decode("utf-8", errors="replace")

    # --- routes ---
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/health":
            return self.send(200, {"ok": True})
        if path in ("/favicon.ico", "/icon-256.png"):
            f = STATIC / path.lstrip("/")
            ctype = "image/x-icon" if path.endswith(".ico") else "image/png"
            return self.send(200, f.read_bytes(), ctype, {"Cache-Control": "public, max-age=86400"})
        if path == "/login":
            return self.send(200, LOGIN_HTML.replace("{err}", ""), "text/html; charset=utf-8")
        if path == "/logout":
            return self.send(302, "", headers={"Location": "/login",
                             "Set-Cookie": "petra_session=; Path=/; Max-Age=0"})
        if not self.authed():
            if path.startswith("/api/"):
                return self.send(401, {"error": "login"})
            return self.send(302, "", headers={"Location": "/login"})
        if path in ("/", "/index.html"):
            return self.send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/api/state":
            return self.send(200, {
                "now": datetime.now(WIB).isoformat(timespec="seconds"),
                "divisi": DIVISI,
                "status": load_status(),
                "inbox": list_md("inbox"),
                "done": list_md("done", 30),
                "reports": list_md("reports", 30),
                "chat": load_chat(),
                "activity": load_activity(),
                "team": load_team(),
            })
        if path.startswith("/media/"):
            f = (DATA / path.lstrip("/")).resolve()
            if not str(f).startswith(str((DATA / "media").resolve()) + "/") or not f.is_file():
                return self.send(404, {"error": "file tidak ditemukan"})
            return self.send_file(f)
        if path == "/download/shortcut":
            host = self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or "office.petrusmulyono.tech"
            proto = self.headers.get("X-Forwarded-Proto") or ("https" if "petrusmulyono" in host else "http")
            body = f"[InternetShortcut]\r\nURL={proto}://{host}/\r\nIconFile={proto}://{host}/favicon.ico\r\nIconIndex=0\r\n"
            return self.send(200, body, "application/octet-stream", {
                "Content-Disposition": 'attachment; filename="Kantor Petra AI.url"'})
        return self.send(404, {"error": "tidak ditemukan"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path == "/login":
            pw = parse_qs(self.body()).get("password", [""])[0]
            if PASSWORD and hmac.compare_digest(pw, PASSWORD):
                secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
                return self.send(302, "", headers={
                    "Location": "/",
                    "Set-Cookie": f"petra_session={make_token()}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_DAYS*86400}{secure}"})
            time.sleep(1)
            return self.send(401, LOGIN_HTML.replace("{err}", '<div class="err">Password salah</div>'),
                             "text/html; charset=utf-8")
        if not self.authed():
            return self.send(401, {"error": "login"})
        if path == "/api/tasks":
            try:
                data = json.loads(self.body() or "{}")
            except json.JSONDecodeError:
                return self.send(400, {"error": "JSON tidak valid"})
            title = str(data.get("title", "")).strip()[:200]
            detail = str(data.get("detail", "")).strip()[:5000]
            div = str(data.get("divisi", "0"))
            prio = data.get("prioritas", "normal")
            if not title:
                return self.send(400, {"error": "Judul tugas wajib diisi"})
            if div not in DIVISI:
                div = "0"
            if prio not in ("rendah", "normal", "tinggi"):
                prio = "normal"
            now = datetime.now(WIB)
            name = f"{now.strftime('%Y%m%d-%H%M%S')}-{slugify(title)}"
            write_md(DATA / "inbox" / f"{name}.md", {
                "title": title, "divisi": div, "prioritas": prio,
                "dibuat": now.isoformat(timespec="seconds"), "dari": "Owner",
            }, detail or "(tanpa detail)")
            log_activity("Owner", f"Memberi tugas: {title}", "tugas")
            set_miky("bekerja", f"Menerima tugas baru: {title[:60]}")
            return self.send(201, {"ok": True, "id": name})
        m = re.fullmatch(r"/api/media/([\w\-]+)/setujui", path)
        if m:
            folder = DATA / "media" / m.group(1)
            if not (folder / "rencana.json").exists():
                return self.send(404, {"error": "rencana tidak ditemukan"})
            (folder / "disetujui").write_text(datetime.now(WIB).isoformat(timespec="seconds"))
            log_activity("Owner", f"Menyetujui rencana edit: {m.group(1)}", "tinjau")
            return self.send(200, {"ok": True})
        m = re.fullmatch(r"/api/reports/([\w\-]+)/ack", path)
        if m:
            f = DATA / "reports" / f"{m.group(1)}.md"
            if not f.exists():
                return self.send(404, {"error": "laporan tidak ada"})
            meta = read_md(f)
            body = meta.pop("body")
            for k in ("id", "mtime"):
                meta.pop(k, None)
            meta["ditinjau"] = datetime.now(WIB).isoformat(timespec="seconds")
            write_md(f, meta, body)
            log_activity("Owner", f"Meninjau laporan: {meta.get('title','')}", "tinjau")
            return self.send(200, {"ok": True})
        if path == "/api/chat":
            try:
                data = json.loads(self.body() or "{}")
            except json.JSONDecodeError:
                return self.send(400, {"error": "JSON tidak valid"})
            text = str(data.get("text", "")).strip()[:4000]
            via = "suara" if data.get("via") == "suara" else "ketik"
            if not text:
                return self.send(400, {"error": "Pesan kosong"})
            log_activity("Owner", "Mengirim pesan ke Miky" + (" (suara)" if via == "suara" else ""), "chat")
            set_miky("bekerja", "Membaca pesan dari Owner")
            return self.send(201, append_chat("Owner", text, via))
        m = re.fullmatch(r"/api/tasks/([\w\-]+)/cancel", path)
        if m:
            f = DATA / "inbox" / f"{m.group(1)}.md"
            if f.exists():
                title = read_md(f).get("title", "")
                f.unlink()
                log_activity("Owner", f"Membatalkan tugas: {title}", "batal")
                return self.send(200, {"ok": True})
            return self.send(404, {"error": "tugas tidak ada"})
        return self.send(404, {"error": "tidak ditemukan"})


def main():
    ensure_dirs()
    if not PASSWORD:
        print("PERINGATAN: OFFICE_PASSWORD kosong — kantor terbuka tanpa login!")
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Kantor Petra AI berjalan di http://{HOST}:{PORT}  (data: {DATA})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
