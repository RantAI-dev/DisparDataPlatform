# deploy/ — paket deploy portal

Versi ringkas untuk tim server: [`PANDUAN-SINGKAT.md`](PANDUAN-SINGKAT.md).

Paket untuk server Kominfo (SPEC §9). Paket ini netral: **container** (`compose.yaml`) atau
**bare metal**. Untuk pengembangan lokal pakai `../compose.dev.yaml`, bukan isi folder ini.

Portal terdiri atas dua repo: backend (repo ini) dan frontend (`front-end-data-statistik`, dengan
`Dockerfile` di akarnya). Panduan ini mencakup keduanya.

| Berkas | Isi |
|---|---|
| `backend.Dockerfile` | Laravel di php-fpm 8.2 + nginx dalam satu container, Oracle Instant Client 19 (basic) + oci8, port 8080, non-root |
| `backend/` | konfigurasi nginx, php-fpm, php.ini, dan entrypoint image backend |
| `Dockerfile` di repo frontend | Nuxt hasil `nuxt build`, Node 22, `node .output/server/index.mjs`, port 3000, non-root |
| `compose.yaml` | contoh: `backend`, `scheduler`, `frontend`. **Tanpa Oracle** (milik server klien) |
| `compose.oracle-uji.yaml` | tambahan opsional: Oracle XE untuk uji coba/staging selagi Oracle klien belum ada |
| `backend.env.example`, `frontend.env.example` | env berisi placeholder saja; salinan terisi tidak pernah di-commit |

```
Browser → (reverse proxy/LB klien) → frontend :3000 → backend :8080 → Data API (dispar-api.epemdi.ai.id)
                                                                     └→ Oracle 19c (server klien)
```

## Prasyarat

- **Oracle 19c**: satu user/skema khusus portal, dengan
  `grant create session, create table, create sequence, create trigger to <user>;` dan kuota di
  tablespace-nya (`alter user <user> quota unlimited on <tablespace>;`). Tabel milik app saja
  (SPEC §6): log, snapshot, token, cache. CI menguji migrasi di Oracle XE 18 dan XE 21 serta dump
  SQL di XE 18; 19c adalah target produksi dan belum diuji otomatis.
- **Egress server** ke `https://dispar-api.epemdi.ai.id` (port 443). Token layanan Data API
  diserahkan langsung oleh pemilik, tidak pernah lewat repo.
- **Egress browser pengunjung** ke `services.arcgisonline.com` untuk peta dasar. Bila diblokir,
  peta otomatis memakai tile OpenStreetMap (K-9, `useBasemap.ts`).
- Container: Docker Engine + Compose v2. Bare metal: lihat bagian di bawah.
- Image backend dibangun dari akar repo ini (konteks build), bukan dari `deploy/`. Image frontend
  dibangun dari akar repo `front-end-data-statistik`.

## Pertama kali (container)

Perintah dijalankan dari `deploy/` repo ini. Semua `docker compose run` memakai image backend; boot
Laravel membuka koneksi Oracle (store cache), jadi **isi `DB_*` dulu** dan pastikan Oracle
terjangkau sebelum langkah 3. Oracle di host lain cukup diisi alamatnya di `DB_HOST`; Oracle di host
yang sama (di luar Docker) dijangkau lewat `host.docker.internal` dengan menambahkan
`extra_hosts: ["host.docker.internal:host-gateway"]` ke service `backend` dan `scheduler`. Belum
punya Oracle untuk mencoba? Lihat [Uji coba tanpa Oracle server](#uji-coba-tanpa-oracle-server).

Nama project compose adalah `dispar-portal-prod`. Untuk salinan kedua di host yang sama (mis.
staging), pakai nama lain lewat `COMPOSE_PROJECT_NAME=<nama>` di `deploy/.env` (di-ignore git) atau
`docker compose -p <nama>`, ditambah port berbeda (`BACKEND_PORT`, `FRONTEND_PORT`).

1. Isi env:
   ```bash
   cp backend.env.example backend.env
   cp frontend.env.example frontend.env
   chmod 600 backend.env frontend.env
   ```
   Isi semua nilai `<...>` di `backend.env` kecuali `APP_KEY`.
2. Bangun image:
   ```bash
   docker compose build                                              # backend (dan scheduler)
   docker build -t dispar-portal-frontend:latest <checkout front-end-data-statistik>
   ```
3. Kunci aplikasi: `docker compose run --rm backend php artisan key:generate --show`, salin
   keluarannya (`base64:...`) ke `APP_KEY` di `backend.env`.
4. Skema: `docker compose run --rm backend php artisan migrate --force`
   (atau dump SQL, lihat di bawah).
5. Akun layanan:
   `docker compose run --rm backend php artisan db:seed --force --class='App\Shared\Auth\ServiceAccountSeeder'`
6. Token (masing-masing dicetak **sekali**; baris pertama keluaran adalah tokennya):
   ```bash
   docker compose run --rm backend php artisan portal:token frontend read   # → NUXT_FRONTEND_TOKEN di frontend.env
   docker compose run --rm backend php artisan portal:token admin admin     # → simpan untuk operator (rute sistem/*)
   ```
   Token berbentuk `<id>|<rahasia>`. Karena memuat `|`, isi ke `frontend.env` dengan editor teks,
   bukan `sed 's|…|…|'`. Simpan token admin di pengelola sandi operator, bukan di server.
7. Jalankan: `docker compose up -d`. `frontend` dan `scheduler` menunggu `backend` sehat.
8. Cek kesehatan:
   ```bash
   curl -fsS http://127.0.0.1:8000/api/v1/sistem/kesehatan
   ```
   `data.status` harus `ok`, dengan `komponen.oracle` dan `komponen.data_api` `ok`. HTTP selalu
   200; `terganggu` berarti salah satu komponen gagal (healthcheck container tetap lulus supaya
   gangguan Data API tidak membuat backend di-restart). Rute kesehatan tidak dicatat di
   LOG_HISTORY, karena healthcheck memanggilnya tiap 30 detik.
9. Buka frontend (`http://127.0.0.1:3000`, atau lewat reverse proxy) dan periksa `/` dan
   `/dashboard/wisman`. Cek Jakpar AI:
   `curl -fsS http://127.0.0.1:3000/_api/ai/status` harus berisi `"configured":true` dan nama model.
10. Sinkron pertama, supaya semua halaman punya snapshot sebelum dibuka pengunjung (tanpa ini
    kunjungan pertama halaman indikator bisa 20 detik lebih, dan halaman tanpa snapshot kosong saat
    Data API terganggu):
    ```bash
    curl -fsS -X POST -H "Authorization: Bearer <token admin>" http://127.0.0.1:8000/api/v1/sistem/job/sinkron
    curl -fsS -H "Authorization: Bearer <token admin>" http://127.0.0.1:8000/api/v1/sistem/job
    ```
    Ulangi perintah kedua sampai status sinkron terbaru `sukses` (beberapa menit). `sebagian` berarti
    sebagian sumber gagal diambil; rinciannya di `ringkasan.rincian_gagal`. Picu lagi setelah Data API
    pulih, atau biarkan jadwal harian 11:00 WIB yang melengkapinya.

Port host bawaan hanya `127.0.0.1` (`BACKEND_PORT` 8000, `FRONTEND_PORT` 3000). Ubah lewat env
compose (`BACKEND_BIND`, `FRONTEND_BIND`, `BACKEND_PORT`, `FRONTEND_PORT`) atau taruh reverse proxy
di depan. Lokasi berkas env bisa dipindah lewat `PORTAL_BACKEND_ENV`/`PORTAL_FRONTEND_ENV`, dan
nama image lewat `PORTAL_BACKEND_IMAGE`/`PORTAL_FRONTEND_IMAGE`.

Setelah mengubah `backend.env`, jalankan `docker compose up -d` (container dibuat ulang). Config
dan route cache dibuat ulang otomatis tiap container start, karena nilai env baru ada saat itu.

### Rilis berikutnya

```bash
docker compose build
docker build -t dispar-portal-frontend:latest <checkout front-end-data-statistik>
docker compose run --rm backend php artisan migrate --force
docker compose up -d
```

## Dump SQL Oracle (alternatif migrate)

Bila DBA tidak mengizinkan app membuat tabel sendiri, terapkan dump yang dibuat
`scripts/oracle-dump.sh` (CI memeriksa dump bisa diterapkan ke skema kosong):

```bash
sqlplus <user>/<sandi>@//<host>:1521/<service> @../backend/database/oracle/portal-ddl.sql
sqlplus <user>/<sandi>@//<host>:1521/<service> @../backend/database/oracle/portal-seed.sql
```

`portal-seed.sql` sudah membuat akun layanan, jadi langkah 4 dan 5 dilewati; lanjut ke langkah 6.
Catatan: tabel `MIGRATIONS` hasil dump kosong, jadi **jangan** menjalankan `php artisan migrate` di
skema itu (Laravel akan mencoba membuat ulang semua tabel). Pilih satu jalur dan pakai terus:
migrate, atau dump baru dari rilis berikutnya.

## Scheduler

Jadwal ada di `backend/app/Console/Kernel.php` (plan 16): `portal:sinkron` harian pukul
`PORTAL_JAM_SINKRON` (bawaan 11:00 WIB) dengan `withoutOverlapping`, dan `portal:bersihkan-log`
mingguan (retensi 180 hari). Jalankan **salah satu** saja:

- **Container**: service `scheduler` di `compose.yaml` (image backend, perintah
  `php artisan schedule:work`).
- **Bare metal**: crontab user yang menjalankan PHP:
  ```
  * * * * * cd /srv/portal/backend && php artisan schedule:run >> /dev/null 2>&1
  ```

Kunci `withoutOverlapping` disimpan di cache Oracle (`CACHE_DRIVER=database`). Pemicu manual
tetap ada: `POST /api/v1/sistem/job/sinkron` dengan token admin. Rute itu menjawab 202 lalu
menjalankan `php artisan portal:sinkron --manual` sebagai proses CLI terlepas di container backend
(bukan di worker php-fpm, jadi tidak terkena `request_terminate_timeout`); hasilnya dibaca di
`GET /api/v1/sistem/job`. Selagi sinkron berjalan, pemicu berikutnya dijawab 409. Keluaran proses
itu ada di `backend/storage/logs/sinkron-manual.log` di dalam container backend. Proses yang
terhenti oleh `docker stop` meninggalkan baris JOB_RUNS berstatus `jalan` dan kunci sinkron
tertahan sampai 1 jam; sinkron berikutnya (cron 11:00 atau manual) menunggu kunci itu habis.

## Bare metal (singkat)

- **Backend**: PHP 8.2 (fpm) dengan ekstensi oci8 3.3.0, zip, intl, bcmath, opcache, pcntl;
  Oracle Instant Client 19 (basic); nginx; Composer 2. Versi dan checksum yang dipakai ada di
  `backend.Dockerfile`.
  ```bash
  cd /srv/portal/backend
  composer install --no-dev --optimize-autoloader
  cp ../deploy/backend.env.example .env      # isi; LOG_CHANNEL boleh `daily`
  php artisan config:cache && php artisan route:cache   # ulangi setiap .env berubah
  ```
  Lalu langkah 3–6 di atas tanpa awalan `docker compose run --rm backend`. `storage/` dan
  `bootstrap/cache` harus bisa ditulis user php-fpm. Konfigurasi nginx dan php-fpm di `backend/`
  bisa dipakai dengan menyesuaikan `root`, `listen`, dan `fastcgi_pass`; pertahankan lokasi ekspor
  dan `/api/v1/ai/chat` (timeout 300 s, `fastcgi_buffering off`), `request_terminate_timeout`, dan
  `output_buffering = Off`.
- **Frontend** (checkout repo `front-end-data-statistik` di `/srv/portal/frontend`): Node `^22.22.3`, `^24.15.0`, atau `>=26` (syarat Nuxt 4.6.3; image memakai 22.23.4).
  ```bash
  cd /srv/portal/frontend
  npm ci && npx nuxt build
  NUXT_LARAVEL_URL=http://127.0.0.1:8080 NUXT_FRONTEND_TOKEN=... NUXT_PUBLIC_API_BASE_URL=... \
    HOST=127.0.0.1 PORT=3000 node .output/server/index.mjs     # jalankan lewat systemd
  ```

## Timeout ekspor dan Jakpar AI

Ekspor dataset adalah kelas aliran (SPEC §4.6): Data API boleh 300 s (`DATA_API_TIMEOUT_STREAM`).
Rantainya: nginx `fastcgi_read_timeout 300s` + `fastcgi_buffering off` di
`^/api/v1/dataset/<slug>/ekspor`, php-fpm `request_terminate_timeout 320s`, proxy Nuxt 330 s.
Rute lain dibatasi 90 s (Data API paling lama 60 s). Reverse proxy klien di depan Nuxt juga harus
mengizinkan ±330 s dan tidak menahan body untuk `/_api/dataset/*/ekspor`.

Jawaban Jakpar AI (`POST /api/v1/ai/chat`) juga aliran: NDJSON, satu event per baris, dengan
lokasi nginx dan timeout yang sama. Satu jawaban bisa lebih dari satu menit; selama agen berpikir
Data API mengirim baris `ping` tiap 15 s, jadi koneksi tidak pernah diam lebih dari itu. Reverse proxy klien
juga tidak boleh menahan body `/_api/ai/chat` (di nginx: `proxy_buffering off`), kalau tidak
langkah-langkah jawaban muncul sekaligus di akhir.

## Jakpar AI (`AI_*`)

Agen Jakpar AI berjalan di Data API; backend hanya meneruskan pertanyaan dan aliran jawabannya,
membatasi 6 pertanyaan per menit dan 60 per hari per IP, dan mencatat LOG_HISTORY modul `ai`
(mode, jumlah pesan, status akhir, jumlah langkah, durasi; teks pertanyaan dan jawaban tidak
dicatat). Pilih mode LLM di `backend.env`:

| `AI_MODE` | LLM yang dipakai | Yang perlu diisi |
|---|---|---|
| `dataapi` (bawaan) | LLM dan kunci milik pengelola Data API; kuota harian berlaku per token layanan | tidak ada |
| `mandiri` | LLM milik Dinas | `AI_LLM_URL`, `AI_LLM_MODEL`, `AI_LLM_KEY` |

Di mode `mandiri`, backend mengirim ketiga nilai itu ke Data API sebagai header di setiap
pertanyaan. Kunci hanya dipakai selama satu percakapan: tidak disimpan dan tidak dicatat, baik di
backend maupun di Data API. Syaratnya:

- token layanan Data API (`DATA_API_TOKEN`) harus didaftarkan pengelola Data API sebagai klien
  mode mandiri; bila belum, pertanyaan dijawab 403 `AI_MANDIRI_DITOLAK`;
- `AI_LLM_URL` adalah alamat dasar API **OpenAI-compatible** (endpoint `/chat/completions` ada di
  bawahnya), wajib `https`, dan harus bisa dijangkau dari internet publik. Alamat jaringan dalam
  (privat, loopback) ditolak Data API dengan 400 `LLM_URL_DITOLAK`;
- model `AI_LLM_MODEL` wajib mendukung **tool calling** (function calling). Model tanpa tool calling
  tidak bisa menjalankan kueri, dan galatnya tampil sebagai pesan error di percakapan. Kualitas
  jawaban bergantung pada model yang dipilih.

Bila `AI_MODE=mandiri` tetapi salah satu `AI_LLM_*` kosong, `GET /api/v1/ai/status` menjawab
`configured: false` dan pertanyaan dijawab 503 `AI_TIDAK_DIKONFIGURASI`. Setelah mengubah nilai
`AI_*`, jalankan `docker compose up -d` (container) atau `php artisan config:cache` (bare metal).
Status di-cache 60 detik.

## IP asli pengunjung (`PORTAL_PROXY_TEPERCAYA`)

`PORTAL_PROXY_TEPERCAYA` harus memuat alamat server Nuxt **dan** semua reverse proxy/LB di depannya
(IP atau CIDR, dipisah koma), supaya LOG_HISTORY mencatat IP pengunjung, bukan IP LB (ADR 0001).
Dengan `compose.yaml`, Nuxt memanggil backend dari network compose; isi subnet network itu
(`docker network inspect "${COMPOSE_PROJECT_NAME:-dispar-portal-prod}_default" --format '{{(index .IPAM.Config 0).Subnet}}'`)
ditambah alamat reverse proxy/LB klien.

Cara IP dipilih: proxy Nuxt meneruskan `X-Forwarded-For` yang diterimanya dan menambahkan alamat
pemanggilnya; Laravel mengambil alamat **paling kanan** di rantai itu yang tidak ada di
`PORTAL_PROXY_TEPERCAYA`. Subnet network compose memuat gateway Docker (mis. `172.23.0.1`), dan
setiap koneksi dari host ke port 3000 (reverse proxy di host yang sama, atau `curl` lokal) terlihat
dari alamat gateway itu, jadi ikut dipercaya. Akibatnya **reverse proxy di depan Nuxt wajib mengisi
`X-Forwarded-For`** (menambahkan atau menimpa, keduanya benar). Bila header kiriman pengunjung
diteruskan apa adanya, pengunjung bisa memalsukan IP di LOG_HISTORY dan melewati batas laju per IP
(120 permintaan/menit; Jakpar AI 6/menit dan 60/hari). Contoh nginx:

```nginx
location / {
    proxy_pass http://127.0.0.1:3000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_read_timeout 330s;
}
# Aliran: ekspor dataset dan jawaban Jakpar AI tidak boleh ditahan proxy.
location ~ ^/_api/(dataset/[^/]+/ekspor|ai/chat)$ {
    proxy_pass http://127.0.0.1:3000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_read_timeout 330s;
    proxy_buffering off;
    proxy_request_buffering off;
}
```

Hanya reverse proxy yang boleh menjangkau port 3000: biarkan `FRONTEND_BIND` di `127.0.0.1`
(bawaan) bila proxy ada di host yang sama, atau batasi dengan firewall. Tanpa reverse proxy (uji
coba langsung ke :3000), semua pengunjung tercatat sebagai alamat gateway dan berbagi satu kuota
batas laju.
