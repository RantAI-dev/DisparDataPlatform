# Portal Data Statistik Disparekraf — frontend (Nuxt)

Frontend portal data statistik pariwisata dan ekonomi kreatif DKI Jakarta. Nuxt hanya memanggil
backend Laravel di repo **`service-data-statistik`**; token backend tidak pernah sampai ke browser.

```
Browser → Nuxt (repo ini, proxy server /_api) → Laravel (service-data-statistik) → Data API
```

Repo `service-data-statistik` juga memuat panduan deploy kedua repo (`deploy/README.md`), panduan
kontribusi (`CONTRIBUTING.md`), dan dokumen serah terima (`docs/`).

## Isi repo

| Folder | Isi |
|---|---|
| `layers/<fitur>/` | Nuxt layer per fitur: `beranda`, `dashboard`, `indikator`, `dataset`, `atlas`, `gmti`, `docs`; bagian bersama di `layers/shared/` |
| `app/`, `server/` | kerangka aplikasi dan proxy server ke Laravel |
| `tests/` | `unit`, `nuxt`, `nitro` (Vitest), `e2e` (Playwright), `parity`, `tangkapan` |
| `scripts/` | skrip CI dan pembangkit halaman `/docs` |
| `Dockerfile` | image produksi (Node 22, `.output`, port 3000, non-root) |

## Kebutuhan dan env

Node `^22.22.3`, `^24.15.0`, atau `>=26` (syarat Nuxt 4.6.3; image memakai 22.23.4).

| Env | Isi |
|---|---|
| `NUXT_LARAVEL_URL` | alamat Laravel dari sisi server Nuxt (bukan dari browser), mis. `http://backend:8080` |
| `NUXT_FRONTEND_TOKEN` | token akun `frontend` dari `php artisan portal:token frontend read` di backend. Server-only, jangan di-commit |
| `NUXT_PUBLIC_API_BASE_URL` | base URL API Laravel yang ditampilkan di halaman `/docs` (publik) |

## Menjalankan lokal

Butuh backend yang jalan. Cara termudah: `compose.dev.yaml` di repo `service-data-statistik`
(checkout bersebelahan dengan repo ini) menjalankan Oracle, Laravel, Data API palsu, dan Nuxt
sekaligus; lihat README repo itu. Bila backend sudah jalan di `:18000`:

```bash
npm ci
NUXT_LARAVEL_URL=http://localhost:18000 NUXT_FRONTEND_TOKEN=<token frontend> npx nuxt dev   # http://localhost:3000
```

## Tes

```bash
npm run lint            # termasuk aturan pemisahan layer
npx nuxt typecheck
npx vitest run          # project unit, nuxt, nitro
```

**e2e** (`tests/e2e`, Playwright) butuh Laravel + Oracle + Data API palsu dari repo
`service-data-statistik`. Dengan checkout repo itu di sebelah (atau di `SERVICE_REPO`) dan Oracle
yang bisa dijangkau lewat `DB_*`, `bash scripts/ci/e2e.sh` menjalankan semuanya seperti CI (Laravel
butuh PHP + oci8; tanpa itu, jalankan lewat image PHP dengan `LARAVEL_JALAN`). Skrip itu memakai
port 18090 (fixture-server) dan 18000 (Laravel); bila bentrok, ganti lewat `E2E_FIXTURE_PORT` dan
`E2E_LARAVEL_PORT`. Cara lain, melawan stack dev `compose.dev.yaml` yang sudah jalan, ada di
`CONTRIBUTING.md` repo service. Di luar skrip, pasang browser dulu:
`npx playwright install --with-deps chromium`. Jalankan e2e melawan Nuxt hasil build (bawaan
Playwright), bukan `nuxt dev`.

`tests/parity` (dibandingkan dengan versi sebelumnya) dan `tests/tangkapan` (gambar manual book)
dijalankan manual saja; hasilnya ditulis ke `docs/` repo service.

Rujukan `SPEC §n` dan `SPEC Jakpar AI §n` di kode dan tes menunjuk `docs/spesifikasi.md` di repo
service.

## CI

`.gitlab-ci.yml`: `frontend` (lint, typecheck, Vitest), `paket` (build image tanpa push),
`ambil-service` + `e2e`. Job e2e butuh izin job token dari repo service; pengaturannya di
`docs/ci-gitlab.md` repo service.

## Halaman `/docs` dan kontrak API

Halaman `/docs` dibangun dari ekspor OpenAPI Laravel. Salinannya ada di
`layers/docs/data/laravel-openapi.json` dan harus sama dengan `docs/api/laravel-openapi.json` di
repo service (dicek CI). Setelah backend mengubah API:

```bash
cp ../service-data-statistik/docs/api/laravel-openapi.json layers/docs/data/
npm run docs:api        # tulis ulang layers/docs/data/endpoints.json
```

## Deploy

```bash
docker build -t dispar-portal-frontend:latest .
```

Menjalankannya bersama backend (compose atau bare metal), env, dan reverse proxy:
`deploy/README.md` repo `service-data-statistik`.
