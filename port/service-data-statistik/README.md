# Portal Data Statistik Disparekraf — backend (Laravel)

Backend portal data statistik pariwisata dan ekonomi kreatif DKI Jakarta. Frontend (Nuxt) ada di
repo terpisah **`front-end-data-statistik`**; repo ini juga menyimpan dokumen serah terima, paket
deploy kedua repo, dan perkakas tes bersama.

```
Browser → Nuxt (front-end-data-statistik) → Laravel 10 (repo ini) → Data API → lakehouse
                                                  └→ Oracle 19c (tabel milik app: log, snapshot, token, job)
```

| Bagian | Milik | Letak |
|---|---|---|
| Frontend Nuxt + backend Laravel | Disparekraf | server Disparekraf |
| Oracle 19c (skema portal) | Disparekraf | server Disparekraf |
| Data API + lakehouse (data pariwisata) | pengelola Data API | server pengelola, diakses lewat HTTPS + token |

Server portal tidak menyimpan data pariwisata. Laravel mengambilnya dari Data API, menyimpan
snapshot di Oracle, dan tetap melayani dari snapshot itu bila Data API sedang tidak terjangkau.

## Isi repo

| Folder | Isi |
|---|---|
| `backend/` | aplikasi Laravel 10 (fitur di `app/Features/<Fitur>/`, bagian bersama di `app/Shared/`) |
| `fixtures/data-api/` | rekaman respons Data API untuk tes (dipakai juga oleh e2e repo frontend) |
| `tools/fixture-server/` | pemutar dan perekam fixture (Data API palsu untuk dev dan CI) |
| `deploy/` | Dockerfile backend, `compose.yaml` contoh, env contoh, **panduan deploy kedua repo** |
| `docs/` | dokumen serah terima: data diagram, flowchart, skenario + unit testing, manual book, API, ADR |
| `scripts/` | skrip CI, dump Oracle, ekspor dokumen |

## Kebutuhan

- **Produksi**: PHP 8.2 (fpm) + ekstensi oci8 3.3.0, Oracle Instant Client 19, nginx, Oracle 19c
  (satu user/skema khusus portal), dan akses HTTPS ke Data API dengan token layanan. Atau cukup
  Docker: image `deploy/backend.Dockerfile` sudah membawa semuanya. Langkah lengkap:
  [`deploy/README.md`](deploy/README.md).
- **Pengembangan**: Docker. PHP dan Composer tidak perlu dipasang di laptop; semua lewat image
  `backend/Dockerfile` (PHP 8.2 + Oracle Instant Client 19 + oci8). Node `^22.22.3`/`^24.15.0`/`>=26`
  bila ikut menjalankan frontend.

## Menjalankan lokal

Dengan checkout kedua repo bersebelahan dalam satu folder (`service-data-statistik/` dan
`front-end-data-statistik/`; letak lain diatur lewat `FRONTEND_REPO`):

```bash
export UID GID="$(id -g)"                                # php-fpm dan Nuxt berjalan sebagai user ini
cp backend/.env.example backend/.env                     # sekali; lalu:
docker compose -f compose.dev.yaml run --rm backend php artisan key:generate
docker compose -f compose.dev.yaml up -d oracle fixture-server backend nginx   # Oracle ±1 menit sampai healthy
docker compose -f compose.dev.yaml exec backend php artisan migrate:fresh --seed --force
(cd ../front-end-data-statistik && npm ci)
# token frontend dicetak sekali; simpan di .env akar repo (di-ignore git) supaya `up` berikutnya
# tidak membuat ulang frontend dengan token kosong (semua /_api lalu menjawab 401)
echo "NUXT_FRONTEND_TOKEN=$(docker compose -f compose.dev.yaml exec -T backend php artisan portal:token frontend read | head -1)" >> .env
docker compose -f compose.dev.yaml up -d frontend      # http://localhost:3000, Laravel di :18000
```

Rantai dev: Nuxt (:3000, proxy `/_api`) → nginx (:18000) → php-fpm Laravel → Oracle + fixture-server.
Dev tidak memanggil Data API sungguhan.

`compose.dev.yaml` memakai nama project `dispar-portal` dan image `dispar-portal-php:dev`. Untuk
menjalankan salinan kedua di host yang sama, beri nama lain lewat `.env` akar repo (atau `export`):
`COMPOSE_PROJECT_NAME=<nama>`, `PORTAL_PHP_DEV_IMAGE=<nama>-php:dev`, dan port bebas
(`ORACLE_PORT`, `FIXTURE_PORT`, `BACKEND_PORT`, `FRONTEND_PORT`). Skrip di `scripts/` ikut membaca
nama project itu.

## Tes

```bash
# Oracle harus jalan; tes memakai Oracle, bukan sqlite. Butuh backend/.env + APP_KEY (dua perintah
# pertama "Menjalankan lokal"); tanpa itu tes LOG_HISTORY gagal dengan MissingAppKeyException.
docker compose -f compose.dev.yaml run --rm backend sh -c 'composer install && vendor/bin/pint --test && vendor/bin/pest'
node --test tools/fixture-server/*.test.mjs
scripts/oracle-dump.sh --cek && scripts/cek-oracle-terlarang.sh   # dump bisa diterapkan ke skema kosong
```

Tes backend membaca `fixtures/data-api/`; jangan dipindah dari akar repo. Gate lengkap kedua repo,
termasuk e2e: [`CONTRIBUTING.md`](CONTRIBUTING.md). CI dan pengaturan GitLab-nya:
[`docs/ci-gitlab.md`](docs/ci-gitlab.md).

## Data API palsu (fixture)

`fixture-server` di `compose.dev.yaml` memutar rekaman `fixtures/data-api/` (body mentah per URL);
URL yang belum direkam dijawab **599**. Daftar URL ada di `tools/fixture-server/daftar-url.txt`.
Rekaman diperbarui oleh pengelola Data API (`tools/fixture-server/rekam.mjs`, butuh akses Data API).
Kontrak Data API disalin ke `docs/api/data-api.openapi.yaml` lewat `scripts/salin-openapi.sh`.

## Aturan backend (dijaga tes)

- Kode fitur di `backend/app/Features/<Fitur>/`, bagian bersama di `backend/app/Shared/`.
  Aturan pemisahan diuji `tests/Arch`, termasuk fitur palsu `Contoh` (`tests/Fixtures/Arch`) yang
  harus selalu ditolak.
- Rute ditulis dengan `Route::portal()` + `Route::apiGet()`/`apiPost()`; tidak ada PATCH.
- Data API hanya dipanggil dari `Sources/` lewat `App\Shared\DataApi\DataApiClient`, dan isi `data`
  diteruskan sebagai JSON mentah.
- Mengubah rute, docblock, atau aturan validasi berarti mengekspor ulang `docs/api/laravel-openapi.json`
  dan menyalinnya ke repo frontend (langkahnya di `CONTRIBUTING.md`).

**Tanpa secret di repo.** Sandi di `compose.dev.yaml` hanya untuk Oracle XE lokal; nilai produksi
(sandi Oracle, `APP_KEY`, token Data API) hanya ada di env server.

## Dokumen

| Dokumen | Berkas |
|---|---|
| Data diagram | `docs/data-diagram.md` |
| Flowchart | `docs/flowchart/` |
| Skenario dan unit testing | `docs/skenario/`, `docs/unit-testing.md` |
| Manual book (pengguna, admin, operasi) | `docs/manual-book/` |
| Panduan singkat deploy (env dan langkah penting) | `deploy/PANDUAN-SINGKAT.md` |
| Dokumentasi API | `docs/api/` (OpenAPI Laravel dan Data API); Swagger UI `/docs/api` hanya di `APP_ENV=local`; halaman `/docs` di frontend |
| Spesifikasi desain (rujukan `SPEC §n` dan `SPEC Jakpar AI §n`) | `docs/spesifikasi.md` |
| Keputusan arsitektur | `docs/adr/` |
| Laporan paritas dengan versi sebelumnya | `docs/paritas/` |

Bagian yang dihasilkan dari kode dibangun ulang dengan `scripts/ekspor-dokumen.sh` (juga PDF/DOCX).

## Versi yang disematkan

| Bagian | Versi | Catatan |
|---|---|---|
| PHP | 8.2 | ketentuan klien |
| Laravel | 10.x | ketentuan klien; dukungan keamanan sudah berakhir, risiko dicatat di ADR |
| Oracle Instant Client | 19.33 | `backend/Dockerfile`, `deploy/backend.Dockerfile` |
| PECL oci8 | 3.3.0 | rilis khusus PHP 8.2 |
| yajra/laravel-oci8 | ^10 | |
