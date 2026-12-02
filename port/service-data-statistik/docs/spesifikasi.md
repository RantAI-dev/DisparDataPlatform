# Spesifikasi portal data statistik

Salinan spesifikasi desain untuk kedua repo portal (`service-data-statistik` dan
`front-end-data-statistik`), per 2 Desember 2026. Nomor bagian sengaja dipertahankan: rujukan
**`SPEC §n`** di kode dan dokumen menunjuk ke [Bagian A](#bagian-a--portal), dan
**`SPEC Jakpar AI §n`** ke [Bagian B](#bagian-b--jakpar-ai). Bagian tentang proses pengembangan
dan infrastruktur internal pengelola Data API tidak disertakan.

Keputusan bertanda **[K-n]** dan **[J-n]** adalah pilihan bawaan yang bisa diubah pemilik
proyek; ADR di `docs/adr/` mencatat alasannya.

Dua rujukan lain yang muncul di kode dan dokumen: **`KONTRAK §n`** adalah daftar endpoint awal,
yang kini sepenuhnya digantikan kontrak OpenAPI `docs/api/data-api.openapi.yaml`; **`plan n`**
adalah tahap pengembangan (catatan sejarah) yang aturannya sudah tercakup di dokumen ini.

---

# Bagian A — Portal

## 1. Tujuan dan batas

**Tujuan.** Membangun ulang aplikasi Next.js yang tayang di `dispar.rantai.dev` sebagai
aplikasi baru:

- **Frontend Nuxt** dan **backend Laravel 10**, keduanya berjalan di server Disparekraf.
- Halaman **semirip mungkin, idealnya persis**, dengan versi Next.js: tata letak, warna, teks,
  angka, perilaku interaksi.
- **Data tetap dari lakehouse pengelola Data API.** Server portal tidak menyimpan data
  pariwisata.
- **Oracle 19c hanya untuk data milik aplikasi**: log history, token klien, catatan job, dan
  snapshot cadangan respons.

**Di luar cakupan:** lakehouse itu sendiri (ingest, pembersihan, penjadwalan penarikan data),
kode mati di aplikasi Next.js, dan rute sinkron SDI lama. Jakpar AI kini **masuk** cakupan,
dengan rancangan di Bagian B.

**Syarat dari pihak Disparekraf (brief) dan cara memenuhinya:**

| Syarat | Dipenuhi oleh |
|---|---|
| Backend Laravel 10, frontend bebas (Nuxt bila diseragamkan) | §4, §5 |
| Arsitektur microservice, frontend hanya mengonsumsi API | Nuxt → Laravel saja; Laravel → Data API saja |
| Aturan API seragam: autentikasi, log history di tiap modul | §4.4, §4.5 |
| Oracle 19c, migrasi bisa dari dump SQL | §6; dump DDL + seed dihasilkan dari migration |
| CRON untuk mengambil data sendiri | §4.6, job `portal:sinkron` |
| Tidak boleh PATCH | §4.3, dijaga uji arsitektur |
| Data diagram, flowchart, unit test semua skenario, manual book, dokumentasi API | §8 |
| Repo di GitLab Disparekraf | §9 |

## 2. Arsitektur

```
 Browser
   │  (halaman + /_api/** lewat proxy Nitro, token tidak pernah ke browser)
   ▼
 [Nuxt SSR]  ───── server Disparekraf ─────┐
   │  Authorization: Bearer <token klien "frontend">
   ▼                                        │
 [Laravel 10 API /api/v1/*] ────────────────┘──► Oracle 19c
   │  - envelope, auth, log history              (USERS, PERSONAL_ACCESS_TOKENS,
   │  - cache + snapshot cadangan                 LOG_HISTORY, JOB_RUNS, SNAPSHOT, CACHE)
   │  Authorization: Bearer <token layanan>
   ▼  HTTPS
 [Data API /v1/*]  ───── server pengelola Data API ─────
   │  read-only
   ▼
 lakehouse (data pariwisata)
```

Prinsip yang tidak boleh dilanggar:

1. **Hanya Data API yang menulis SQL ke lakehouse.** Laravel tidak punya driver ke sana.
2. **Data API mengembalikan data pada grain tampilan.** Nuxt dan Laravel tidak mengagregasi,
   tidak menggabung, dan tidak men-dedup. Pengecualian: dataset kecil (≤ ±3.000 baris) boleh
   difilter, dicari, dan diurutkan di browser bila halaman Next.js melakukannya.
3. **[K-1] Data API meniru query dan logika aplikasi Next.js persis**, dari tabel yang sama,
   sehingga angka portal identik dengan yang tayang.
4. **Data API milik pengelolanya**, bukan milik portal. Portal hanya memegang salinan
   OpenAPI-nya (`docs/api/data-api.openapi.yaml`) untuk uji kontrak.
5. **[K-2] Data API publik lewat HTTPS + token layanan** di `dispar-api.epemdi.ai.id`. Basis data
   lakehouse tidak pernah dibuka ke internet.

## 3. Data API

Subbagian lain tentang isi Data API (teknologi, struktur, deploy, pengujian paritas) milik
pengelolanya dan tidak disertakan. Kontrak lengkapnya: `docs/api/data-api.openapi.yaml`.

### 3.3 Aturan umum endpoint

- **Metode.** Hanya `GET`, kecuali aksi admin pengelola dan `POST /v1/ai/chat` (Bagian B).
- **Autentikasi.** `Authorization: Bearer <token>`. Token disimpan sebagai hash SHA-256 di
  server Data API. `GET /v1/health` tanpa token.
- **Respons sukses:** `{ "data": …, "meta": { "generated_at", "source": [tabel…], "request_id", … } }`.
- **Respons error:** `{ "error": { "code", "message", "detail" } }`. Kode yang dipakai:
  `NOT_FOUND` 404, `INVALID_PARAM` 400, `INVALID_FILTER` 400, `TOO_LARGE` 413,
  `UNAUTHORIZED` 401, `UPSTREAM_UNAVAILABLE` 503.
- **Header.** `X-Request-Id` diterima lalu dipantulkan balik.
- **Batas.** Satu query paling banyak 100.000 baris, jadi semua daftar besar berhalaman. Ekspor
  di atas 100.000 baris mendapat `413 TOO_LARGE`.
- **Urutan baris.** Daftar tanpa `sort` tetap memakai urutan deterministik, sehingga infinite
  scroll tidak melompati atau menggandakan baris.
- **Tipe.** Bilangan dikirim sebagai angka JSON, bukan string. Tanggal ISO-8601. Kolom audit
  internal tidak pernah keluar.
- **Cache.** Data API men-cache respons per endpoint dan mengosongkannya sesudah data harian
  diperbarui.

## 4. Backend Laravel 10 (repo `service-data-statistik`, `backend/`)

### 4.1 Versi

- PHP 8.2 dan Laravel 10.x, sesuai aturan Disparekraf. Dukungan keamanan Laravel 10 berakhir
  Feb 2025 dan PHP 8.2 berakhir Des 2026; ini dicatat di ADR sebagai risiko yang ditetapkan
  klien.
- Driver Oracle `yajra/laravel-oci8` ^10, dengan ekstensi PECL `oci8` 3.x dan Oracle Instant
  Client 19. Versi persisnya disematkan di Dockerfile.
- Autentikasi: `laravel/sanctum`.
- Tes: Pest 2 dengan plugin arch, di atas PHPUnit 10.
- Dokumentasi API: **[K-4]** `dedoc/scramble`, karena dihasilkan dari kode sehingga tidak bisa
  basi. Swagger UI di `/docs/api`; ekspor statis lewat `php artisan scramble:export`.

### 4.2 Struktur berbasis fitur

```
backend/
├─ app/
│  ├─ Features/
│  │  └─ <Fitur>/                      Dataset, Dashboard, Indikator, Atlas, Gmti,
│  │     │                             Spasial, HotelScraped, Beranda, Sistem, Ai
│  │     ├─ Http/Controllers/          tipis: Request → Service → Resource
│  │     ├─ Http/Requests/             validasi input (FormRequest)
│  │     ├─ Http/Resources/            bentuk JSON keluar
│  │     ├─ Services/                  logika fitur (memilih sumber, menyusun respons)
│  │     ├─ Contracts/<Fitur>Source.php   antarmuka sumber data
│  │     ├─ Sources/DataApi<Fitur>Source.php  implementasi lewat Shared\DataApi
│  │     ├─ Data/                      DTO (readonly class)
│  │     ├─ routes.php                 rute fitur, dimuat provider
│  │     └─ <Fitur>ServiceProvider.php bind Contract → Source, muat routes
│  └─ Shared/
│     ├─ DataApi/        DataApiClient (Http facade, timeout, retry, X-Request-Id),
│     │                  DataApiException, SnapshotStore
│     ├─ Http/           ApiResponse (envelope), ExceptionRenderer, middleware
│     │                  RequestId, ForceJson, RejectPatch (GLOBAL di Kernel, bukan di
│     │                  grup rute; rute tak cocok sudah 405 sebelum middleware grup)
│     ├─ Tetap/          BacaTetap: baca kelas T dari SNAPSHOT, isi bila kosong (§4.6)
│     ├─ Auth/           ability "read" / "admin", ServiceAccount seeder
│     ├─ LogHistory/     middleware LogRequest, model LogHistory, LogContext
│     ├─ Jobs/           JobRunRecorder, model JobRun
│     └─ Support/        Routing helper Route::apiGet/apiPost (tanpa PATCH), yang mengisi
│                        atribut rute `modul`, `kelas` (T/P/S), dan `varian` (daftar parameter
│                        tetap untuk sinkron, misalnya 28 kode indikator)
├─ config/dataapi.php, config/loghistory.php
├─ database/migrations/  hanya tabel milik app (§6)
├─ routes/api.php        prefix /api/v1, middleware global, memuat routes tiap fitur
└─ tests/
   ├─ Arch/              aturan pemisahan (§4.3)
   ├─ Feature/<Fitur>/   skenario HTTP; Data API dipalsukan (Http::fake + fixture)
   ├─ Unit/<Fitur>/      service, DTO, mapper
   └─ Contract/          fixture Data API divalidasi ke OpenAPI Data API
```

### 4.3 Aturan pemisahan (dijaga `tests/Arch`)

1. `App\Features\X` tidak boleh memakai `App\Features\Y`.
2. `App\Shared` tidak boleh memakai `App\Features`.
3. Controller hanya memakai Request, Service, dan Resource. Controller tidak memakai `Http`,
   `DB`, atau `DataApiClient`.
4. Hanya `Sources/*` yang memakai `DataApiClient`. Service bergantung pada `Contracts/*`.
5. Tidak ada `DB::` atau Eloquent di `Features/*` selain `Sistem`. Persistensi lewat `Shared`.
6. Tidak ada rute PATCH. Uji membaca `Route::getRoutes()` dan gagal bila ada `PATCH`, termasuk
   yang terbawa `Route::resource`, `apiResource`, dan `match`. Middleware `RejectPatch`
   mengembalikan 405 sebagai pengaman kedua.
7. Tidak ada `env()` di luar `config/`.

### 4.4 Envelope, error, autentikasi

- **Sukses:** `{ "success": true, "message": "OK", "data": …, "meta": { …meta Data API,
  "request_id", "sumber": "data_api"|"cache"|"snapshot", "stale": bool } }`.
- **JSON diteruskan tanpa diubah bentuknya.**
  - `json_decode(…, true)` mengubah `{}` menjadi `[]` dan merusak paritas.
  - Karena itu `DataApiClient` mengembalikan `data` sebagai **string JSON mentah**, dan envelope
    disusun dengan menyisipkan string itu.
  - Bila Service perlu membaca isinya, ia men-decode sebagai objek (`json_decode($s, false)`)
    dan meng-encode ulang dengan `JSON_PRESERVE_ZERO_FRACTION | JSON_UNESCAPED_UNICODE |
    JSON_UNESCAPED_SLASHES`.
  - `SNAPSHOT` dan cache menyimpan string mentah.
  - Tes kontrak memastikan setiap fixture keluar byte-identik (setelah kunci diurutkan) dengan
    yang masuk.
- **Gagal:** `{ "success": false, "message": "<pesan Indonesia>", "errors": { "code": "…" },
  "meta": { "request_id" } }`. Status HTTP galat Data API diteruskan; Data API tak terjangkau →
  503, kecuali snapshot tersedia (§4.6).
- **Autentikasi.** Semua rute `/api/v1/*` wajib token Sanctum.
  - Token **frontend** (ability `read`) dipegang server Nuxt, tidak pernah dikirim ke browser.
  - Token **admin** (ability `admin`) untuk log dan pemicu job.
  - Akun layanan dibuat oleh seeder `ServiceAccountSeeder`. Token dibuat dengan
    `php artisan portal:token {nama} {ability}` dan hanya dicetak sekali.
- Tidak ada login pengguna dan tidak ada UI admin, karena CMS Disparekraf terpusat di
  `/cms/internal`. **[K-5]**
- **Parameter filter.** Laravel menerima `f[]=` karena PHP menelan `f=` yang berulang.
  `Sources` mengirimkannya ke Data API sebagai `f=` berulang, dengan query string dibangun
  `GuzzleHttp\Psr7\Query::build($q, false)`. `Http::get($url, $array)` menghasilkan `f[0]=`
  yang salah.
- **Pembatasan laju.** `throttle:api` per klien + IP, 120/menit bawaan, nilainya di config.
- **IP asli.** Nuxt meneruskan `X-Forwarded-For`; Laravel memakai `TrustProxies` untuk alamat
  server Nuxt dan reverse proxy (`PORTAL_PROXY_TEPERCAYA`). Tanpa ini `LOG_HISTORY.IP` selalu
  berisi IP Nuxt. Syarat reverse proxy: `deploy/README.md` §IP asli pengunjung.

### 4.5 Log history (wajib di tiap modul)

- Middleware `LogRequest` dipasang global di grup `/api/v1`. Satu baris `LOG_HISTORY` per
  request berisi:

  | Kolom | Isi |
  |---|---|
  | `ID` | |
  | `REQUEST_ID` | |
  | `MODUL` | nama fitur, dari atribut rute |
  | `AKSI` | nama rute |
  | `METODE` | |
  | `PATH` | |
  | `PARAM_HASH` | SHA-256 dari query yang dinormalkan |
  | `PARAM_RINGKAS` | JSON ≤ 2.000 karakter, tanpa token |
  | `KLIEN` | nama akun layanan |
  | `IP` | |
  | `USER_AGENT` | |
  | `STATUS_HTTP` | |
  | `DURASI_MS` | |
  | `JUMLAH_BARIS` | |
  | `SUMBER` | `data_api` / `cache` / `snapshot` |
  | `DIBUAT_PADA` | |

- Penulisan dilakukan sesudah respons terkirim (`terminate`), jadi kegagalan log tidak pernah
  menggagalkan request. Kegagalan itu dicatat ke log berkas.
- **Ekspor selalu dicatat** bersama filter yang dipakai.
- Job (cron/manual) dicatat di `JOB_RUNS`: `JOB`, `PEMICU` (cron/manual), `KLIEN`, `MULAI`,
  `SELESAI`, `STATUS`, `RINGKASAN` (CLOB JSON).
- Admin membaca log lewat `GET /api/v1/sistem/log?modul&dari&sampai&page` dan
  `GET /api/v1/sistem/job`.
- Retensi 180 hari, dibersihkan job `portal:bersihkan-log` (mingguan). **[K-6]**
- Seluruh perilaku log ada di satu modul `Shared/LogHistory`, jadi menyesuaikan dengan standar
  Disparekraf nanti cukup mengubah satu tempat.

### 4.6 Cache, snapshot, CRON

| Kelas endpoint | Contoh | Perilaku |
|---|---|---|
| **Tetap** (tanpa parameter bebas) | dashboard, indikator, atlas, gmti ringkasan, spasial, katalog, beranda | Dibaca dari `SNAPSHOT`, yang diisi job `portal:sinkron`. Bila snapshot belum ada → panggil Data API, simpan, lalu kirim. |
| **Berparameter** | baris dataset, facets, aggregate, gmti daftar berhalaman | Cache Laravel (store `database` di Oracle) dengan TTL 5–60 menit. Bila Data API gagal → 502/503. |
| **Aliran** | ekspor dataset, jawaban Jakpar AI | Diteruskan apa adanya (stream). Tidak di-cache, selalu dicatat. Klien HTTP terpisah: timeout 300 s, tanpa retry, `stream => true`, header `X-Accel-Buffering: no`, dan timeout nginx/php-fpm yang cukup (`deploy/README.md`). Berbeda dengan Next.js: ekspor di atas batas memberi **413**, bukan 404. |

- Job `portal:sinkron`: harian **[K-7] 11:00 WIB**, sesudah data harian lakehouse diperbarui
  (pagi WIB); jam sinkron disimpan di config.
- Job itu memanggil setiap endpoint "tetap" dan meng-upsert `SNAPSHOT` (`KUNCI`, `ISI` CLOB
  JSON, `DIAMBIL_PADA`, `HASH`). Kegagalan per kunci tidak menghapus snapshot lama, dan
  hasilnya dicatat di `JOB_RUNS`.
- Respons dari snapshot memberi `meta.sumber = "snapshot"`, dan `meta.stale = true` bila
  umurnya lebih dari 36 jam.
- Inilah pemenuhan butir brief "CRON Job untuk crawling data dari sendiri": aplikasi mengambil
  datanya sendiri secara terjadwal dari Data API.
- Pemicu manual: `POST /api/v1/sistem/job/sinkron` (ability `admin`).

## 5. Frontend Nuxt (repo `front-end-data-statistik`)

### 5.1 Versi

- **[K-8]** Nuxt 4, mode SSR. Di Nuxt 4, alias `~` menunjuk `app/`; path CSS dan aset layer
  memakai path relatif layer atau `~~/`, bukan `~/layers/…`.
- Pustaka disematkan pada versi yang dipakai aplikasi Next.js:
  - `tailwindcss` 3.4.19. Jangan Tailwind 4, karena perilaku utilitasnya berbeda.
  - `echarts` 5.6.0 + `vue-echarts`.
  - `leaflet` 1.9.4 + `leaflet.markercluster` 1.5.3.
  - `lucide-vue-next` untuk ikon.
  - Font `@fontsource-variable/plus-jakarta-sans` + `@nuxtjs/fontaine`. Tanpa fontaine,
    pergeseran tata letak saat font dimuat bisa merusak ambang paritas 2%.
- `xlsx`: SheetJS 0.20.x dari `cdn.sheetjs.com` (tarball tersemat), karena 0.18.5 di npm punya
  CVE dikenal.
- Tes: Vitest + `@nuxt/test-utils` untuk composable dan builder opsi chart; Playwright untuk
  e2e dan paritas.

### 5.2 Struktur: Nuxt layers per fitur

```
front-end-data-statistik/
├─ nuxt.config.ts            extends: ['./layers/shared', './layers/dataset', …]
├─ server/routes/_api/[...].ts  proxy Nitro /_api/** → Laravel /api/v1/**. Proxy ini
│                            menyisipkan token frontend, hanya meneruskan GET (kecuali
│                            POST ai/chat), menolak path sistem/* (404), dan meneruskan
│                            X-Forwarded-For + X-Request-Id
├─ server/middleware/redirect-lama.ts  redirect lama (§5.4), termasuk 404 untuk key tak dikenal
├─ error.vue                 halaman 404/500 meniru 404 bawaan Next.js (paritas)
├─ layers/
│  ├─ shared/        CSS global (salinan persis), konfigurasi Tailwind, aset publik, layout,
│  │                 komponen app/ui/chart/map, composable (useApi = SATU-SATUNYA klien HTTP,
│  │                 useLang, useSpreadsheetExport, useChartExpanded, useBasemap), utils
│  │                 (format, palet, builder opsi ECharts murni, kamus i18n)
│  ├─ beranda/       pages/index.vue
│  ├─ dataset/       pages/katalog, pages/sdi/index, pages/sdi/[slug]
│  ├─ dashboard/     pages/dashboard/**
│  ├─ indikator/     pages/gci/**, pages/gpci/**
│  ├─ atlas/         pages/gci/pariwisata/{restoran-gci,direktori-restoran,pertunjukan-budaya},
│  │                 pages/gpci/{lapangan-golf,toko-suvenir,hotel}
│  ├─ gmti/          pages/gmti
│  ├─ spasial/       pages/spatial
│  ├─ hotel-scraped/ pages/scraped-hotels
│  ├─ ai/            pages/ai, dock (Bagian B)
│  └─ docs/          pages/docs (isi dari OpenAPI Laravel)
└─ tests/
   ├─ unit/, nuxt/, nitro/     Vitest
   ├─ e2e/                     skenario interaksi (Playwright)
   └─ parity/                  §7
```

Pembagian rute ke layer mengikuti fitur pemilik data, bukan prefiks URL. Contohnya,
`/gci/pariwisata/restoran-gci` milik layer `atlas`, sedangkan
`/gci/pariwisata/wisatawan-internasional` milik layer `indikator`.

### 5.3 Aturan pemisahan (ESLint `import/no-restricted-paths` + uji Vitest)

1. Layer fitur tidak mengimpor layer fitur lain. Komponen yang dipakai dua fitur pindah ke
   `shared`.
2. `shared` tidak mengimpor layer fitur.
3. Halaman (`pages/`) tidak memanggil `$fetch` atau `useFetch`. Data selalu lewat composable
   fitur `use<Fitur>()`, yang memakai `useApi`.
4. Komponen chart menerima data siap pakai. Tidak ada agregasi di komponen. Pengecualian:
   filter, cari, dan urut di klien yang memang dilakukan halaman Next.js atas dataset kecil.
5. Builder opsi ECharts adalah fungsi murni di `utils/chart-options/`, dan diuji dengan snapshot
   Vitest.

### 5.4 Aturan paritas visual (wajib)

- `globals.css` disalin byte-per-byte. **Utilitas buatan tangan** (`text-ink`, `bg-primary`,
  dan sejenisnya) **tetap CSS biasa** dan tidak dipindah ke tema Tailwind. Akibatnya
  `hover:`/`group-hover:` atas utilitas itu tetap tidak berefek, sama seperti di Next.js.
- String kelas Tailwind disalin dari JSX ke template Vue apa adanya (`className` → `class`).
  Jangan "merapikan" kelas.
- Opsi ECharts disalin 1:1 dari komponen React ke builder di `utils/chart-options/`. Gradien
  memakai bentuk objek `{type:'linear',…}`.
- Tinggi chart, teks kosong, teks memuat, dan teks error sama persis.
- Leaflet:
  - Peta dasar Esri yang sama. Peta titik (`PointMap`) memakai OSM seperti di Next.js.
  - **Ikon marker di-bundle lokal**, bukan dari CDN.
  - **[K-9]** Bila jaringan server memblokir `services.arcgisonline.com`, fallback ke OSM dengan
    mendeteksi galat tile. Ini perbedaan yang diizinkan.
- Komponen `ssr:false` di Next.js menjadi `.client.vue` atau `<ClientOnly>`, dengan teks memuat
  yang sama (misalnya "Memuat data…", "Memuat peta Spatial…").
- Bahasa: Indonesia di semua halaman. Toggle ID/EN hanya di direktori restoran. Kunci
  `localStorage` tetap `dpj.lang`.
- Redirect lama ada di satu tempat, `server/middleware/redirect-lama.ts` (bukan `routeRules`,
  karena sebagian harus 404 untuk key tak dikenal), dengan status 307 seperti Next.js:
  - `/atlas` → `/spatial`
  - `/atlas/:section` → href section; key tak dikenal → 404
  - `/atlas/{restaurants,souvenir,golf}/map` → `/spatial`; section lain → 404
  - `/gmti/map` → `/spatial`
  - `/katalog/hotel` → `/gpci/hotel`
  - `/readiness` → `/gci`

### 5.5 Quirk dan bug yang terlihat di aplikasi Next.js

Bawaan **[K-10]**: **tiru persis**. Hanya **P1–P5** yang diperbaiki; **P6 tetap ditiru** dan
dicatat. "Pengecualian paritas" di seluruh dokumen berarti P1–P5.

| # | Di Next.js | Di portal | Alasan |
|---|---|---|---|
| P1 | Golf menampilkan teks literal `home.vol2_kicker` | tampilkan `LAPANGAN GOLF` | jelas salah ketik kunci |
| P2 | Tombol "Verifikasi sumber" (direktori restoran) memanggil endpoint yang tidak ada dan selalu gagal | tombol dan tautannya disembunyikan | memanggil endpoint yang tidak ada |
| P3 | Isi `/docs` menjelaskan API lama | tampilan sama, isi = API Laravel | isi basi |
| P4 | Beranda memakai angka beku | angka dari Data API (`/v1/beranda/ringkasan`) | angka beku tidak benar lagi; selisihnya di-whitelist di uji paritas |
| P5 | `/scraped-hotels` kosong | halaman `/scraped-hotels` membaca data hasil scraping terakhir; `/spatial` tidak berubah | halaman tidak berguna bila kosong |
| P6 | `/spatial` memuat titik di luar Indonesia | **tiru** (tidak diperbaiki) | butuh keputusan data, bukan UI |

## 6. Oracle 19c (data milik app saja)

Tabel memakai nama huruf besar, ≤ 30 karakter supaya aman untuk tooling lama, dan **tanpa
tipe BOOLEAN** (pakai `NUMBER(1)`). JSON disimpan di `CLOB` dengan `CHECK (… IS JSON)`.

| Tabel | Isi |
|---|---|
| `USERS` | akun layanan (`frontend`, `admin`). Tanpa password login; nama, email, dibuat_pada |
| `PERSONAL_ACCESS_TOKENS` | Sanctum |
| `LOG_HISTORY` | §4.5. Indeks (`MODUL`, `DIBUAT_PADA`), (`REQUEST_ID`) |
| `JOB_RUNS` | §4.5 |
| `SNAPSHOT` | §4.6. PK `KUNCI` (VARCHAR2 200) |
| `CACHE`, `CACHE_LOCKS` | store cache Laravel |
| `MIGRATIONS` | Laravel |

- **Nama.** Migration memakai nama huruf kecil tanpa kutip, sehingga Oracle menyimpannya huruf
  besar. Jangan pernah memakai identifier berkutip.
- **Kunci.** Ikuti bawaan yajra (sequence + trigger) untuk kolom `id()`. Jangan campur dengan
  `IDENTITY`. Dicatat di ADR.
- **Dump SQL** (syarat brief). `php artisan schema:dump` **tidak** mendukung Oracle, jadi
  `scripts/oracle-dump.sh` memakai `DBMS_METADATA.GET_DDL` untuk tabel, indeks, sequence, dan
  trigger milik skema app, lalu menulis `backend/database/oracle/portal-ddl.sql`. Seed akun
  layanan ditulis sebagai `portal-seed.sql` tanpa token. CI memeriksa dump bisa diterapkan ke
  skema kosong.
- **Dev/CI:** `gvenzl/oracle-xe:18-slim`, versi gratis yang paling dekat dengan 19c, karena
  image 19c resmi butuh login Oracle. Satu job CI menjalankan migration di
  `gvenzl/oracle-xe:21-slim` agar kompatibilitas maju terlihat. Tidak ada fitur di atas 19c,
  dijaga `scripts/cek-oracle-terlarang.sh`: `BOOLEAN`, `JSON` sebagai tipe kolom,
  `IF [NOT] EXISTS`, `SQL_MACRO`.

## 7. Paritas: definisi "mirip/persis" yang bisa diuji

Suite Playwright `tests/parity/` (repo frontend) membuka **setiap rute** di dua tempat, yaitu
`https://dispar.rantai.dev` dan portal (lokal atau staging), pada waktu yang sama:

1. **Visual.** Tangkapan layar halaman penuh pada lebar 1440×900 dan 390×844, setelah font dan
   chart selesai dirender. Area dinamis (tile peta, kursor) di-mask.
   - Ambang beda piksel ≤ **2%** per halaman.
   - Halaman dengan peta penuh (`/spatial`) diukur pada panel UI saja. Iframe Google Maps di-mask.
   - Pengecualian yang diizinkan hanya P1–P5. Masing-masing punya mask atau catatan di suite.
   - Dijalankan **sesudah `portal:sinkron` hari itu** (setelah 11:00 WIB); sebelum itu data
     portal dan produksi bisa berbeda hari.
   - Paritas dijalankan **lokal**, tidak di CI, karena butuh produksi dan Data API sungguhan.
     CI menjalankan e2e melawan Data API palsu (fixture-server).
2. **Angka.** Semua teks angka di DOM (KPI, label tabel, judul) dibandingkan sebagai himpunan.
   Harus identik, kecuali yang di-whitelist P4.
3. **Interaksi.** Untuk tiap filter, toggle, tab, cari, ekspor, dan expand chart di Next.js,
   ada skenario e2e yang sama di portal.

Laporan paritas (HTML Playwright + ringkasan Markdown) masuk ke `docs/paritas/`.

## 8. Dokumen yang wajib diserahkan

Disimpan di `docs/` repo service sebagai Markdown + Mermaid, lalu diekspor ke PDF/DOCX:

| Dokumen | Isi | Sumber |
|---|---|---|
| Data diagram | ERD Oracle (§6); diagram alir data lakehouse → Data API → Laravel → Nuxt; kamus data per endpoint | migration + OpenAPI |
| Flowchart | satu per fitur (alur request, cache/snapshot, error); satu untuk `portal:sinkron`; satu untuk autentikasi | kode |
| Unit testing | daftar skenario per fitur (ID, deskripsi, berkas tes, status), laporan JUnit + cakupan | Pest + Vitest + Playwright |
| Manual book | panduan pengguna per halaman dengan tangkapan layar, panduan admin (token, log, job), panduan operasi (deploy, env, cron, pemulihan) | tangkapan otomatis |
| Dokumentasi API | Swagger UI Laravel (`/docs/api`) + `openapi.json` yang dibekukan per rilis + halaman `/docs` di Nuxt | scramble |
| Data API (pelengkap) | OpenAPI Data API dan daftar skenario tesnya, karena portal bergantung padanya | pengelola Data API |

ADR juga mencatat **tafsiran** atas dua butir brief yang belum bisa dikonfirmasi ke klien,
yaitu "microservice" dan "log history per modul", supaya mudah disesuaikan.

## 9. Repo dan alur kerja

- Dua repo GitLab: `kskpsi/service-data-statistik` (backend, dokumen, paket deploy kedua repo)
  dan `kskpsi/front-end-data-statistik` (frontend). Alasannya di
  `docs/adr/0001-arsitektur.md` (*Pemisahan repo*); pengaturan CI di `docs/ci-gitlab.md`.
- CI per repo (`.gitlab-ci.yml`). Service: Pest dengan Oracle XE, migrasi XE 21, dump Oracle,
  image. Frontend: ESLint, typecheck, Vitest, image, dan e2e yang meng-clone repo service.
- Pesan commit dan dokumen dalam Bahasa Indonesia, bentuk `type(scope): …`.
- `deploy/` berisi Dockerfile backend (php-fpm + nginx + Instant Client), `compose.yaml`
  contoh, dan env contoh berisi placeholder saja; Dockerfile frontend ada di akar repo
  frontend. Paket ini netral: container atau bare metal.
- **Tidak ada secret di repo mana pun.** Token Data API hanya ada di env server dan diserahkan
  langsung oleh pengelola Data API.

---

# Bagian B — Jakpar AI

Asisten data **Jakpar AI** di portal: pengguna bertanya dalam bahasa sehari-hari dan mendapat
jawaban, langkah kueri, tabel, dan grafik yang sama dengan Jakpar AI di `dispar.rantai.dev`.

Keputusan dasar:

- Agen berjalan di **Data API**, bukan di Laravel.
- **Dua mode LLM, satu agen**: `dataapi` memakai LLM dan kunci pengelola Data API; `mandiri`
  memakai LLM dan kunci milik Dinas yang diatur di `.env` Laravel. Kedua mode menjalankan kode,
  alat, dan prompt yang sama (§3.5).
- Cakupan: **halaman `/ai` + dock** di halaman lain.

**Arti "sama dengan yang tayang".** Fungsi dan tampilan sama: alat, prompt, jenis grafik, alur
langkah, halaman `/ai`, dan dock. Isi jawaban tidak pernah persis sama karena LLM tidak
deterministik. Mode `mandiri` bergantung pada model pilihan Dinas, yang wajib
OpenAI-compatible dan mendukung *tool calling*.

## 1. Tujuan dan batas

**Di dalam cakupan:**

- Data API: endpoint agen (`/v1/ai/*`): agen, penjaga SQL, peta data, klien LLM.
- Laravel: fitur `Ai` yang meneruskan aliran respons, membatasi laju, dan mencatat log history.
- Nuxt: layer `ai` berisi halaman `/ai`, dock, komposer, daftar pesan, render grafik dan tabel;
  item nav "Jakpar AI".
- Tes di ketiga lapis dan pembaruan dokumen serah terima (§8).

**Di luar cakupan:** riwayat percakapan di server. Riwayat hanya ada di memori tab browser.

## 2. Arsitektur

```
Browser ──POST /_api/ai/chat──▶ Nuxt (proxy, sisipkan token frontend)
        ──POST /api/v1/ai/chat──▶ Laravel (throttle, LOG_HISTORY, StreamedResponse)
        ──POST /v1/ai/chat──▶ Data API (agen)
                               ├─▶ LLM OpenAI-compatible
                               │     dataapi: LLM dan kunci pengelola Data API
                               │     mandiri: endpoint + kunci Dinas (dikirim Laravel per request)
                               └─▶ lakehouse (akun read-only, hanya tabel bersih dan mart)
```

- Aliran respons berupa **NDJSON**, satu event per baris:
  `status | step | step_done | chart | answer | done | error | ping`.
  Tiap lapis meneruskan baris apa adanya tanpa menampung seluruh respons.
- `ping` dikirim setiap 15 detik selama agen berpikir, supaya proxy di rantai tidak memutus
  koneksi yang diam.
- SQL bebas **tidak pernah keluar dari server Data API**, begitu pula kunci LLM pengelola.
  Laravel dan Nuxt hanya melihat pertanyaan dan hasil. Di mode `mandiri`, kunci Dinas lewat
  Data API untuk satu percakapan saja dan tidak disimpan maupun dicatat (§3.5).
- Akun basis data Data API read-only dan dibatasi waktu serta jumlah baris; ini lapis kedua di
  bawah penjaga SQL.

## 3. Data API

### 3.1 Struktur

Fitur `ai` di Data API: router (`POST /v1/ai/chat` aliran, `GET /v1/ai/status`), agen (loop
alat paling banyak 10 putaran, hasil alat ≤ 8.000 karakter, riwayat 12 pesan, prompt mode
`ask`/`bi`), penjaga SQL (satu statement SELECT/WITH, hanya tabel bersih dan mart, tanpa
table function/SETTINGS/FORMAT, dibungkus `LIMIT`), peta data (katalog + statistik kolom,
cache 30 menit), dan klien LLM (`/chat/completions`, ulang pada 408/409/429/5xx).

Jenis grafik: `bar hbar stacked line area pie scatter treemap kpi table`.

### 3.2 Kontrak

`POST /v1/ai/chat`, dengan token Bearer klien seperti endpoint lain:

```json
{ "mode": "ask" | "bi", "messages": [{ "role": "user" | "assistant", "content": "…", "queries": ["…"] }], "session": "…" }
```

- Validasi: `content` dan tiap entri `queries` dipotong 4.000 karakter, `queries` ≤ 4, pesan
  terakhir harus pertanyaan user (bila tidak: 400 berformat galat Data API), `session` hanya
  `[\w-]{1,64}`.
- Respons `200 application/x-ndjson`. Galat setelah aliran dimulai dikirim sebagai event
  `{"type":"error","message":…}`, bukan kode HTTP.
- `GET /v1/ai/status` → `{ "data": { "model": "…", "configured": true|false, "mode": "dataapi"|"mandiri" } }`.
  Kunci tidak pernah dikirim balik.
- Pemutusan koneksi oleh klien membatalkan panggilan LLM dan kueri berikutnya.

### 3.3 Batas biaya **[J-1]**

Selain batas per IP di Laravel (§4), Data API memasang batas per **klien token**:

- paling banyak 4 percakapan berjalan bersamaan per klien, di kedua mode; selebihnya `429`;
- paling banyak 300 pertanyaan per klien per hari (WIB), **hanya mode `dataapi`**; selebihnya
  `429` dengan pesan "kuota harian Jakpar AI habis". Di mode `mandiri` tagihan LLM milik Dinas,
  jadi kuota harian tidak berlaku.

Penghitung ada di memori proses Data API; proses dimulai ulang berarti hitungan hari itu nol.

### 3.4 Konfigurasi

- Kunci LLM mode `dataapi` hanya ada di env server Data API, **tidak pernah di repo**.
- Tanpa kunci: `status.configured=false` dan `chat` menjawab 503 `AI_TIDAK_DIKONFIGURASI`.

### 3.5 Mode `mandiri`: LLM milik klien

Laravel menyertakan tiga header pada `POST /v1/ai/chat` dan `GET /v1/ai/status`:
`X-LLM-URL`, `X-LLM-Model`, dan `X-LLM-Key`. Tanpa ketiganya berarti mode `dataapi`. Bila hanya
sebagian yang terkirim, responsnya 400.

Aturan di Data API:

- **Hanya klien token yang didaftarkan pengelola** sebagai klien mode mandiri yang boleh
  mengirim header ini; klien lain mendapat 403 `AI_MANDIRI_DITOLAK`.
- **Cegah SSRF**: URL dari klien tidak boleh dipakai untuk menjangkau jaringan dalam. URL wajib
  `https`, dan setiap alamat hasil resolusi DNS harus publik: bukan loopback, privat,
  link-local, CGNAT, atau multicast, baik IPv4 maupun IPv6. Koneksi dibuat ke alamat yang sudah
  diperiksa itu, dan redirect tidak diikuti. Bila syarat ini tidak terpenuhi, responsnya 400
  `LLM_URL_DITOLAK`.
- **Kunci hanya hidup selama satu request**: tidak disimpan, tidak masuk cache, dan tidak
  dicatat. Log akses tidak memuat header `X-LLM-*`. Pesan galat dari LLM disaring dulu sebelum
  diteruskan sebagai event `error`, supaya kunci tidak ikut terbawa.
- Jalur agen, alat, prompt, dan penjaga SQL sama persis dengan mode `dataapi`. Yang berganti
  hanya URL, model, dan kunci.
- `GET /v1/ai/status` di mode `mandiri` menjawab `configured=true` dan `mode="mandiri"`.
  Model diambil dari header, dan tidak ada panggilan ke LLM untuk mengujinya.

## 4. Laravel (`backend/app/Features/Ai/`)

- `POST /api/v1/ai/chat`. Body divalidasi ulang dengan batas yang sama seperti §3.2, maksimal
  64 KB. Request diteruskan ke Data API lewat `DataApiStream`, lalu dikembalikan sebagai
  `StreamedResponse` NDJSON dengan `flush()` per baris.
- `GET /api/v1/ai/status`. Respons diteruskan dari Data API, cache 60 detik.
- **Throttle `ai` per IP [J-2]: 6 pertanyaan per menit dan 60 per hari** (`AI_BATAS_PER_MENIT`,
  `AI_BATAS_PER_HARI`). Ini terpisah dari `throttle:api`; galatnya `429` dengan format galat
  portal. Berlaku di kedua mode.
- **Tanpa snapshot**: jawaban AI tidak disimpan ke Oracle. Bila Data API mati, responsnya 503
  `UPSTREAM_UNAVAILABLE`.
- **LOG_HISTORY** modul `ai`, aksi `chat`, berisi mode, jumlah pesan, status akhir
  (`done`/`error`/`putus`), jumlah langkah, dan durasi. **Teks pertanyaan dan jawaban tidak
  dicatat [J-3].**
- **Saklar mode** di `.env` backend: `AI_MODE=dataapi|mandiri` (bawaan `dataapi`). Untuk
  `mandiri`, isi juga `AI_LLM_URL`, `AI_LLM_MODEL`, dan `AI_LLM_KEY`, lalu Laravel mengirimnya
  sebagai header §3.5. Bila `mandiri` tapi salah satu nilai kosong, `status` menjawab
  `configured=false` tanpa memanggil Data API, dan `chat` menjawab 503
  `AI_TIDAK_DIKONFIGURASI`. Kunci tidak pernah masuk log Laravel atau LOG_HISTORY. Mengganti
  mode cukup dengan mengubah `.env`; halaman pengaturan admin tidak dibuat **[J-7]**.
- `deploy/backend/nginx.conf`: lokasi `/api/v1/ai/chat` memakai `fastcgi_buffering off` dan
  `fastcgi_read_timeout 300s`, sama seperti ekspor.

## 5. Frontend Nuxt (`layers/ai/`)

- **Proxy `/_api`** hanya menerima GET/HEAD, dengan satu pengecualian: `POST /_api/ai/chat`
  dengan body ≤ 64 KB. Body diteruskan, lalu respons dialirkan tanpa buffer. Metode lain untuk
  rute lain 405.
- Layer `layers/ai/`:
  - `pages/ai.vue`: halaman penuh dengan saran pertanyaan dan mode Tanya/BI;
  - `components/`: dock, komposer, pesan, mini-markdown, grafik dari spesifikasi grafik (pakai
    `vue-echarts`), tabel hasil, unduh;
  - `composables/useAi.ts`: membaca aliran NDJSON, menyimpan state percakapan per tab, dan
    menghentikan aliran lewat `AbortController`.
- `ai.css` disalin byte-per-byte, mengikuti aturan paritas Bagian A §5.4. Ikon memakai
  `lucide-vue-next`.
- **Nav**: item "Jakpar AI" (`/ai`). Dock dipasang di layout, tetapi disembunyikan di `/ai`.
- Pesan "LLM belum dikonfigurasi" muncul bila `status.configured=false`. Galat 429 tampil
  sebagai pesan yang ramah di percakapan.

## 6. Paritas

Jawaban LLM tidak deterministik, jadi paritas jawaban tidak diuji.

- **Visual**: `/ai` keadaan kosong (1440 dan 390), dock tertutup dan terbuka di satu halaman
  lain.
- **Render event**: satu rekaman NDJSON nyata diputar ke kedua sisi; yang dibandingkan adalah
  hasil render langkah, tabel, grafik, dan jawaban dari event yang sama.

## 7. Tes

| Lapis | Yang diuji |
|---|---|
| Data API (pytest) | penjaga SQL (komentar, string, skema terlarang, table function, multi-statement); loop agen dengan LLM palsu; batas §3.3; validasi body; `status` tanpa kunci; mode `mandiri`: klien tak terdaftar 403, header sebagian 400, URL `http`/loopback/privat/IPv6 lokal/redirect ditolak, kunci tidak muncul di log maupun event `error` |
| Laravel (Pest) | aliran diteruskan per baris; throttle 6/menit dan 60/hari; LOG_HISTORY tanpa teks; 503 saat Data API mati; 401 tanpa token; body > 64 KB ditolak; `AI_MODE=mandiri` mengirim header §3.5, `dataapi` tidak; `mandiri` tanpa kunci → `configured=false`/503; kunci tidak ada di log |
| Nuxt (Vitest) | parser NDJSON (baris terpotong antar-chunk, `ping` diabaikan); `useAi` (status, langkah, grafik, error, batal); proxy: POST hanya untuk `ai/chat` |
| e2e (Playwright) | fixture-server memutar NDJSON terekam: kirim pertanyaan, langkah tampil, grafik muncul, tombol berhenti, nav ke `/ai` menyembunyikan dock |

Fixture-server (`tools/fixture-server/`) punya rekaman `POST /v1/ai/chat` dan
`GET /v1/ai/status`, sehingga CI tidak memanggil LLM.

## 8. Dokumen yang diperbarui

- OpenAPI Data API dan OpenAPI Laravel;
- skenario dan unit testing (modul AI);
- data diagram (alur aliran);
- manual book pengguna (cara bertanya, batas harian);
- panduan deploy (nginx, cara memilih mode `dataapi`/`mandiri`, syarat model:
  OpenAI-compatible dengan *tool calling*).

## 9. Keputusan

| Kode | Bawaan | Alternatif |
|---|---|---|
| J-1 | Data API: 4 serentak, 300 per hari per klien | angka lain; atau tanpa batas harian |
| J-2 | Laravel: 6 per menit, 60 per hari per IP | angka lain |
| J-3 | LOG_HISTORY tanpa teks pertanyaan | catat teks (pertimbangkan data pribadi pengguna) |
| J-4 | Model dan provider sama dengan Jakpar AI yang tayang | model khusus portal |
| J-5 | Mode BI ikut di-port | hanya mode Tanya |
| J-7 | Mode dipilih lewat `.env` Laravel | halaman pengaturan admin di portal |
| J-8 | Mode `mandiri` hanya untuk klien token yang didaftarkan pengelola | semua klien token |
