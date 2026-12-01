# Rencana kerja: Jakpar AI di portal

Mengimplementasikan `plans/2026-12-01-portal-jakpar-ai-SPEC.md`. Semua keputusan J-1 sampai J-8
memakai default (disetujui pemilik, 1 Des 2026). Setiap tugas ditutup dengan perintah verifikasi
yang bisa dijalankan ulang. Tidak ada tugas yang mengubah server; deploy ada di Fase E dan
masing-masing butuh konfirmasi terpisah.

Sumber port: `platform-v2/lib/ai/` dan `platform-v2/features/ai/` pada `8a90d75`.

Perintah verifikasi per paket:

```bash
# Data API
cd lakehouse/data-api && uv run ruff check . && uv run pytest -q
# Laravel
cd port/service-data-statistik/backend && ./vendor/bin/pint --test && ./vendor/bin/pest
# Nuxt
cd port/front-end-data-statistik && npx eslint . && npm run typecheck && npx vitest run
```

---

## Fase A: Data API (`lakehouse/data-api/`)

**A1. Penjaga SQL**
- Port `sql-guard.ts` ke `data_api/features/ai/penjaga_sql.py`, aturannya sama persis.
- Selesai bila: semua kasus v2 lulus, ditambah kasus bypass berikut:
  - komentar `--` dan `/* */` yang menyembunyikan `;`;
  - kata kunci di dalam string literal;
  - `lake.`/`system.` dengan backtick;
  - table function dengan spasi sebelum `(`;
  - `SETTINGS` dan `FORMAT`;
  - lebih dari satu statement.
- Verifikasi: `uv run pytest tests/unit/ai/test_penjaga_sql.py`.
- Berkas: `features/ai/__init__.py`, `features/ai/penjaga_sql.py`, `tests/unit/ai/test_penjaga_sql.py`.

**A2. Klien LLM + konfigurasi**
- Port `llm.py` dengan `httpx`:
  - ulang pada 408/409/429/5xx, dengan jeda 1,5 dtk lalu 4 dtk;
  - header `x-opencode-session` hanya di mode `dataapi`;
  - menerima konfigurasi per request (url, model, kunci).
- Env baru di `konfigurasi.py`: `LLM_URL`, `LLM_MODEL`, `LLM_KEY`, `AI_MAKS_SERENTAK` (4), `AI_MAKS_HARIAN` (300), dan `AI_KLIEN_MANDIRI`.
- Selesai bila: tes `httpx.MockTransport` membuktikan pola ulang, header, dan pemilihan kunci, dan kunci tidak muncul di `repr` maupun pesan galat.
- Verifikasi: `uv run pytest tests/unit/ai/test_llm.py`.
- Berkas: `shared/konfigurasi.py`, `features/ai/llm.py`, `tests/unit/ai/test_llm.py`.

**A3. Peta data**
- Port `data-map.ts`: katalog primer dan sekunder, statistik kolom (maks. 30 kolom, 12 sampel, kategori ≤ 80 nilai), pencarian kata kunci, dan cache 30 menit lewat `k.cache`.
- Selesai bila: dengan ClickHouse palsu (pola `tests/palsu_*.py`), hasil `search_data` dan `describe_table` sama dengan keluaran v2 untuk data yang sama.
- Verifikasi: `uv run pytest tests/unit/ai/test_peta_data.py`.
- Berkas: `features/ai/peta_data.py`, `tests/unit/ai/test_peta_data.py`, `tests/palsu_ai.py`.

**A4. Agen**
- Port `agent.ts`:
  - prompt `SYSTEM_BASE`/`ASK`/`BI`/`LANGUAGE_LINE` disalin verbatim;
  - empat tool (`search_data`, `describe_table`, `run_sql`, `make_chart`) dengan `CHART_KINDS`;
  - riwayat 12 pesan, `MAX_ITER` 10, hasil tool ≤ 8.000 karakter;
  - event `status|step|step_done|chart|answer|done`.
- Tambahan: uji paritas teks memastikan string prompt dan deskripsi tool identik dengan `agent.ts`, dengan cara membaca berkas TS di repo.
- Selesai bila: LLM palsu bertahap menghasilkan urutan event yang benar; iterasi terakhir dipaksa menjawab; pembatalan menghentikan loop; SQL yang ditolak penjaga dilaporkan sebagai `step_done ok=false`.
- Verifikasi: `uv run pytest tests/unit/ai/test_agen.py`.
- Berkas: `features/ai/agen.py`, `features/ai/models.py`, `tests/unit/ai/test_agen.py`.

**A5. Router, stream, dan batas**
- `POST /v1/ai/chat` mengembalikan `StreamingResponse` NDJSON, dengan `ping` setiap 15 dtk.
- `GET /v1/ai/status`.
- Validasi body mengikuti SPEC §3.2.
- Batas serentak dan harian per klien (WIB), dengan kuota harian hanya di mode `dataapi`.
- Router didaftarkan di `main.py`.
- Bila `LLM_KEY` kosong: 503 `AI_TIDAK_DIKONFIGURASI`.
- Selesai bila: tes kontrak (TestClient) lulus untuk 200 stream, 400 body, 401 tanpa token, 429 serentak dan harian, 503 tanpa kunci; `openapi.yaml` diperbarui dan `test_openapi.py` lulus.
- Verifikasi: `uv run pytest tests/contract/test_ai_kontrak.py tests/test_openapi.py`.
- Berkas: `features/ai/router.py`, `features/ai/batas.py`, `main.py`, `openapi.yaml`, `tests/contract/test_ai_kontrak.py`.

**A6. Mode `mandiri` dan pengaman SSRF**
- Header `X-LLM-URL/Model/Key`; hanya klien di `AI_KLIEN_MANDIRI`.
- Pengaman URL:
  - wajib `https`;
  - setiap alamat hasil resolusi DNS harus publik (IPv4 dan IPv6);
  - koneksi dibuat ke IP yang sudah diperiksa (transport httpx dengan IP dipatok, SNI tetap nama host);
  - tanpa redirect.
- Pesan galat LLM disaring dari kunci, dan log akses tidak memuat header `X-LLM-*`.
- Selesai bila: tes membuktikan:
  - 403 untuk klien tak terdaftar dan 400 untuk header yang tidak lengkap;
  - 400 `LLM_URL_DITOLAK` untuk `http://`, `127.0.0.1`, `10.x`, `192.168.x`, `169.254.x`, `100.64.x`, `::1`, `fc00::`, dan nama host yang resolve ke alamat privat;
  - LLM palsu menerima URL, model, dan kunci dari header;
  - kunci tidak ada di log yang ditangkap `caplog` maupun di event `error`.
- Verifikasi: `uv run pytest tests/unit/ai/test_mandiri.py`.
- Berkas: `features/ai/mandiri.py`, `features/ai/router.py`, `main.py` (log), `tests/unit/ai/test_mandiri.py`.

**A7. Rekaman untuk fixture**
- Rekam satu percakapan nyata dari `dispar.rantai.dev/api/ai/chat`, mode Tanya, dengan pertanyaan yang menghasilkan langkah, tabel, grafik, dan jawaban. Satu panggilan LLM memakai akun kita, jadi biayanya kecil.
- Simpan sebagai rekaman `POST /v1/ai/chat` dan `GET /v1/ai/status` di fixture server. `putar.mjs` diperluas agar bisa memutar POST dan NDJSON.
- Selesai bila: `node tools/fixture-server/fixture-server.test.mjs` lulus, termasuk putar ulang NDJSON.
- Berkas: `port/service-data-statistik/tools/fixture-server/{putar.mjs,rekam.mjs,daftar-url.txt,fixture-server.test.mjs}`, `port/service-data-statistik/fixtures/…`.

**Checkpoint A** (lokal, tanpa deploy):
- Jalankan Data API lokal ke ClickHouse 148, dengan `LLM_*` diambil dari env container `dispar-v2` lewat Portainer, tidak ditulis ke berkas.
- Tanyakan 5 pertanyaan yang sama ke v2 dan ke Data API lokal: wisman per tahun, hunian hotel, event 2025, restoran halal, dan satu pertanyaan mode BI.
- Selesai bila: setiap pertanyaan menghasilkan langkah dan jawaban yang sebanding (alat yang dipakai, tabel sumber, jenis grafik).
- Mode `mandiri` dicoba dengan kunci yang sama lewat header, untuk membuktikan jalurnya.
- **PR 1** (Fase A) dibuka di sini.

## Fase B: Laravel (`port/service-data-statistik/`)

**B1. Stream POST + konfigurasi**
- `DataApiStream::kirim(path, body, header)` untuk POST stream.
- `config/ai.php`: `AI_MODE`, `AI_LLM_URL`, `AI_LLM_MODEL`, `AI_LLM_KEY`.
- Placeholder di `deploy/backend.env.example`.
- Selesai bila: tes unit membuktikan header §3.5 hanya terkirim di mode `mandiri`, dan kunci tidak ada di log.
- Berkas: `app/Shared/DataApi/DataApiStream.php`, `config/ai.php`, `deploy/backend.env.example`, `tests/Unit/…`.

**B2. Fitur `Ai`: chat**
- `app/Features/Ai/`: `routes.php` (`Route::apiPost('ai/chat', …, modul: 'ai', kelas: 'P')`), Controller, Request (validasi §3.2, ≤ 64 KB), dan Service.
- Service meneruskan baris NDJSON dengan `flush()`. Event `done`/`error` dibaca untuk keperluan LOG_HISTORY (mode, jumlah pesan, status, langkah, durasi), **tanpa teks**.
- Throttle `ai` per IP, 6/menit dan 60/hari, di `RouteServiceProvider`.
- Data API mati: 503 `UPSTREAM_UNAVAILABLE`.
- Selesai bila: tes Pest dengan fake HTTP lulus untuk stream per baris, throttle (menit dan hari), isi LOG_HISTORY, 503, 401, 413/422 body, dan `tests/Arch` tetap lulus.
- Berkas: `app/Features/Ai/**`, `app/Providers/RouteServiceProvider.php`, `config/app.php` (provider), `tests/Feature/Ai/AiChatTest.php`.

**B3. Status + mode**
- `GET /api/v1/ai/status` dengan cache 60 dtk.
- Mode `mandiri` tanpa kunci: `configured=false` tanpa memanggil Data API, dan `chat` menjawab 503 `AI_TIDAK_DIKONFIGURASI`.
- Selesai bila: tes Pest lulus untuk kedua mode.
- Berkas: `app/Features/Ai/**`, `tests/Feature/Ai/AiStatusTest.php`.

**B4. Deploy**
- `deploy/backend/nginx.conf`: lokasi `/api/v1/ai/chat` dengan `fastcgi_buffering off` dan `fastcgi_read_timeout 300s`.
- `deploy/README.md`: env AI, cara memilih mode, dan syarat model.
- Selesai bila: `docker build -f deploy/backend.Dockerfile` lulus, dan uji asap container menunjukkan event mengalir bertahap (bukan sekaligus di akhir) dari fixture server.
- Berkas: `deploy/backend/nginx.conf`, `deploy/README.md`.

## Fase C: Nuxt (`port/front-end-data-statistik/`)

**C1. Proxy POST**
- `server/routes/_api/[...].ts`: hanya `POST ai/chat` yang diterima, dengan body ≤ 64 KB, diteruskan bersama `content-type`, dan respons dialirkan.
- Selain itu tetap 405, dan `sistem/*` tetap 404.
- Selesai bila: `tests/nitro/proxy.spec.ts` memuat kasus POST `ai/chat` lulus, POST rute lain 405, body > 64 KB 413, dan semua kasus lama tetap lulus.
- Berkas: `server/routes/_api/[...].ts`, `tests/nitro/proxy.spec.ts`.

**C2. Layer `ai` + `useAi`**
- `layers/ai/` didaftarkan di `extends`.
- Composable `useAi` (port `use-ai.ts`):
  - parser NDJSON lintas chunk dengan `ping` diabaikan;
  - state per tab;
  - mode Tanya/BI;
  - `AbortController`;
  - pesan untuk 429 dan `configured=false`.
- Aturan `import/no-restricted-paths` untuk layer baru.
- Selesai bila: tes unit parser (baris terpotong, beberapa baris per chunk, `ping`) dan tes `useAi` (urutan event, batal, error) lulus.
- Berkas: `nuxt.config.ts`, `layers/ai/nuxt.config.ts`, `layers/ai/composables/useAi.ts`, `layers/ai/utils/ndjson.ts`, `tests/unit/ai.spec.ts`.

**C3. Komponen**
- Port dari `features/ai/`:
  - pesan dan langkah (`ai-messages`);
  - komposer;
  - mini-markdown;
  - grafik dari `ChartSpec` (`spec-chart` + `chart-view` + `generative-ui`, memakai `vue-echarts`; termasuk unduh dan lihat SQL).
- `ai.css` disalin byte-per-byte, ikon dari `lucide-vue-next`.
- Selesai bila: tes Nuxt merender setiap `ChartKind` (10 jenis) dari spec yang sama dengan v2, mini-markdown sama dengan v2 untuk kasus yang sama, dan tidak ada `v-html` tanpa sanitasi.
- Berkas: `layers/ai/components/*.vue`, `layers/ai/assets/ai.css`, `tests/nuxt/ai.spec.ts`.

**C4. Halaman, dock, nav**
- `pages/ai.vue` dengan saran pertanyaan sama dengan v2.
- Dock di layout, tersembunyi di `/ai`.
- Item nav "Jakpar AI" di posisi v2.
- Tes `AppNav` diperbarui: `/ai` kini ada.
- Selesai bila: tes shell lulus dan `nuxt build` lulus.
- Berkas: `layers/ai/pages/ai.vue`, `layers/ai/components/AiDock.vue`, `layers/shared/components/app/AppNav.vue`, layout, `tests/nuxt/shell.spec.ts`.

**C5. e2e + paritas**
- e2e memakai rekaman A7: kirim pertanyaan, langkah muncul bertahap, grafik dan tabel tampil, tombol berhenti, dock tersembunyi di `/ai`, dan dock membuka percakapan di halaman lain.
- Paritas:
  - `/ai` keadaan kosong di 1440 dan 390;
  - dock tertutup dan terbuka;
  - render dari rekaman yang sama di kedua sisi.
- Pengecualian "Nav AI" dihapus dari `bantu.ts`.
- Selesai bila: `e2e` lintas repo lulus dan paritas AI lulus ambang SPEC §7 portal.
- Berkas: `tests/e2e/ai.spec.ts`, `tests/parity/ai.spec.ts`, `tests/parity/bantu.ts`.

**Checkpoint B+C**:
- Portal lokal lengkap (Laravel + Nuxt) ke Data API lokal dari Checkpoint A, dengan satu percakapan nyata di browser, desktop dan mobile.
- Alirannya terlihat bertahap, dan hasilnya dibandingkan berdampingan dengan v2.

## Fase D: Dokumen dan PR

**D1.**
- Dokumen yang diperbarui:
  - `scripts/dokumen/bangun.py` (skenario AI, unit testing, OpenAPI Laravel, data diagram);
  - manual book pengguna;
  - SPEC portal §1 (AI keluar dari "di luar cakupan" dan merujuk SPEC ini).
- Selesai bila: `python3 scripts/dokumen/bangun.py --cek` lulus.

**D2.**
- Verifikasi penuh tiga paket ditambah e2e dan paritas.
- `/code-review` sebelum commit.
- **PR 2** (Fase B+C+D) dibuka.

## Fase E: Rilis (masing-masing butuh konfirmasi pemilik)

**E1.**
- Redeploy Data API ke 148 dengan env `LLM_*` disalin dari container `dispar-v2` (pola `scripts/deploy-data-api.sh`), plus `AI_*`.
- Uji asap: `/v1/ai/status` `configured=true`, ditambah satu percakapan.

**E2.**
- Deploy ulang portal uji 148 (`scripts/deploy-portal.sh`).
- Uji di browser.

**E3.**
- Lipat ke MR GitLab yang masih Draft, hanya bila pemilik memintanya.

---

## Urutan dan paralel

```
A1 ─┬─ A3 ─ A4 ─ A5 ─ A6 ─ A7 ─ [Checkpoint A] ─┬─ B1 ─ B2 ─ B3 ─ B4 ─┬─ [Checkpoint B+C] ─ D ─ E
A2 ─┘                                           └─ C1 ─ C2 ─ C3 ─ C4 ─ C5 ┘
```

- A1 dan A2 tidak saling bergantung.
- Setelah kontrak A5 dan rekaman A7 ada, Fase B dan C bisa dikerjakan paralel karena keduanya cukup memakai fixture server.

## Risiko

| Risiko | Mitigasi |
|---|---|
| Port UI React→Vue terbesar (generative-ui, spec-chart, chart-view ±1.000 baris) tidak setara | Paritas render dari rekaman yang sama (C5); tes per `ChartKind` (C3) |
| PHP-FPM atau nginx menampung stream sehingga jawaban muncul sekaligus | `output_buffering=Off` sudah ada; nginx `fastcgi_buffering off`; uji asap B4 memeriksa event tiba bertahap |
| SSRF lewat URL LLM mode `mandiri` dari server di jaringan kantor | Allowlist klien + cek IP publik + koneksi ke IP terpatok + tanpa redirect (A6) |
| Prompt Python dan TS tidak sinkron | Uji paritas teks prompt (A4); follow-up J-6 |
| Biaya LLM dari portal publik | Kuota harian Data API + throttle per IP Laravel |
| Model Dinas tidak mendukung *tool calling* | Syarat ditulis di panduan deploy; galat LLM tampil sebagai event `error`, bukan halaman rusak |
