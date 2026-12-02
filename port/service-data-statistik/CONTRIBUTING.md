# Berkontribusi ke portal

Panduan ini berlaku untuk kedua repo portal: `service-data-statistik` (backend, repo ini) dan
`front-end-data-statistik` (frontend). Perintah frontend di bawah diandaikan dijalankan dengan
checkout kedua repo bersebelahan dalam satu folder.

## Alur

1. Satu branch per plan atau perbaikan, dari `main`.
2. Jalankan gate lokal (di bawah) sampai hijau.
3. Buka merge request. CI menjalankan job yang sama; MR baru digabung setelah hijau dan direview.
   Perubahan yang menyentuh kontrak backend–frontend (rute, bentuk respons, OpenAPI) dibuka sebagai
   pasangan MR di kedua repo.

Pesan commit dan dokumen dalam Bahasa Indonesia, bentuk `type(scope): ringkasan`
(Conventional Commits), mis. `feat(dataset): rute baris dataset`.

## Gate lokal

```bash
# backend (Oracle harus jalan; tes memakai Oracle, bukan sqlite). Sekali: backend/.env + APP_KEY,
# tanpa itu tes LOG_HISTORY gagal dengan MissingAppKeyException.
cp -n backend/.env.example backend/.env
docker compose -f compose.dev.yaml up -d oracle fixture-server
docker compose -f compose.dev.yaml run --rm backend php artisan key:generate
docker compose -f compose.dev.yaml run --rm backend sh -c \
  'composer install && vendor/bin/pint --test && vendor/bin/pest'

# perkakas fixture
node --test tools/fixture-server/*.test.mjs

# dump Oracle bisa diterapkan + fitur Oracle terlarang (SPEC §6)
scripts/oracle-dump.sh --cek && scripts/cek-oracle-terlarang.sh

# frontend (repo front-end-data-statistik)
cd ../front-end-data-statistik && npm ci && npm run lint && npx nuxt typecheck && npx vitest run

# e2e (Laravel + fixture-server dari repo ini; skrip yang sama dengan CI, dijalankan dari repo frontend).
# Butuh Oracle (DB_* ke Oracle compose.dev.yaml) dan port 18090/18000 bebas; bila bentrok, ganti
# lewat E2E_FIXTURE_PORT / E2E_LARAVEL_PORT.
(cd ../front-end-data-statistik && bash scripts/ci/e2e.sh)
# atau melawan backend compose.dev.yaml yang sudah jalan. Batas laju harus dinaikkan dulu lewat .env
# akar repo (dibaca setiap `docker compose up`; env satu perintah saja akan hilang begitu `up`
# berikutnya membuat ulang backend, lalu e2e kena 429), dan Playwright menjalankan Nuxt HASIL BUILD
# sendiri. Project `sistem` (jalan terakhir) butuh token admin dan mematikan fixture-server
# sementara lewat sakelar /__uji/mati. Hapus ketiga baris itu dari .env setelah selesai.
printf 'PORTAL_BATAS_PER_MENIT=100000\nAI_BATAS_PER_MENIT=100000\nAI_BATAS_PER_HARI=100000\n' >> .env
docker compose -f compose.dev.yaml up -d backend
cd ../front-end-data-statistik && npx playwright install --with-deps chromium && npx nuxt build
NUXT_LARAVEL_URL=http://127.0.0.1:18000 E2E_LARAVEL_URL=http://127.0.0.1:18000 \
  NUXT_FRONTEND_TOKEN=<token frontend> E2E_ADMIN_TOKEN=<token admin> \
  E2E_FIXTURE_URL=http://127.0.0.1:18090 npx playwright test

# paritas dengan dispar.rantai.dev (lokal saja; portal memakai Data API lokal berdata hidup)
# sesudah `php artisan portal:sinkron`; menulis docs/paritas/laporan-<tanggal>.md di repo ini
# PARITAS_LARAVEL_URL + PARITAS_ADMIN_TOKEN (opsional) membuat laporan mencatat waktu sinkron terakhir.
cd ../front-end-data-statistik && PORTAL_URL=http://127.0.0.1:3000 PARITAS_LARAVEL_URL=http://127.0.0.1:18000 \
  PARITAS_ADMIN_TOKEN=<token admin> npm run paritas

# dokumen API: setelah mengubah rute/docblock/aturan validasi
docker compose -f compose.dev.yaml exec backend php artisan scramble:export --path=storage/api.json
mv backend/storage/api.json docs/api/laravel-openapi.json
cp docs/api/laravel-openapi.json ../front-end-data-statistik/layers/docs/data/ \
  && cd ../front-end-data-statistik && npm run docs:api   # commit di kedua repo
```

Fitur baru mengikuti `docs/pola-fitur.md` (urutan kerja, pola backend/frontend, cara memalsukan
Data API, skenario, paritas, dan checklist reviewer).

Vitest punya tiga project: `unit` (fungsi murni), `nuxt` (composable di runtime Nuxt), dan
`nitro` (membangun Nuxt lalu menguji server sungguhan: proxy `/_api`, redirect lama, halaman
error). `npm run lint` menjaga pemisahan layer (SPEC §5.3). Playwright (`tests/e2e`) membuka
halaman tiap fitur, redirect lama, dan halaman 404; isi `NUXT_LARAVEL_URL`,
`NUXT_FRONTEND_TOKEN`, dan `E2E_LARAVEL_URL` untuk ikut menguji kesehatan backend.
`E2E_ADMIN_TOKEN` dan `E2E_FIXTURE_URL` dipakai project `sistem` (perilaku halaman saat Data API
mati, `docs/skenario/sistem.md`); di CI keduanya diisi `scripts/ci/e2e.sh`.

## CI

Tiap repo punya `.gitlab-ci.yml` sendiri; perintahnya ada di `scripts/ci/*.sh` masing-masing.

| Repo | Job | Isi |
|---|---|---|
| service | `image-php` | image PHP + oci8 untuk CI ke registry proyek (di branch default juga tag `php-ci:main`) |
| service | `backend` | pint + Pest di image `backend/Dockerfile`, Oracle XE 18 sebagai service; ekspor OpenAPI sama dengan `docs/api`; migrate naik-turun |
| service | `dump-oracle` | dump bisa diterapkan; grep fitur Oracle terlarang |
| service | `migrasi-xe21` | `migrate:fresh --seed`, rollback, migrate di Oracle XE 21 |
| service | `fixture-server` | tes pemutar/perekam fixture Data API |
| service | `paket` | build image deploy `deploy/backend.Dockerfile` (tanpa push) |
| frontend | `frontend` | eslint, typecheck, Vitest |
| frontend | `ambil-service` | checkout repo service untuk e2e; salinan `laravel-openapi.json` harus sama dengan repo service |
| frontend | `e2e` | Nuxt build + Playwright melawan Laravel + fixture-server dari repo service |
| frontend | `paket` | build image deploy frontend (`Dockerfile`, tanpa push) |

Job e2e repo frontend butuh izin sekali dari Maintainer repo service: proyek frontend masuk
allowlist job token repo service (Settings → CI/CD → Job token permissions), supaya bisa
meng-clone repo service dan menarik image `php-ci:main`.

Di GitLab, image PHP dibangun sekali per commit (`image-php`) ke registry proyek; cek dump memakai
image Oracle yang sama sebagai klien sqlplus.

## Aturan yang dijaga tes

- **Frontend** (repo front-end-data-statistik; SPEC §5.3, `eslint.config.mjs` + `tests/unit/arsitektur.spec.ts`): layer fitur tidak
  mengimpor layer fitur lain; `shared` tidak mengimpor fitur; `pages/` tidak memanggil
  `$fetch`/`useFetch`. Layer fitur baru wajib ditambahkan ke `LAYER_FITUR`.

- **Backend** (SPEC §4.3, `backend/tests/Arch`): fitur tidak memakai fitur lain; `Shared` tidak
  memakai fitur; controller hanya memakai Request, Service, Resource; hanya `Sources/` yang memakai
  `DataApiClient`; tidak ada DB/Eloquent di fitur selain `Sistem`; tidak ada rute PATCH; `env()`
  hanya di `config/`.
- **Data API**: `data` diteruskan mentah. Fixture baru direkam dari Data API lokal dengan
  `tools/fixture-server/rekam.mjs`, bukan ditulis tangan.
- **Tanpa secret di repo.** Token dan sandi produksi hanya ada di env server.
