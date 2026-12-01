<!-- Berkas ini DIHASILKAN scripts/dokumen/bangun.py. Jangan diedit tangan. -->

# Unit testing portal

Gabungan semua `docs/skenario/*.md`. Satu tes per ID; nama tes diawali ID-nya. Kolom *Berkas*
dicari dari isi `backend/tests` repo ini dan `tests/` repo front-end-data-statistik; kolom *Status* dari laporan JUnit terakhir
(CI menyimpannya sebagai artefak; salin ke lokasi di bawah, atau set `JUNIT=a.xml,b.xml`, lalu
jalankan ulang `scripts/ekspor-dokumen.sh`). Paritas (`*-P*`) hanya dijalankan lokal melawan
produksi (SPEC §7), jadi statusnya tidak ada di laporan CI.

Asal laporan: run **lokal**, bukan CI: laporan terbaru 2026-12-01 12:17 UTC, checkout service `01d17c5` dan frontend `01d17c5` ditambah perubahan backend/frontend yang belum di-commit.

## Laporan JUnit

| Suite | Berkas | Waktu | Lulus | Gagal | Dilewati | Total |
|---|---|---|---|---|---|---|
| Pest | `backend/storage/logs/pest-junit.xml` | 2026-12-01 07:10 UTC | 295 | 0 | 0 | 295 |
| Vitest | `front-end-data-statistik/test-results/vitest-junit.xml` | belum ada laporan | | | | |
| Playwright e2e | `front-end-data-statistik/test-results/e2e-junit.xml` | 2026-12-01 12:17 UTC | 114 | 0 | 0 | 114 |

## Cakupan

| Bagian | Cakupan | Waktu laporan |
|---|---|---|
| Backend (Pest, clover) | 96.4% baris/pernyataan (878/911), 94.4% method (253/268) | 2026-12-01 07:10 UTC |
| Frontend (Vitest, json-summary) | belum ada laporan (`front-end-data-statistik/coverage/coverage-summary.json`) | |

Cakupan backend dari Pest (pcov, `app/`); cakupan frontend dari Vitest saja (`app/`, `layers/`,
`server/`). E2E Playwright tidak diukur cakupannya.

## Ringkasan per fitur

| Fitur (`docs/skenario/…`) | Skenario |
|---|---|
| `ai.md` | 36 |
| `atlas.md` | 35 |
| `dashboard.md` | 31 |
| `dataset.md` | 48 |
| `gmti.md` | 31 |
| `indikator.md` | 29 |
| `sistem.md` | 24 |
| **Total** | **234** |

## Fitur `ai`

### Backend — Pest Feature (`backend/tests/Feature/Ai`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| AI-B01 | Aliran NDJSON dari Data API diteruskan apa adanya, satu baris per tulis, termasuk `ping` | `backend/tests/Feature/Ai/AiChatTest.php` | belum dijalankan |
| AI-B02 | Body tervalidasi diteruskan: isi dipotong 4.000 karakter, `queries` maksimal 4, tanpa header `X-LLM-*` di mode `dataapi` | `backend/tests/Feature/Ai/AiChatTest.php` | belum dijalankan |
| AI-B03 | Mode `mandiri` mengirim `X-LLM-URL`, `X-LLM-Model`, dan `X-LLM-Key` dari konfigurasi | `backend/tests/Feature/Ai/AiChatTest.php` | belum dijalankan |
| AI-B04 | Mode `mandiri` dengan konfigurasi tidak lengkap → 503 `AI_TIDAK_DIKONFIGURASI` tanpa memanggil Data API | `backend/tests/Feature/Ai/AiChatTest.php` | belum dijalankan |
| AI-B05 | Body tidak valid → 422 `INVALID_PARAM` tanpa memanggil Data API | `backend/tests/Feature/Ai/AiChatTest.php` | belum dijalankan |
| AI-B06 | Body di atas 64 KB → 413 `TOO_LARGE` | `backend/tests/Feature/Ai/AiChatTest.php` | belum dijalankan |
| AI-B07 | Galat Data API sebelum aliran (400/403/429/503) diteruskan dengan status, kode, dan pesannya | `backend/tests/Feature/Ai/AiChatTest.php` | belum dijalankan |
| AI-B08 | Data API tidak terjangkau → 503 `UPSTREAM_UNAVAILABLE` | `backend/tests/Feature/Ai/AiChatTest.php` | belum dijalankan |
| AI-B09 | Tanpa token → 401 | `backend/tests/Feature/Ai/AiChatTest.php` | belum dijalankan |
| AI-B10 | Throttle `ai`: pertanyaan ke-7 dalam semenit → 429 per IP; IP lain tidak terpengaruh | `backend/tests/Feature/Ai/AiChatTest.php` | belum dijalankan |
| AI-B11 | Throttle `ai`: pertanyaan ke-61 dalam sehari → 429 walau batas per menit belum habis | `backend/tests/Feature/Ai/AiChatTest.php` | belum dijalankan |
| AI-B12 | LOG_HISTORY modul `ai` mencatat mode, jumlah pesan, status akhir, dan jumlah langkah, tanpa teks | `backend/tests/Feature/Ai/AiChatTest.php` | belum dijalankan |
| AI-B13 | Kunci LLM mode `mandiri` tidak muncul di log Laravel, LOG_HISTORY, maupun respons | `backend/tests/Feature/Ai/AiChatTest.php` | belum dijalankan |
| AI-B14 | Status mode `dataapi` diteruskan dalam envelope dan di-cache 60 detik | `backend/tests/Feature/Ai/AiStatusTest.php` | belum dijalankan |
| AI-B15 | Status mode `mandiri` lengkap mengirim header `X-LLM-*` | `backend/tests/Feature/Ai/AiStatusTest.php` | belum dijalankan |
| AI-B16 | Status mode `mandiri` tanpa kunci → `configured=false` tanpa memanggil Data API | `backend/tests/Feature/Ai/AiStatusTest.php` | belum dijalankan |
| AI-B17 | Status tanpa token → 401 dan tidak terkena throttle `ai` | `backend/tests/Feature/Ai/AiStatusTest.php` | belum dijalankan |
| AI-B18 | `AI_MODE` dinormalkan (huruf besar/kecil, spasi); nilai tak dikenal → `AI_TIDAK_DIKONFIGURASI`, tidak jatuh ke mode `dataapi` | `backend/tests/Feature/Ai/AiChatTest.php` | belum dijalankan |

### Frontend — Vitest (`front-end-data-statistik/tests/{unit,nuxt}/ai.spec.ts`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| AI-F01 | `bacaNdjson`: baris terpotong antar-chunk, beberapa baris per chunk, `ping` dibuang, UTF-8 terbelah tetap utuh | `front-end-data-statistik/tests/unit/ai.spec.ts` | belum dijalankan |
| AI-F02 | `renderMd` sama dengan v2; HTML dari LLM di-escape; tautan selain http(s)/jalur internal tanpa `href` | `front-end-data-statistik/tests/unit/ai.spec.ts` | belum dijalankan |
| AI-F03 | Satu-satunya `v-html` di layer `ai` memasang keluaran `renderMd` | `front-end-data-statistik/tests/unit/ai.spec.ts` | belum dijalankan |
| AI-F04 | `parseSegments`: markdown, blok ```` ```ui ````, blok rusak, dan blok yang belum selesai | `front-end-data-statistik/tests/unit/ai.spec.ts` | belum dijalankan |
| AI-F05 | `opsiSpecChart`: 10 `ChartKind` sama dengan v2, pivot series, format angka, CSV unduhan | `front-end-data-statistik/tests/unit/ai.spec.ts` | belum dijalankan |
| AI-F06 | `useAi`: status model, event berurutan sampai `done`, galat, 429 ramah, 503 `AI_TIDAK_DIKONFIGURASI`, tombol berhenti | `front-end-data-statistik/tests/nuxt/ai.spec.ts` | belum dijalankan |
| AI-F07 | `AiSpecChart` merender setiap `ChartKind`; tombol Lihat SQL dan Unduh CSV; tata letak `ChartBoard` | `front-end-data-statistik/tests/nuxt/ai.spec.ts` | belum dijalankan |
| AI-F08 | `AiGenerativeMessage`: markdown + komponen ```` ```ui ```` tanpa HTML/skrip dari LLM; blok belum selesai saat streaming | `front-end-data-statistik/tests/nuxt/ai.spec.ts` | belum dijalankan |
| AI-F09 | `AiMessages`: langkah kerja (badge baris, SQL + tabel hasil), catatan angka, dan galat | `front-end-data-statistik/tests/nuxt/ai.spec.ts` | belum dijalankan |
| AI-F10 | Halaman `/ai` (saran per mode, LLM belum dikonfigurasi) dan dock (tersembunyi di `/ai`, membuka panel di halaman lain) | `front-end-data-statistik/tests/nuxt/ai.spec.ts` | belum dijalankan |

### E2E — Playwright (`front-end-data-statistik/tests/e2e/ai.spec.ts`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| AI-E01 | `/ai`: status model, langkah muncul bertahap, grafik, tabel, dan jawaban | `front-end-data-statistik/tests/e2e/ai.spec.ts` | lulus |
| AI-E02 | Tombol berhenti menghentikan aliran | `front-end-data-statistik/tests/e2e/ai.spec.ts` | lulus |
| AI-E03 | Dock tampil di halaman lain dan menjawab di panel; nav Jakpar AI menyembunyikannya | `front-end-data-statistik/tests/e2e/ai.spec.ts` | lulus |
| AI-E04 | Batas laju (429) tampil sebagai pesan ramah di percakapan | `front-end-data-statistik/tests/e2e/ai.spec.ts` | lulus |

### Paritas (`front-end-data-statistik/tests/parity/ai.spec.ts`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| AI-P01 | `/ai` keadaan kosong | `front-end-data-statistik/tests/parity/ai.spec.ts` | paritas, lokal |
| AI-P02 | `/ai` render rekaman (langkah, grafik, jawaban) — rekaman yang sama di kedua sisi | `front-end-data-statistik/tests/parity/ai.spec.ts` | paritas, lokal |
| AI-P03 | dock tertutup (halaman 404) | `front-end-data-statistik/tests/parity/ai.spec.ts` | paritas, lokal |
| AI-P04 | dock terbuka (halaman 404) | `front-end-data-statistik/tests/parity/ai.spec.ts` | paritas, lokal |

## Fitur `atlas`

### Backend — Pest Feature (`backend/tests/Feature/Atlas`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| AT-B01 | Enam endpoint KONTRAK §2.4 (+ pertunjukan `tahun=2025`) diteruskan dengan `data` byte-identik | `backend/tests/Feature/Atlas/AtlasTest.php` | lulus |
| AT-B02 | Kelas T: request kedua dari snapshot; pertunjukan per tahun punya snapshot sendiri | `backend/tests/Feature/Atlas/AtlasTest.php` | lulus |
| AT-B03 | `tahun` bukan `YYYY` → 422 tanpa memanggil Data API | `backend/tests/Feature/Atlas/AtlasTest.php` | lulus |
| AT-B04 | Data API mati tanpa snapshot → 503 `UPSTREAM_UNAVAILABLE`, satu percobaan | `backend/tests/Feature/Atlas/AtlasTest.php` | lulus |
| AT-B05 | LOG_HISTORY modul `atlas`, aksi = nama rute | `backend/tests/Feature/Atlas/AtlasTest.php` | lulus |
| AT-B06 | Tanpa token → 401 | `backend/tests/Feature/Atlas/AtlasTest.php` | lulus |

### E2E — Playwright (`front-end-data-statistik/tests/e2e/atlas.spec.ts`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| AT-E01 | Restoran GCI: filter tier, paging "Muat N lagi", cari kosong → "Tidak ada entri…" | `front-end-data-statistik/tests/e2e/atlas.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |
| AT-E02 | Restoran GCI: ekspor CSV/XLSX — nama `data-restoran-GCI-…`, 13 kolom, baris = hanya ber-rating | `front-end-data-statistik/tests/e2e/atlas.spec.ts`<br>`front-end-data-statistik/tests/parity/ekspor.spec.ts` | lulus |
| AT-E03 | Direktori: tombol EN, bahasa + mode daftar bertahan setelah reload, cari, ekspor XLS; tanpa tombol Verifikasi (P2) | `front-end-data-statistik/tests/e2e/atlas.spec.ts`<br>`front-end-data-statistik/tests/parity/ekspor.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |
| AT-E04 | Golf: kicker `LAPANGAN GOLF` (P1), 14 pin, filter Driving Range, pilih kartu, ekspor CSV | `front-end-data-statistik/tests/e2e/atlas.spec.ts`<br>`front-end-data-statistik/tests/parity/ekspor.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |
| AT-E05 | Suvenir: relevansi bawaan 35/67, "Semua", mode tabel, ekspor XLSX | `front-end-data-statistik/tests/e2e/atlas.spec.ts`<br>`front-end-data-statistik/tests/parity/ekspor.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |
| AT-E06 | Hotel dan pertunjukan merender data | `front-end-data-statistik/tests/e2e/atlas.spec.ts` | lulus |

### Paritas (`front-end-data-statistik/tests/parity/atlas.spec.ts`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| AT-P01 | `/gci/pariwisata/restoran-gci` | `front-end-data-statistik/tests/parity/atlas.spec.ts` | paritas, lokal |
| AT-P02 | `/gci/pariwisata/direktori-restoran` — P2: bilah verifikasi + kolom footer; layar pertama | `front-end-data-statistik/tests/parity/atlas.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| AT-P03 | `/gpci/lapangan-golf` — P1: kicker; tile peta | `front-end-data-statistik/tests/parity/atlas.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| AT-P04 | `/gpci/toko-suvenir` — iframe Maps | `front-end-data-statistik/tests/parity/atlas.spec.ts` | paritas, lokal |
| AT-P05 | `/gpci/hotel` | `front-end-data-statistik/tests/parity/atlas.spec.ts` | paritas, lokal |
| AT-P06 | `/gci/pariwisata/pertunjukan-budaya` — tile peta, iframe | `front-end-data-statistik/tests/parity/atlas.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P06 | `/gci/pariwisata/restoran-gci` — filter tier Cafe (AT-E01) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P07 | `/gci/pariwisata/direktori-restoran` — bahasa EN (AT-E03); P2, layar pertama | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P17 | `/gci/pariwisata/restoran-gci` — paging Muat lagi (AT-E01) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P18 | `/gci/pariwisata/restoran-gci` — cari tanpa hasil (AT-E01) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P19 | `/gci/pariwisata/direktori-restoran` — mode daftar (AT-E03); P2, layar pertama | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P20 | `/gci/pariwisata/direktori-restoran` — cari Toscana (AT-E03); P2, layar pertama | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P21 | `/gpci/lapangan-golf` — Driving Range + pilih kartu (AT-E04); P1 | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P22 | `/gpci/toko-suvenir` — Semua + mode tabel (AT-E05) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P23 | `/gci/pariwisata/pertunjukan-budaya` — tahun 2025 (pilihan UI: Semua/2025/2026) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P24 | `/gci/pariwisata/pertunjukan-budaya` — tahun 2026 | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| EK-P01 | `/gci/pariwisata/restoran-gci` — isi ekspor CSV (AT-E02) | `front-end-data-statistik/tests/parity/ekspor.spec.ts` | paritas, lokal |
| EK-P02 | `/gci/pariwisata/restoran-gci` — isi ekspor XLSX (AT-E02) | `front-end-data-statistik/tests/parity/ekspor.spec.ts` | paritas, lokal |
| EK-P03 | `/gci/pariwisata/direktori-restoran` — isi ekspor XLS (AT-E03) | `front-end-data-statistik/tests/parity/ekspor.spec.ts` | paritas, lokal |
| EK-P04 | `/gpci/lapangan-golf` — isi ekspor CSV (AT-E04) | `front-end-data-statistik/tests/parity/ekspor.spec.ts` | paritas, lokal |
| EK-P05 | `/gpci/toko-suvenir` — isi ekspor XLSX (AT-E05) | `front-end-data-statistik/tests/parity/ekspor.spec.ts` | paritas, lokal |
| EK-P06 | `/gpci/hotel` — isi ekspor XLSX | `front-end-data-statistik/tests/parity/ekspor.spec.ts` | paritas, lokal |
| EK-P07 | `/gci/pariwisata/pertunjukan-budaya` — isi ekspor XLSX | `front-end-data-statistik/tests/parity/ekspor.spec.ts` | paritas, lokal |

## Fitur `dashboard`

### Backend — Pest Feature (`backend/tests/Feature/Dashboard`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| DB-B01 | Ke-24 endpoint KONTRAK §2.2 (termasuk `tenaga-kerja/sebaran-dki`, revisi Dinas Nov 2026) diteruskan dengan `data` byte-identik (fixture rekaman) | `backend/tests/Feature/Dashboard/DashboardTest.php` | lulus |
| DB-B02 | Kelas T (mis. `lama-menginap/seri`) dari snapshot, kelas P (mis. `wisman/kebangsaan`) dari cache; urutan parameter tidak membuat entri ganda | `backend/tests/Feature/Dashboard/DashboardTest.php` | lulus |
| DB-B03 | Parameter di luar kontrak → 422 tanpa memanggil Data API (`tamu`/`jenis` wajib atau tak dikenal, tahun/periode salah bentuk, `top` > 50) | `backend/tests/Feature/Dashboard/DashboardTest.php` | lulus |
| DB-B04 | Data API mati → 503 `UPSTREAM_UNAVAILABLE` | `backend/tests/Feature/Dashboard/DashboardTest.php` | lulus |
| DB-B05 | LOG_HISTORY: modul `dashboard`, aksi = nama rute, sumber | `backend/tests/Feature/Dashboard/DashboardTest.php` | lulus |
| DB-B06 | Tanpa token → 401 | `backend/tests/Feature/Dashboard/DashboardTest.php` | lulus |
| DB-B07 | Parameter di luar kontrak endpoint (mis. `top` di pintu-masuk, `tahun` di destinasi/bulanan) tidak diteruskan ke Data API | `backend/tests/Feature/Dashboard/DashboardTest.php` | lulus |

### Frontend — Vitest (`front-end-data-statistik/tests/nuxt/dashboard.spec.ts`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| DB-F01 | `useDashboard`: kebangsaan selalu `top=8`; kota/destinasi kosong tidak dikirim | `front-end-data-statistik/tests/nuxt/dashboard.spec.ts` | belum dijalankan |

### E2E — Playwright (`front-end-data-statistik/tests/e2e/dashboard.spec.ts`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| DB-E01 | `/dashboard`: KPI ringkasan ("Rp 411 T", quirk Q3) dan kartu menu → PDRB ("Rp 410,6 T") | `front-end-data-statistik/tests/e2e/dashboard.spec.ts` | lulus |
| DB-E02 | Wisman: toggle tahun (kebangsaan + pintu masuk), pilih bulan (KPI bulan, pintu bulanan BPS), semester belum dirilis | `front-end-data-statistik/tests/e2e/dashboard.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |
| DB-E03 | Wisnus: filter kota tujuan | `front-end-data-statistik/tests/e2e/dashboard.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |
| DB-E04 | Tenaga kerja: pilih tahun subsektor | `front-end-data-statistik/tests/e2e/dashboard.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |
| DB-E05 | PDRB: toggle sebaran dan pertumbuhan dengan periode berbeda | `front-end-data-statistik/tests/e2e/dashboard.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |
| DB-E06 | Perbesar grafik: modal, Esc menutup | `front-end-data-statistik/tests/e2e/dashboard.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |
| DB-E07 | Tenaga kerja: grafik sebaran pelaku ekraf DKI (EKRAF Hub, "bukan jumlah tenaga kerja") di bawah grafik nasional; 5 tabel data sumber, dibuka berisi kolom Sumber Data paling kanan | `front-end-data-statistik/tests/e2e/dashboard.spec.ts` | lulus |

### Paritas (`front-end-data-statistik/tests/parity/dashboard.spec.ts`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| DB-P01 | `/dashboard` | `front-end-data-statistik/tests/parity/dashboard.spec.ts` | paritas, lokal |
| DB-P02 | `/dashboard/wisman` | `front-end-data-statistik/tests/parity/dashboard.spec.ts` | paritas, lokal |
| DB-P03 | `/dashboard/wisnus` | `front-end-data-statistik/tests/parity/dashboard.spec.ts` | paritas, lokal |
| DB-P04 | `/dashboard/tenaga-kerja` | `front-end-data-statistik/tests/parity/dashboard.spec.ts` | paritas, lokal |
| DB-P05 | `/dashboard/pdrb-ekraf` | `front-end-data-statistik/tests/parity/dashboard.spec.ts` | paritas, lokal |
| IX-P02 | `/dashboard/wisman` — tahun 2024 lalu bulan Mei (DB-E02) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P03 | `/dashboard/wisnus` — filter kota tujuan (DB-E03) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P04 | `/dashboard/tenaga-kerja` — tahun subsektor 2022 (DB-E04) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P05 | `/dashboard/pdrb-ekraf` — modal Perbesar grafik (DB-E06) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P15 | `/dashboard/pdrb-ekraf` — sebaran subsektor 2022 (DB-E05) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P16 | `/dashboard/wisman` — bulan 2025-03: pintu masuk semesteran (DB-E02) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P34 | `/dashboard/wisman` — modal Perbesar grafik pertama (WismanStat) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P35 | `/dashboard/wisman` — modal Perbesar "Per kelas hotel" (LosByClass; wisnus memakai komponen sama) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P36 | `/dashboard/wisman` — modal Perbesar "per destinasi" (DestinasiStat; wisnus memakai komponen sama) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P37 | `/dashboard/wisnus` — modal Perbesar grafik pertama (WisnusStat) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P38 | `/dashboard/tenaga-kerja` — modal Perbesar grafik pertama | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |

## Fitur `dataset`

### Backend — Pest Feature (`backend/tests/Feature/{Dataset,Beranda}`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| DS-B01 | Katalog (`tier=semua`, `tier=primer`) diteruskan: `data` byte-identik, `meta.source` ikut | `backend/tests/Feature/Dataset/DatasetTest.php` | lulus |
| DS-B02 | Katalog kelas T: request kedua dari snapshot, Data API dipanggil sekali | `backend/tests/Feature/Dataset/DatasetTest.php` | lulus |
| DS-B03 | Detail diteruskan; slug tak dikenal → 404 envelope `NOT_FOUND` | `backend/tests/Feature/Dataset/DatasetTest.php` | lulus |
| DS-B04 | Baris meneruskan `page`, `size`, `q`, `sort`; `f[]` → `f=` berulang | `backend/tests/Feature/Dataset/DatasetTest.php` | lulus |
| DS-B05 | Baris kelas P: request kedua dari cache (`meta.sumber = cache`), isi sama | `backend/tests/Feature/Dataset/DatasetTest.php` | lulus |
| DS-B06 | Filter tak valid: 400 `INVALID_FILTER` Data API diteruskan dan tidak di-cache | `backend/tests/Feature/Dataset/DatasetTest.php` | lulus |
| DS-B07 | Parameter di luar kontrak (size > 200, sort tanpa arah, agg/format tak dikenal, agregat tanpa x) → 422 tanpa memanggil Data API | `backend/tests/Feature/Dataset/DatasetTest.php` | lulus |
| DS-B08 | `halaman` = `{dataset, kolom, baris}` dari tiga panggilan; `meta.total` = baris Silver; slug tak dikenal → 404 tanpa memanggil kolom/baris | `backend/tests/Feature/Dataset/DatasetTest.php` | lulus |
| DS-B09 | Facet dan agregat diteruskan; agregat membawa filter | `backend/tests/Feature/Dataset/DatasetTest.php` | lulus |
| DS-B10 | Ekspor dialirkan byte-identik (BOM, CRLF), header `Content-Disposition` `-terfilter`, `X-Row-Count`, `X-Accel-Buffering: no`; LOG_HISTORY mencatat filter dan jumlah baris | `backend/tests/Feature/Dataset/DatasetTest.php` | lulus |
| DS-B11 | Ekspor di atas batas → 413 `TOO_LARGE` dalam envelope | `backend/tests/Feature/Dataset/DatasetTest.php` | lulus |
| DS-B12 | Data API mati → 503 `UPSTREAM_UNAVAILABLE` (katalog tanpa snapshot, baris, halaman) | `backend/tests/Feature/Dataset/DatasetTest.php` | lulus |
| DS-B13 | Tiap request tercatat: modul `dataset`, aksi = nama rute, `request_id` = `meta.request_id`, jumlah baris, sumber | `backend/tests/Feature/Dataset/DatasetTest.php` | lulus |
| DS-B14 | Tanpa token → 401 | `backend/tests/Feature/Dataset/DatasetTest.php` | lulus |
| BR-B01 | Ringkasan beranda diteruskan, request kedua dari snapshot | `backend/tests/Feature/Beranda/BerandaTest.php` | lulus |

### Frontend — Vitest (`front-end-data-statistik/tests/{unit,nuxt}`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| DS-F01 | `useDatasetBaris`: muat awal lewat `halaman`, halaman berikut lewat `baris` dengan `page = baris_dimuat / 50 + 1` | `front-end-data-statistik/tests/nuxt/dataset.spec.ts` | belum dijalankan |
| DS-F02 | `useDatasetBaris`: pencarian di-debounce 350 ms dan di-trim; ketikan beruntun hanya memicu satu request | `front-end-data-statistik/tests/nuxt/dataset.spec.ts` | belum dijalankan |
| DS-F03 | Serialisasi filter: `rowQueryParams` ↔ `parseRowQuery` bolak-balik (in berulang, range terbuka, sort, q) dan bentuk `f[]` untuk Laravel | `front-end-data-statistik/tests/unit/dataset.spec.ts` | belum dijalankan |
| DS-F04 | `useDatasetBaris`: jawaban usang (filter lama) dibuang | `front-end-data-statistik/tests/nuxt/dataset.spec.ts` | belum dijalankan |
| DS-F05 | `useDatasetBaris`: 404 → "Dataset belum tersedia di lakehouse", gagal jaringan → "Gagal memuat data" | `front-end-data-statistik/tests/nuxt/dataset.spec.ts` | belum dijalankan |
| DS-F06 | Chart builder: `isNumericCol`, `pickDefaultDim`, dan sanitasi preferensi `localStorage["dispar:dataset-charts:{slug}"]` sama dengan v2 | `front-end-data-statistik/tests/unit/dataset.spec.ts` | belum dijalankan |
| DS-F07 | `fmtPeriode`, `renderCell`/`fmtCell`, label chip filter (`Kebangsaan: 5 nilai`, rentang `…`) | `front-end-data-statistik/tests/unit/dataset.spec.ts` | belum dijalankan |
| DS-F08 | `/docs`: `endpoints.json` = hasil `scripts/docs-dari-openapi.ts` atas ekspor Scramble terbaru; rute `sistem/*` tidak ada | `front-end-data-statistik/tests/unit/dataset.spec.ts` | belum dijalankan |

### E2E — Playwright (`front-end-data-statistik/tests/e2e/dataset.spec.ts`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| DS-E01 | `/katalog`: cari mengurangi baris; kosong → "Tidak ada dataset yang cocok." | `front-end-data-statistik/tests/e2e/dataset.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |
| DS-E02 | `/katalog`: filter tier dan lapisan (Silver) | `front-end-data-statistik/tests/e2e/dataset.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |
| DS-E03 | `/sdi` → klik "Lihat data →" membuka detail S1 dengan hero, meta, dan tabel | `front-end-data-statistik/tests/e2e/dataset.spec.ts` | lulus |
| DS-E04 | Detail: tambah chip filter (kebangsaan JEPANG) lalu hapus | `front-end-data-statistik/tests/e2e/dataset.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |
| DS-E05 | Detail: klik header kolom → ▲ → ▼ → ↕ | `front-end-data-statistik/tests/e2e/dataset.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |
| DS-E06 | Detail: gulir memuat 50 baris berikutnya | `front-end-data-statistik/tests/e2e/dataset.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |
| DS-E07 | Detail: unduh CSV terfilter → nama `…-terfilter.csv`, diawali BOM | `front-end-data-statistik/tests/e2e/dataset.spec.ts`<br>`front-end-data-statistik/tests/parity/ekspor.spec.ts` | lulus |
| DS-E08 | Detail: chart builder "+ Tambah grafik" → kartu chart dengan canvas, bertahan setelah reload | `front-end-data-statistik/tests/e2e/dataset.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |
| DS-E09 | `/sdi/tidak-ada` → "Dataset belum tersedia di lakehouse. Coba buka di portal SDI ↗." | `front-end-data-statistik/tests/e2e/dataset.spec.ts` | lulus |
| DS-E10 | Detail: kolom Sumber Data paling kanan berisi asal data spesifik (S1 "Satu Data Jakarta · <judul dataset SDI>" + tautan portal); S2 yang punya label sumber per baris: kolom `sumber` dipindah ke paling kanan, footer menyebut asal spesifiknya (Wikipedia + OpenFlights + …) tanpa tautan portal | `front-end-data-statistik/tests/e2e/dataset.spec.ts` | lulus |
| DS-E11 | Dataset SDI yang masih kosong (S "Data Stakeholder Pariwisata DKI Jakarta"): baris katalog berlabel "Belum ada data di SDI" (satu-satunya), entri "Dinas Pariwisata Dan Ekonomi Kreatif" tidak tampil; detail menampilkan "Dataset ini belum berisi data di Satu Data Jakarta. …", bukan "Dataset belum tersedia di lakehouse" | `front-end-data-statistik/tests/e2e/dataset.spec.ts` | lulus |
| BR-E01 | `/` merender hero dengan angka dari API dan tautan kartu | `front-end-data-statistik/tests/e2e/dataset.spec.ts` | lulus |
| DC-E01 | `/docs` merender daftar endpoint dari OpenAPI; tanpa `sistem/*` | `front-end-data-statistik/tests/e2e/dataset.spec.ts` | lulus |

### Paritas (`front-end-data-statistik/tests/parity/dataset.spec.ts`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| DS-P01 | `/` — P4: angka hero beranda (hidup vs beku Next.js) | `front-end-data-statistik/tests/parity/dataset.spec.ts` | paritas, lokal |
| DS-P02 | `/katalog` | `front-end-data-statistik/tests/parity/dataset.spec.ts` | paritas, lokal |
| DS-P03 | `/sdi` | `front-end-data-statistik/tests/parity/dataset.spec.ts` | paritas, lokal |
| DS-P04 | `/sdi/{S1}`, `/sdi/{S2}`, `/sdi/{S3}` | `front-end-data-statistik/tests/parity/dataset.spec.ts`<br>`front-end-data-statistik/tests/parity/ekspor.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| DC-P01 | `/docs` — P3: isi endpoint (dihasilkan dari OpenAPI); hanya kerangka dibandingkan | `front-end-data-statistik/tests/parity/dataset.spec.ts` | paritas, lokal |
| IX-P01 | `/katalog` — cari dataset (DS-E01) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P10 | `/katalog` — tier Sekunder + lapisan Gold (DS-E02) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P11 | `/sdi/{S1}` — chip filter Kebangsaan JEPANG (DS-E04); baris produksi disuntikkan | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P12 | `/sdi/{S1}` — sort Jumlah Kunjungan ▲ (DS-E05); baris produksi disuntikkan | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P13 | `/sdi/{S1}` — gulir memuat 50 baris berikutnya (DS-E06); halaman 1 dan 2 produksi disuntikkan | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P14 | `/sdi/{S1}` — chart builder + Tambah grafik (DS-E08) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| EK-P14 | `/sdi/{S1}` — isi CSV terfilter Kebangsaan JEPANG (DS-E07); pengecualian "Urutan baris" (diterima pemilik 3 Nov 2026) | `front-end-data-statistik/tests/parity/bantu.ts`<br>`front-end-data-statistik/tests/parity/ekspor.spec.ts` | paritas, lokal |

## Fitur `gmti`

### Backend — Pest Feature (`backend/tests/Feature/Gmti`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| GM-B01 | Lima endpoint KONTRAK §2.5 diteruskan dengan `data` byte-identik | `backend/tests/Feature/Gmti/GmtiTest.php` | lulus |
| GM-B02 | Kelas baca: ringkasan dan spasial dari snapshot (T); tempat dan titik dari cache (P) | `backend/tests/Feature/Gmti/GmtiTest.php` | lulus |
| GM-B03 | Parameter di luar kontrak (size > 200, pilar tak dikenal, page 0, limit > 500) → 422 tanpa memanggil Data API | `backend/tests/Feature/Gmti/GmtiTest.php` | lulus |
| GM-B04 | Titik tak dikenal → 404 `NOT_FOUND` diteruskan | `backend/tests/Feature/Gmti/GmtiTest.php` | lulus |
| GM-B05 | Data API mati tanpa snapshot → 503, satu percobaan | `backend/tests/Feature/Gmti/GmtiTest.php` | lulus |
| GM-B06 | LOG_HISTORY modul `gmti`, `spasial`, `hotel-scraped` | `backend/tests/Feature/Gmti/GmtiTest.php` | lulus |
| GM-B07 | Tanpa token → 401 | `backend/tests/Feature/Gmti/GmtiTest.php` | lulus |

### E2E — Playwright (`front-end-data-statistik/tests/e2e/gmti.spec.ts`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| GM-E01 | `/gmti`: 8.666 tempat, "Tampilkan 200 lagi" memuat halaman server berikut, pilar Makan (174 + deskripsi), wilayah, cari, mode tabel | `front-end-data-statistik/tests/e2e/gmti.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |
| GM-E02 | `/gmti`: ekspor XLSX pilar Program — nama `jakarta-atlas-gmti-program-…`, 12 kolom, 43 baris | `front-end-data-statistik/tests/e2e/gmti.spec.ts`<br>`front-end-data-statistik/tests/parity/ekspor.spec.ts` | lulus |
| GM-E03 | `/spatial`: toggle kepadatan, chip Hotel, reset, wilayah, cari satu tempat, popup | `front-end-data-statistik/tests/e2e/gmti.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |
| GM-E04 | `/spatial`: API gagal → "Titik lakehouse belum dapat dimuat." dan "Coba lagi" memuat ulang (satu-satunya rute browser yang dipalsukan) | `front-end-data-statistik/tests/e2e/gmti.spec.ts` | lulus |
| GM-E05 | `/scraped-hotels`: data Bronze tampil; membuka baris memperlihatkan tabel tipe kamar | `front-end-data-statistik/tests/e2e/gmti.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |

### Paritas (`front-end-data-statistik/tests/parity/gmti.spec.ts`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| GM-P01 | `/gmti` | `front-end-data-statistik/tests/parity/gmti.spec.ts` | paritas, lokal |
| GM-P02 | `/spatial` — panel saja; tile/pin/choropleth di-mask; tinggi dihitung ulang setelah dock AI dibuang | `front-end-data-statistik/tests/parity/gmti.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| GM-P03 | `/scraped-hotels` — respons produksi (kosong) disuntikkan ke portal; render atas data sama | `front-end-data-statistik/tests/parity/gmti.spec.ts` | paritas, lokal |
| IX-P08 | `/gmti` — pilar Makan & minum + wilayah Jakarta Selatan (GM-E01) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P25 | `/gmti` — Tampilkan 200 lagi (GM-E01) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P26 | `/gmti` — cari istiqlal (GM-E01) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P27 | `/gmti` — mode tabel (GM-E01) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P28 | `/spatial` — toggle Kepadatan kecamatan (GM-E03); peta di-mask | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P29 | `/spatial` — chip Hotel (GM-E03); peta di-mask | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P30 | `/spatial` — chip Hotel lalu Reset filter (GM-E03); peta di-mask | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P31 | `/spatial` — wilayah Jakarta Selatan (GM-E03); peta di-mask | `front-end-data-statistik/tests/parity/gmti.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P32 | `/spatial` — cari Canary Coffee Shop + popup titik (GM-E03); popup ikut dibandingkan | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P42 | `/scraped-hotels` — buka baris hotel (GM-E05): dilewati, P5 (produksi kosong) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| EK-P08 | `/gmti` — isi ekspor XLSX pilar Semua (GM-E02) | `front-end-data-statistik/tests/parity/ekspor.spec.ts` | paritas, lokal |
| EK-P09 | `/gmti` — isi ekspor XLSX pilar Ibadah (GM-E02) | `front-end-data-statistik/tests/parity/ekspor.spec.ts` | paritas, lokal |
| EK-P10 | `/gmti` — isi ekspor XLSX pilar Makan & minum (GM-E02) | `front-end-data-statistik/tests/parity/ekspor.spec.ts` | paritas, lokal |
| EK-P11 | `/gmti` — isi ekspor XLSX pilar Menginap (GM-E02) | `front-end-data-statistik/tests/parity/ekspor.spec.ts` | paritas, lokal |
| EK-P12 | `/gmti` — isi ekspor XLSX pilar Destinasi & fasilitas (GM-E02) | `front-end-data-statistik/tests/parity/ekspor.spec.ts` | paritas, lokal |
| EK-P13 | `/gmti` — isi ekspor XLSX pilar Program dan Event (GM-E02) | `front-end-data-statistik/tests/parity/ekspor.spec.ts` | paritas, lokal |

## Fitur `indikator`

### Backend — Pest Feature (`backend/tests/Feature/Indikator`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| IN-B01 | Endpoint KONTRAK §2.3 diteruskan byte-identik (daftar, detail berdata dan gap, kode huruf kecil, gci/resmi, dataset-tematik, 3 pariwisata) | `backend/tests/Feature/Indikator/IndikatorTest.php` | lulus |
| IN-B02 | Detail kelas T dari snapshot; seni-pertunjukan kelas P dari cache, termasuk respons > 32 KB (ORA-01461) | `backend/tests/Feature/Indikator/IndikatorTest.php` | lulus |
| IN-B03 | Kode tak dikenal → 404 | `backend/tests/Feature/Indikator/IndikatorTest.php` | lulus |
| IN-B04 | `framework` wajib dan GCI/GPCI; `tahun` `YYYY` → 422 tanpa memanggil Data API | `backend/tests/Feature/Indikator/IndikatorTest.php` | lulus |
| IN-B05 | Satu percobaan, timeout `dataapi.timeout_lambat` (60 s); Data API mati → 503 | `backend/tests/Feature/Indikator/IndikatorTest.php` | lulus |
| IN-B06 | LOG_HISTORY modul `indikator` | `backend/tests/Feature/Indikator/IndikatorTest.php` | lulus |
| IN-B07 | Tanpa token → 401 | `backend/tests/Feature/Indikator/IndikatorTest.php` | lulus |

### Frontend — Vitest (`front-end-data-statistik/tests/unit/indikator.spec.ts`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| IN-F01 | Blok setengah lebar berurutan digabung; batang setengah hijau lalu kuning | `front-end-data-statistik/tests/unit/indikator.spec.ts` | belum dijalankan |
| IN-F02 | Sel peringkat artis "Nama ✓ · Negara" diurai | `front-end-data-statistik/tests/unit/indikator.spec.ts` | belum dijalankan |
| IN-F03 | `bulanLabel` | `front-end-data-statistik/tests/unit/indikator.spec.ts` | belum dijalankan |

### E2E — Playwright (`front-end-data-statistik/tests/e2e/indikator.spec.ts`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| IN-E01 | `/gci` peringkat resmi + kartu + dataset; pindah ke `/gpci` | `front-end-data-statistik/tests/e2e/indikator.spec.ts` | lulus |
| IN-E02 | Tabel kesiapan → detail → tautan kembali | `front-end-data-statistik/tests/e2e/indikator.spec.ts` | lulus |
| IN-E03 | 28 indikator 200 tanpa error halaman; 9 gap "Data belum tersedia"; kode tak dikenal 404 | `front-end-data-statistik/tests/e2e/indikator.spec.ts` | lulus |
| IN-E04 | Prefiks silang `/gpci/CE1`, `/gci/CI-FV` (C §2.1) | `front-end-data-statistik/tests/e2e/indikator.spec.ts` | lulus |
| IN-E05 | Peta arketipe A (CI-MU) | `front-end-data-statistik/tests/e2e/indikator.spec.ts` | lulus |
| IN-E06 | Seni pertunjukan: pilih tahun (`?tahun=`), pilih venue di peta → panel kanan berganti (desktop; di mobile peta v2 setinggi 0 px, ditiru) | `front-end-data-statistik/tests/e2e/indikator.spec.ts`<br>`front-end-data-statistik/tests/parity/interaksi.spec.ts` | lulus |

### Paritas (`front-end-data-statistik/tests/parity/indikator.spec.ts`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| IN-P01 | `/gci` — kolom "Nilai terbaru" tidak dibandingkan angkanya (defect D, urutan baris tak deterministik) | `front-end-data-statistik/tests/parity/indikator.spec.ts` | paritas, lokal |
| IN-P02 | `/gpci` — idem; mobile dibandingkan layar pertama | `front-end-data-statistik/tests/parity/indikator.spec.ts` | paritas, lokal |
| IN-P03 | 28 × `/gci/gpci/[code]` — peta di-mask | `front-end-data-statistik/tests/parity/indikator.spec.ts` | paritas, lokal |
| IN-P04 | `/gci/pariwisata/wisatawan-internasional` | `front-end-data-statistik/tests/parity/indikator.spec.ts` | paritas, lokal |
| IN-P05 | `/gci/pariwisata/kuliner-michelin` | `front-end-data-statistik/tests/parity/indikator.spec.ts` | paritas, lokal |
| IN-P06 | `/gci/pariwisata/seni-pertunjukan` — peta + iframe di-mask | `front-end-data-statistik/tests/parity/indikator.spec.ts` | paritas, lokal |
| IN-P07 | `/gci/pariwisata/seni-pertunjukan?tahun=2025` — idem | `front-end-data-statistik/tests/parity/indikator.spec.ts` | paritas, lokal |
| IN-P08 | `/gci/pariwisata/seni-pertunjukan?tahun=2024` — idem (semua tahun event tersedia) | `front-end-data-statistik/tests/parity/indikator.spec.ts` | paritas, lokal |
| IX-P09 | `/gci/pariwisata/seni-pertunjukan` — pilih tahun 2024 lewat combobox (IN-E06) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P33 | `/gci/pariwisata/seni-pertunjukan` — pilih venue di peta (IN-E06); desktop saja (peta 0 px di layar sempit, K-10) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P39 | `/gci/pariwisata/kuliner-michelin` — modal Perbesar grafik | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P40 | `/gci/pariwisata/seni-pertunjukan` — modal Perbesar grafik | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |
| IX-P41 | `/gci/pariwisata/wisatawan-internasional` — modal Perbesar grafik (IndikatorWismanDashboard) | `front-end-data-statistik/tests/parity/interaksi.spec.ts` | paritas, lokal |

## Fitur `sistem`

### Backend — Pest Feature (`backend/tests/Feature/Sistem`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| SI-B01 | `portal:sinkron` semua sukses: satu snapshot per rute kelas T × varian (28 kode indikator, tier katalog, tahun pertunjukan); endpoint P tidak dipanggil | `backend/tests/Feature/Sistem/SinkronTest.php` | lulus |
| SI-B02 | Sebagian gagal: snapshot lama tetap, JOB_RUNS `sebagian`, kegagalan dirinci per rute + varian | `backend/tests/Feature/Sistem/SinkronTest.php` | lulus |
| SI-B03 | HASH sama → isi tidak ditulis ulang (`berubah` 0), DIAMBIL_PADA diperbarui sehingga tidak tertandai basi | `backend/tests/Feature/Sistem/SinkronTest.php` | lulus |
| SI-B04 | Tidak tumpang tindih: jadwal 11:00 Asia/Jakarta `withoutOverlapping`; kunci dipegang → cron dilewati, pemicu manual 409 | `backend/tests/Feature/Sistem/SinkronTest.php` | lulus |
| SI-B05 | Snapshot lebih tua dari 36 jam → `meta.stale = true` | `backend/tests/Feature/Sistem/SinkronTest.php` | lulus |
| SI-B06 | Snapshot hilang dan Data API mati → 503 `UPSTREAM_UNAVAILABLE` | `backend/tests/Feature/Sistem/SinkronTest.php` | lulus |
| SI-B07 | `portal:bersihkan-log` menghapus tepat yang lebih tua dari 180 hari (LOG_HISTORY + JOB_RUNS) | `backend/tests/Feature/Sistem/AdminTest.php` | lulus |
| SI-B08 | `sistem/log`: filter modul dan tanggal (hari WIB), 50 per halaman terbaru dulu; `sistem/job` berhalaman | `backend/tests/Feature/Sistem/AdminTest.php` | lulus |
| SI-B09 | Rute admin menolak token `read` (403) dan tanpa token (401) | `backend/tests/Feature/Sistem/AdminTest.php` | lulus |
| SI-B10 | `POST sistem/job/sinkron` → 202, sinkron dijalankan sebagai proses CLI terlepas yang mewarisi kunci (`portal:sinkron --manual --klien=… --pemilik=…`); pemicu kedua 409; `PEMICU=manual` | `backend/tests/Feature/Sistem/SinkronTest.php` | lulus |
| SI-B11 | `POST sistem/cache/kosongkan` menghapus cache Data API, snapshot tetap | `backend/tests/Feature/Sistem/AdminTest.php` | lulus |
| SI-B12 | Rute admin tercatat di LOG_HISTORY modul `sistem`; `sistem/kesehatan` (healthcheck container) tidak | `backend/tests/Feature/Sistem/AdminTest.php` | lulus |
| SI-B13 | Snapshot basi dan Data API hidup → disegarkan saat dibaca (kunci berparameter bebas di luar varian sinkron) | `backend/tests/Feature/Sistem/SinkronTest.php` | lulus |
| SI-B14 | Jawaban Data API berperingatan (Q21, data dikosongkan) tidak menimpa snapshot: sinkron menghitungnya gagal; baca memakai snapshot lama ber-`stale` | `backend/tests/Feature/Sistem/SinkronTest.php` | lulus |
| SI-B16 | Proses sinkron gagal dimulai → 500 dan kunci dilepas | `backend/tests/Feature/Sistem/SinkronTest.php` | lulus |
| SI-B17 | Snapshot basi dan Data API mati → satu percobaan penyegaran, request berikutnya selama jeda langsung mendapat snapshot lama ber-`stale` | `backend/tests/Feature/Sistem/SinkronTest.php` | lulus |
| SI-B15 | Jawaban berperingatan tanpa snapshot diteruskan, tidak disimpan (T) dan tidak di-cache (P) | `backend/tests/Feature/Sistem/SinkronTest.php` | lulus |

### E2E — Playwright (`front-end-data-statistik/tests/e2e/sistem.spec.ts`, project `sistem`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| SI-E01 | Tabel di atas, satu tes per baris: sinkron manual (token admin), kosongkan cache, Data API dimatikan lewat sakelar pemutar fixture (`POST /__uji/mati`) | `front-end-data-statistik/tests/e2e/sistem.spec.ts` | lulus |

### Paritas redirect (`front-end-data-statistik/tests/parity/redirect.spec.ts`)

| ID | Skenario | Berkas tes | Status |
|---|---|---|---|
| RD-P01 | `/atlas` | `front-end-data-statistik/tests/parity/redirect.spec.ts` | paritas, lokal |
| RD-P02 | `/atlas/golf`, `/atlas/tidak-ada` (404) | `front-end-data-statistik/tests/parity/redirect.spec.ts` | paritas, lokal |
| RD-P03 | `/atlas/restaurants/map`, `/atlas/hotel/map` (404) | `front-end-data-statistik/tests/parity/redirect.spec.ts` | paritas, lokal |
| RD-P04 | `/gmti/map` | `front-end-data-statistik/tests/parity/redirect.spec.ts` | paritas, lokal |
| RD-P05 | `/katalog/hotel` | `front-end-data-statistik/tests/parity/redirect.spec.ts` | paritas, lokal |
| RD-P06 | `/readiness` | `front-end-data-statistik/tests/parity/redirect.spec.ts` | paritas, lokal |

