# SMS Telegram Sender — Project 2 (AugesTel IPRN + BARQ SMS)

Bot worker Python terpisah untuk Railway Project 2 yang mendukung **AugesTel (`augestel.com`)** dan **BARQ SMS (`api.barqsms.org`)** sekaligus dengan timer polling independen per API key, memakai tampilan v9 yang identik dengan Project 1.

## Fitur Utama
- **AugesTel IPRN API (`AUGESTEL_API_KEY`):**
  - Endpoint `GET https://augestel.com/api/v1/iprn/messages` dengan `Authorization: Bearer <API_KEY>`.
  - Timer cooldown independen minimal **15 detik per key** (aman dari batas ketat 5 req/menit) + otomatis mematuhi `X-RateLimit-Remaining`, `X-RateLimit-Reset`, dan `Retry-After`.
  - Mendukung multi API key dipisah koma, filter `AUGESTEL_TYPE=all|a2p|p2p`, dan filter `status=delivered`.
- **BARQ SMS Agent API (`BARQSMS_API_KEY`):**
  - Endpoint `GET https://api.barqsms.org/agent-api/v1/sms` dengan `Authorization: Bearer <API_KEY>`.
  - Timer independen **10 detik per key** (batas 40 req/menit) dan penyimpanan cursor `after`/`next_after` otomatis di SQLite (`bot_state`) agar hanya menarik SMS baru.
  - Mendukung multi API key dipisah koma.
- **Fleksibel:** Isi kedua key untuk menggabungkan AugesTel + BARQ SMS di Project 2, atau isi salah satu saja jika ingin memisahkannya lagi.
- **UI & Fitur v9 Lengkap:**
  - Kartu OTP 1 baris tanpa bendera: `#WA 2266-𝐌𝐌𝐊𝟵𝟵-7918 #BF` + tombol biru copy OTP & hijau `GET NUMBER`.
  - Laporan `/live` (Owner Only) bertabel 3 kolom (`#ISO | Negara | Total`), judul rata tengah, accordion `DAFTAR PREFIX`, tanpa tombol refresh.
  - Auto-kirim laporan ke semua grup 4x sehari (`06:00, 12:00, 18:00, 23:59 WIB`) + Soft Refresh (0 detik downtime).

## Cara Deploy di Railway (Project 2)
1. Upload isi ZIP ini ke repository GitHub baru khusus Project 2, lalu hubungkan ke Project baru di Railway.
2. Di Railway → tab **Variables**, isi minimal:
   - `TELEGRAM_BOT_TOKEN` — **WAJIB pakai token bot BARU dari @BotFather** (jangan sama dengan Project 1).
   - `TELEGRAM_CHAT_ID` — 1 atau banyak ID grup dipisah koma (`-100grup1,-100grup2`).
   - `OWNER_ID` — Telegram User ID kamu untuk `/live`.
   - `AUGESTEL_API_KEY` dan/atau `BARQSMS_API_KEY` (bisa banyak key dipisah koma).
   - `SKIP_INITIAL_BACKLOG=true` dan `DB_PATH=/data/seen.sqlite3`.
3. Pasang **Railway Volume** dengan Mount Path `/data` agar cursor BARQ SMS, anti-duplikat, dan statistik `/live` aman saat restart.
4. Klik **Deploy** dan masukkan bot baru ke grup tujuan.
