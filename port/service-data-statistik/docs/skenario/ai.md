# Skenario fitur Jakpar AI

Satu tes per ID. Nama tes diawali ID-nya. Pola penulisan: `docs/pola-fitur.md`. Rancangan:
`plans/2026-12-01-portal-jakpar-ai-SPEC.md` di repo DisparDataPlatform. Agen, penjaga SQL, dan
pemilihan LLM ada di Data API (`/v1/ai/*`); tesnya tercatat di `docs/data-api/skenario-tes.md`.

## Backend — Pest Feature (`backend/tests/Feature/Ai`)

| ID | Skenario |
|---|---|
| AI-B01 | Aliran NDJSON dari Data API diteruskan apa adanya, satu baris per tulis, termasuk `ping` |
| AI-B02 | Body tervalidasi diteruskan: isi dipotong 4.000 karakter, `queries` maksimal 4, tanpa header `X-LLM-*` di mode `dataapi` |
| AI-B03 | Mode `mandiri` mengirim `X-LLM-URL`, `X-LLM-Model`, dan `X-LLM-Key` dari konfigurasi |
| AI-B04 | Mode `mandiri` dengan konfigurasi tidak lengkap → 503 `AI_TIDAK_DIKONFIGURASI` tanpa memanggil Data API |
| AI-B05 | Body tidak valid → 422 `INVALID_PARAM` tanpa memanggil Data API |
| AI-B06 | Body di atas 64 KB → 413 `TOO_LARGE` |
| AI-B07 | Galat Data API sebelum aliran (400/403/429/503) diteruskan dengan status, kode, dan pesannya |
| AI-B08 | Data API tidak terjangkau → 503 `UPSTREAM_UNAVAILABLE` |
| AI-B09 | Tanpa token → 401 |
| AI-B10 | Throttle `ai`: pertanyaan ke-7 dalam semenit → 429 per IP; IP lain tidak terpengaruh |
| AI-B11 | Throttle `ai`: pertanyaan ke-61 dalam sehari → 429 walau batas per menit belum habis |
| AI-B12 | LOG_HISTORY modul `ai` mencatat mode, jumlah pesan, status akhir, dan jumlah langkah, tanpa teks |
| AI-B13 | Kunci LLM mode `mandiri` tidak muncul di log Laravel, LOG_HISTORY, maupun respons |
| AI-B14 | Status mode `dataapi` diteruskan dalam envelope dan di-cache 60 detik |
| AI-B15 | Status mode `mandiri` lengkap mengirim header `X-LLM-*` |
| AI-B16 | Status mode `mandiri` tanpa kunci → `configured=false` tanpa memanggil Data API |
| AI-B17 | Status tanpa token → 401 dan tidak terkena throttle `ai` |
| AI-B18 | `AI_MODE` dinormalkan (huruf besar/kecil, spasi); nilai tak dikenal → `AI_TIDAK_DIKONFIGURASI`, tidak jatuh ke mode `dataapi` |

## Frontend — Vitest (`front-end-data-statistik/tests/{unit,nuxt}/ai.spec.ts`)

| ID | Skenario |
|---|---|
| AI-F01 | `bacaNdjson`: baris terpotong antar-chunk, beberapa baris per chunk, `ping` dibuang, UTF-8 terbelah tetap utuh |
| AI-F02 | `renderMd` sama dengan v2; HTML dari LLM di-escape; tautan selain http(s)/jalur internal tanpa `href` |
| AI-F03 | Satu-satunya `v-html` di layer `ai` memasang keluaran `renderMd` |
| AI-F04 | `parseSegments`: markdown, blok ```` ```ui ````, blok rusak, dan blok yang belum selesai |
| AI-F05 | `opsiSpecChart`: 10 `ChartKind` sama dengan v2, pivot series, format angka, CSV unduhan |
| AI-F06 | `useAi`: status model, event berurutan sampai `done`, galat, 429 ramah, 503 `AI_TIDAK_DIKONFIGURASI`, tombol berhenti |
| AI-F07 | `AiSpecChart` merender setiap `ChartKind`; tombol Lihat SQL dan Unduh CSV; tata letak `ChartBoard` |
| AI-F08 | `AiGenerativeMessage`: markdown + komponen ```` ```ui ```` tanpa HTML/skrip dari LLM; blok belum selesai saat streaming |
| AI-F09 | `AiMessages`: langkah kerja (badge baris, SQL + tabel hasil), catatan angka, dan galat |
| AI-F10 | Halaman `/ai` (saran per mode, LLM belum dikonfigurasi) dan dock (tersembunyi di `/ai`, membuka panel di halaman lain) |

## E2E — Playwright (`front-end-data-statistik/tests/e2e/ai.spec.ts`)

Memakai rekaman satu percakapan nyata di fixture server (`POST /v1/ai/chat`, `GET /v1/ai/status`).

| ID | Skenario |
|---|---|
| AI-E01 | `/ai`: status model, langkah muncul bertahap, grafik, tabel, dan jawaban |
| AI-E02 | Tombol berhenti menghentikan aliran |
| AI-E03 | Dock tampil di halaman lain dan menjawab di panel; nav Jakpar AI menyembunyikannya |
| AI-E04 | Batas laju (429) tampil sebagai pesan ramah di percakapan |

## Paritas (`front-end-data-statistik/tests/parity/ai.spec.ts`)

Jawaban LLM tidak deterministik, jadi yang dibandingkan adalah render atas rekaman yang sama: respons
`/api/ai/chat` produksi dan `/_api/ai/chat` portal dicegat dan dibalas rekaman itu.

| ID | Halaman | Mask / pengecualian |
|---|---|---|
| AI-P01 | `/ai` keadaan kosong | — |
| AI-P02 | `/ai` render rekaman (langkah, grafik, jawaban) | rekaman yang sama di kedua sisi |
| AI-P03 | dock tertutup (halaman 404) | — |
| AI-P04 | dock terbuka (halaman 404) | — |
