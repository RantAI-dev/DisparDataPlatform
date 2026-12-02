# Panduan singkat deploy portal

Untuk tim server yang memasang portal data statistik. Ini ringkasan langkah dan pengaturan
penting; alasan dan rincian setiap langkah ada di [`deploy/README.md`](README.md).

## 1. Yang perlu disiapkan

- Server Linux dengan Docker Engine + Compose v2.
- **Oracle 19c**: satu user/skema khusus portal, dengan
  `grant create session, create table, create sequence, create trigger to <user>;` dan kuota di
  tablespace-nya.
- **Koneksi keluar** dari server ke `https://dispar-api.epemdi.ai.id` (port 443).
- **Token Data API** `dispar-server`, diserahkan langsung oleh pengelola Data API (tidak lewat
  email atau chat).
- Checkout kedua repo: `service-data-statistik` (backend + paket deploy) dan
  `front-end-data-statistik`.
- Reverse proxy (mis. nginx) dan domain untuk portal.

## 2. Env backend: `deploy/backend.env`

Salin dari `backend.env.example`, lalu isi:

| Variabel | Isi |
|---|---|
| `APP_KEY` | keluaran langkah 3 di bawah (`base64:…`). Isi sekali; jangan diganti setelah tayang |
| `APP_URL` | alamat backend portal |
| `DB_HOST`, `DB_PORT`, `DB_SERVICE_NAME` | alamat Oracle (port bawaan 1521) |
| `DB_USERNAME`, `DB_PASSWORD` | user/skema portal |
| `DATA_API_URL` | sudah terisi `https://dispar-api.epemdi.ai.id` |
| `DATA_API_TOKEN` | token `dispar-server` dari pengelola Data API |
| `PORTAL_VERSI` | label rilis, mis. tanggal deploy |
| `PORTAL_PROXY_TEPERCAYA` | subnet network compose + IP reverse proxy, dipisah koma (cara melihat subnet: `deploy/README.md` §IP asli pengunjung) |

Biarkan bawaannya kecuali ada alasan:

| Variabel | Bawaan | Arti |
|---|---|---|
| `PORTAL_JAM_SINKRON` | `11:00` | jam sinkron harian data dari Data API (WIB) |
| `PORTAL_BATAS_PER_MENIT` | `120` | batas permintaan per klien + IP |
| `LOG_HISTORY_RETENSI_HARI` | `180` | umur log history sebelum dibersihkan |
| `AI_MODE` | `dataapi` | Jakpar AI memakai LLM pengelola Data API |
| `AI_BATAS_PER_MENIT`, `AI_BATAS_PER_HARI` | `6`, `60` | batas pertanyaan Jakpar AI per IP (tambahkan bila ingin mengubah) |

Jakpar AI dengan LLM milik Dinas: `AI_MODE=mandiri` lalu isi `AI_LLM_URL`, `AI_LLM_MODEL`,
`AI_LLM_KEY` (endpoint OpenAI-compatible, `https`, mendukung *tool calling*). Token
`dispar-server` harus lebih dulu didaftarkan pengelola Data API sebagai klien mode mandiri.

## 3. Env frontend: `deploy/frontend.env`

| Variabel | Isi |
|---|---|
| `NUXT_LARAVEL_URL` | biarkan `http://backend:8080` (alamat backend di network compose) |
| `NUXT_FRONTEND_TOKEN` | keluaran langkah 6 (token akun `frontend`) |
| `NUXT_PUBLIC_API_BASE_URL` | biarkan placeholder; API portal tidak dibuka untuk umum |

## 4. Pertama kali

Dari folder `deploy/` repo service. Oracle harus sudah bisa dijangkau sebelum langkah 3.

```bash
# 1. env
cp backend.env.example backend.env && cp frontend.env.example frontend.env
chmod 600 backend.env frontend.env          # lalu isi seperti bagian 2 dan 3
# 2. image
docker compose build
docker build -t dispar-portal-frontend:latest <checkout front-end-data-statistik>
# 3. kunci aplikasi → salin ke APP_KEY di backend.env
docker compose run --rm backend php artisan key:generate --show
# 4–5. skema dan akun layanan
docker compose run --rm backend php artisan migrate --force
docker compose run --rm backend php artisan db:seed --force --class='App\Shared\Auth\ServiceAccountSeeder'
# 6. token (dicetak sekali; berbentuk <id>|<rahasia>, isi dengan editor teks)
docker compose run --rm backend php artisan portal:token frontend read   # → NUXT_FRONTEND_TOKEN
docker compose run --rm backend php artisan portal:token admin admin     # → simpan di pengelola sandi
# 7. jalankan
docker compose up -d
```

Port bawaan hanya terikat ke `127.0.0.1`: frontend `3000`, backend `8000` (khusus operator).

## 5. Reverse proxy (wajib)

- Teruskan domain portal **hanya ke frontend** `127.0.0.1:3000`.
- **Isi `X-Forwarded-For`** (`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`).
  Tanpa ini IP pengunjung bisa dipalsukan dan batas laju per IP dilewati.
- Timeout baca 330 detik, dan **tanpa buffer** untuk `/_api/dataset/<slug>/ekspor` dan
  `/_api/ai/chat` (aliran). Contoh konfigurasi nginx lengkap: `deploy/README.md` §IP asli pengunjung.

## 6. Cek setelah tayang

```bash
curl -fsS http://127.0.0.1:8000/api/v1/sistem/kesehatan     # status "ok", oracle dan data_api "ok"
curl -fsS http://127.0.0.1:3000/_api/ai/status              # "configured": true
# sinkron pertama, lalu ulangi perintah kedua sampai status sinkron terbaru "sukses"
curl -fsS -X POST -H "Authorization: Bearer <token admin>" http://127.0.0.1:8000/api/v1/sistem/job/sinkron
curl -fsS -H "Authorization: Bearer <token admin>" http://127.0.0.1:8000/api/v1/sistem/job
```

Lalu buka portal lewat domainnya dan periksa `/` dan `/dashboard/wisman`.

## 7. Rutin

- **Sinkron data** berjalan sendiri tiap hari pukul `PORTAL_JAM_SINKRON` (service `scheduler`).
  Pemicu manual: perintah POST di bagian 6.
- **Rilis berikutnya** (dari `deploy/`):
  ```bash
  docker compose build
  docker build -t dispar-portal-frontend:latest <checkout front-end-data-statistik>
  docker compose run --rm backend php artisan migrate --force
  docker compose up -d
  ```
- **Setelah mengubah env**: `docker compose up -d` (container dibuat ulang).
- **Log**: `docker compose logs backend` (galat aplikasi); log akses per modul lewat
  `GET /api/v1/sistem/log` dengan token admin.
- **Backup**: skema Oracle portal (log, snapshot, token). Data pariwisata tidak disimpan di
  server ini; sumbernya Data API.

## 8. Bila bermasalah

| Gejala | Kemungkinan sebab | Tindakan |
|---|---|---|
| kesehatan: `data_api` gagal, atau pesan "Portal tidak diizinkan mengakses sumber data" | koneksi keluar diblokir, atau `DATA_API_TOKEN` salah | buka egress ke `dispar-api.epemdi.ai.id:443`; periksa token |
| kesehatan: `oracle` gagal / migrate gagal | `DB_*` salah atau Oracle tak terjangkau | periksa `DB_*`, grant, dan kuota |
| semua data di halaman gagal dimuat (401) | `NUXT_FRONTEND_TOKEN` kosong atau salah | buat token frontend baru (langkah 6), isi, `docker compose up -d` |
| halaman indikator lambat atau galat 503 setelah deploy | snapshot belum ada | jalankan sinkron pertama (bagian 6) |
| Jakpar AI: "LLM belum dikonfigurasi" | `AI_MODE=mandiri` tetapi `AI_LLM_*` belum lengkap | lengkapi, atau kembali ke `AI_MODE=dataapi` |
| banyak pengunjung kena 429 | reverse proxy tidak mengisi `X-Forwarded-For`, semua tercatat satu IP | perbaiki konfigurasi proxy (bagian 5) |

## 9. CI GitLab: pengaturan sekali (Maintainer)

Lakukan berurutan; rinciannya di `docs/ci-gitlab.md`.

1. **Container Registry** aktif di kedua proyek (Settings → General → Visibility, project
   features). Job `image-php` repo service mendorong image CI ke sana.
2. **Allowlist job token** di repo service (Settings → CI/CD → Job token permissions): tambahkan
   `front-end-data-statistik`. Tanpa ini job `ambil-service` dan `e2e` di repo frontend gagal
   dengan 403/404.
3. **Repo service lebih dulu**: pipeline di branch default-nya harus lulus (membuat image
   `php-ci:main`). Setelah itu jalankan ulang pipeline repo frontend.

Runner sendiri: executor Docker `privileged = true`, RAM ≥ 8 GB, disk ≥ 40 GB, dan akses keluar ke
Docker Hub, npm, packagist, nodejs.org, CDN Playwright, serta download.oracle.com.

Rincian semua env, bare metal, dump SQL Oracle, dan pemulihan: `deploy/README.md` dan
`docs/manual-book/operasi.md`.
