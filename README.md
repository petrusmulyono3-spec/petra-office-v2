# Kantor Petra AI (Virtual Office)

Dashboard kantor untuk Owner (Petrus) dan Miky (Hermes), di office.petrusmulyono.tech.

- `server.py`: server web (Python 3 bawaan Ubuntu, tanpa instal paket tambahan)
- `static/index.html`: tampilan kantor (menu kiri, denah, pekerja, chat + mikrofon)
- `office.py`: alat untuk Miky (cek, balas, lapor, selesai, status, briefing)
- `MIKY.md`: panduan kerja untuk Miky
- `petra-office-v2.service`: supaya kantor menyala otomatis (systemd)
- `data/`: dibuat otomatis, berisi tugas, chat, laporan, dan status

Pengaturan ada di `/opt/petra-office-v2/.env`:

    OFFICE_PASSWORD=password-kantor-kamu
    OFFICE_PORT=8765
    OFFICE_HOST=127.0.0.1

Catatan: kantor ini tidak memakai token AI. Token hanya terpakai saat Miky mengecek dan
mengerjakan sesuatu. Kalau tidak ada pekerjaan baru, `office.py cek` langsung bilang "Tidak ada
pekerjaan baru" sehingga Miky bisa langsung berhenti.

Mikrofon memakai pengenal suara bawaan browser (Chrome/Edge) dan butuh alamat https.
