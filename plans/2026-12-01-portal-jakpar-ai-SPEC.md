# Spesifikasi: Jakpar AI di portal (Nuxt + Laravel + Data API)

Dokumen planner, 1 Des 2026. Menambah fitur yang di SPEC portal
(`plans/2026-10-21-portal-SPEC.md` §1) masih tercatat **di luar cakupan**: asisten data
Jakpar AI. Keputusan bertanda **[J-n]** boleh dibatalkan pemilik; tanpa keputusan lain, plan
mengikuti nilai default di sini.

**Baseline v2** = `main` `8a90d75`. Fitur AI v2 terakhir berubah di `864325d` (nama Jakpar AI)
dan `ebc24eb` (dock tersembunyi di `/ai`).

Keputusan pemilik (1 Des 2026):

- Agen berjalan di **Data API kita** (server 148), bukan di Laravel Kominfo.
- LLM memakai **akun yang sekarang** dipakai `dispar.rantai.dev`.
- Cakupan: **halaman `/ai` + dock** di halaman lain, sama seperti v2.
- **Dua mode LLM, satu agen** (Opsi 1): `dataapi` memakai LLM dan kunci kita; `mandiri`
  memakai LLM dan kunci milik Dinas yang diatur di `.env` Laravel. Agen tetap satu, di Data
  API, sehingga kedua mode menjalankan kode, alat, dan prompt yang sama (§3.5).

**Arti "1:1 dengan live".** Fungsi dan tampilan sama dengan v2 pada baseline: alat, prompt,
jenis grafik, alur langkah, halaman `/ai`, dan dock. Isi jawaban tidak pernah persis sama
karena LLM tidak deterministik. Mode `dataapi` memakai model yang sama dengan live. Mode
`mandiri` bergantung pada model pilihan Dinas, yang wajib OpenAI-compatible dan mendukung
*tool calling*; kualitas jawabannya di luar kendali kita.

---

## 1. Tujuan dan batas

**Tujuan.** Pengguna portal Dinas bisa bertanya dalam bahasa sehari-hari tentang data
pariwisata DKI dan mendapat jawaban, langkah kueri, tabel, serta grafik yang sama dengan Jakpar
AI di `dispar.rantai.dev`.

**Di dalam cakupan:**

- Data API: endpoint agen (`/v1/ai/*`), port dari `platform-v2/lib/ai/` (agen, penjaga SQL,
  peta data, klien LLM).
- Laravel: fitur `Ai` yang meneruskan aliran respons, membatasi laju, dan mencatat log history.
- Nuxt: layer `ai` berisi halaman `/ai`, dock, komposer, daftar pesan, render grafik dan tabel;
  item nav "Jakpar AI".
- Tes di ketiga lapis dan pembaruan dokumen serah terima (§8).

**Di luar cakupan:**

- `/api/ai/ask` dan `/api/ai/text-to-sql` v2. UI v2 hanya memanggil `/api/ai/chat`
  (`features/ai/use-ai.ts`), jadi dua rute itu tidak dipakai siapa pun.
- Memindahkan v2 agar memakai agen Data API. Selama v2 dan Data API sama-sama punya agen, prompt
  dan aturan SQL ada di dua tempat (§9 J-6).
- Riwayat percakapan di server. Seperti v2, riwayat hanya ada di memori tab browser.

## 2. Arsitektur

```
Browser ──POST /_api/ai/chat──▶ Nuxt (proxy, sisipkan token frontend)
        ──POST /api/v1/ai/chat──▶ Laravel (throttle, LOG_HISTORY, StreamedResponse)
        ──POST /v1/ai/chat──▶ Data API 148 (agen + LLM_KEY)
                               ├─▶ LLM OpenAI-compatible
                               │     dataapi: opencode.ai, kunci kita
                               │     mandiri: endpoint + kunci Dinas (dikirim Laravel per request)
                               └─▶ ClickHouse dispar_app (readonly, silver.* + serving.*)
```

- Aliran respons berupa **NDJSON**, satu `AgentEvent` per baris, sama dengan v2:
  `status | step | step_done | chart | answer | done | error | ping`.
  Tiap lapis meneruskan baris apa adanya tanpa menampung seluruh respons.
- `ping` setiap 15 detik tetap dikirim. Cloudflare memutus koneksi yang diam lebih dari
  100 detik, dan rantai ini melewati dua proxy.
- SQL bebas **tidak pernah keluar dari server 148**, begitu pula kunci LLM kita. Laravel dan
  Nuxt hanya melihat pertanyaan dan hasil. Di mode `mandiri`, kunci Dinas lewat server 148
  untuk satu percakapan saja dan tidak disimpan maupun dicatat (§3.5).
- Data API sudah membaca ClickHouse sebagai `dispar_app` (profil `app_readonly`: readonly=1,
  30 detik, 100 ribu baris). Ini menjadi lapis kedua di bawah penjaga SQL.

## 3. Data API (`lakehouse/data-api/`)

### 3.1 Struktur

Fitur baru `data_api/features/ai/`, mengikuti pola fitur lain:

| Berkas | Isi | Sumber v2 |
|---|---|---|
| `router.py` | `POST /v1/ai/chat` (stream), `GET /v1/ai/status` | `app/api/ai/chat/route.ts` |
| `agen.py` | loop tool (`MAX_ITER` 10, hasil tool ≤ 8.000 karakter, riwayat 12 pesan), prompt sistem mode `ask`/`bi` | `lib/ai/agent.ts` |
| `penjaga_sql.py` | satu statement SELECT/WITH, hanya `silver.*`/`serving.*`, tanpa table function/SETTINGS/FORMAT, dibungkus `LIMIT` | `lib/ai/sql-guard.ts` |
| `peta_data.py` | katalog + statistik kolom untuk `search_data`/`describe_table`, cache 30 menit | `lib/ai/data-map.ts` |
| `llm.py` | klien `/chat/completions` (httpx), ulang pada 408/409/429/5xx (1,5 dtk lalu 4 dtk), header sesi | `lib/ai/llm.ts` |

Prompt sistem, deskripsi tool, dan jenis grafik (`bar hbar stacked line area pie scatter
treemap kpi table`) disalin **apa adanya** dari baseline, supaya jawaban setara dengan v2.

### 3.2 Kontrak

`POST /v1/ai/chat`, dengan token Bearer klien seperti endpoint lain:

```json
{ "mode": "ask" | "bi", "messages": [{ "role": "user" | "assistant", "content": "…", "queries": ["…"] }], "session": "…" }
```

- Validasi sama dengan v2: `content` dipotong 4.000 karakter, `queries` ≤ 4, pesan terakhir
  harus pertanyaan user (bila tidak: 400 berformat galat Data API), `session` hanya
  `[\w-]{1,64}`.
- Respons `200 application/x-ndjson`. Galat setelah aliran dimulai dikirim sebagai event
  `{"type":"error","message":…}`, bukan kode HTTP.
- `GET /v1/ai/status` → `{ "data": { "model": "…", "configured": true|false, "mode": "dataapi"|"mandiri" } }`.
  Kunci tidak pernah dikirim balik.
- Pemutusan koneksi oleh klien membatalkan panggilan LLM dan kueri berikutnya.

### 3.3 Batas biaya **[J-1]**

Di mode `dataapi`, tagihan LLM masuk ke akun kita, sementara portal dibuka publik. Selain batas
per IP di Laravel (§4), Data API memasang batas per **klien token**:

- paling banyak 4 percakapan berjalan bersamaan per klien, di kedua mode (beban ClickHouse
  tetap di server kita); selebihnya `429`;
- paling banyak 300 pertanyaan per klien per hari (WIB), **hanya mode `dataapi`**; selebihnya
  `429` dengan pesan "kuota harian Jakpar AI habis". Di mode `mandiri` tagihannya milik Dinas,
  jadi kuota harian tidak berlaku.

Angka disimpan di env (`AI_MAKS_SERENTAK`, `AI_MAKS_HARIAN`), penghitungnya di memori proses.
Proses dimulai ulang berarti hitungan hari itu ikut nol; ini dapat diterima.

### 3.4 Konfigurasi dan deploy

- Env baru `LLM_URL`, `LLM_MODEL`, `LLM_KEY` (nilai sama dengan stack v2), ditambah §3.3.
  Nilainya hanya di env server 148 lewat `scripts/deploy-data-api.sh`, **tidak pernah di repo**.
- Tanpa `LLM_KEY`: `status.configured=false` dan `chat` menjawab 503 `AI_TIDAK_DIKONFIGURASI`.
- Redeploy Data API mengubah server produksi, jadi perlu konfirmasi pemilik sebelum dijalankan.

### 3.5 Mode `mandiri`: LLM milik klien

Laravel menyertakan tiga header pada `POST /v1/ai/chat` dan `GET /v1/ai/status`:
`X-LLM-URL`, `X-LLM-Model`, dan `X-LLM-Key`. Tanpa ketiganya berarti mode `dataapi`. Bila hanya
sebagian yang terkirim, responsnya 400.

Aturan di Data API:

- **Hanya klien yang terdaftar** di env `AI_KLIEN_MANDIRI` (daftar nama klien token, mis.
  `dispar-server`) yang boleh mengirim header ini; klien lain mendapat 403.
- **Cegah SSRF**: server 148 ada di jaringan kantor, jadi URL dari klien tidak boleh dipakai
  untuk menjangkau jaringan dalam. URL wajib `https`, dan setiap alamat hasil resolusi DNS
  harus publik: bukan loopback, privat, link-local, CGNAT, atau multicast, baik IPv4 maupun
  IPv6. Koneksi dibuat ke alamat yang sudah diperiksa itu, dan redirect tidak diikuti. Bila
  syarat ini tidak terpenuhi, responsnya 400 `LLM_URL_DITOLAK`.
- **Kunci hanya hidup selama satu request**: tidak disimpan, tidak masuk cache, dan tidak
  dicatat. Log akses tidak memuat header `X-LLM-*`. Pesan galat dari LLM disaring dulu
  sebelum diteruskan sebagai event `error`, supaya kunci tidak ikut terbawa.
- Jalur agen, alat, prompt, dan penjaga SQL sama persis dengan mode `dataapi`. Yang berganti
  hanya URL, model, dan kunci di `llm.py`. Header sesi `x-opencode-session` hanya dikirim di
  mode `dataapi`.
- `GET /v1/ai/status` di mode `mandiri` menjawab `configured=true` dan `mode="mandiri"`.
  Model diambil dari header, dan tidak ada panggilan ke LLM untuk mengujinya.

## 4. Laravel (`port/service-data-statistik/backend/`)

Fitur baru `app/Features/Ai/`, mengikuti pola fitur lain dengan aturan `tests/Arch`:

- `POST /api/v1/ai/chat`. Body divalidasi ulang dengan batas yang sama seperti §3.2, maksimal
  64 KB. Request diteruskan ke Data API lewat `DataApiStream` (di-extend untuk POST), lalu
  dikembalikan sebagai `StreamedResponse` NDJSON dengan `flush()` per baris.
- `GET /api/v1/ai/status`. Respons diteruskan dari Data API, cache 60 detik.
- **Throttle `ai` per IP [J-2]: 6 pertanyaan per menit dan 60 per hari.** Ini terpisah dari
  `throttle:api`; galatnya `429` dengan format galat portal.
- **Tanpa snapshot**: jawaban AI tidak disimpan ke Oracle. Bila Data API mati, responsnya 503
  `UPSTREAM_UNAVAILABLE`.
- **LOG_HISTORY** modul `ai`, aksi `chat`, berisi mode, jumlah pesan, status akhir
  (`done`/`error`/`putus`), jumlah langkah, dan durasi. **Teks pertanyaan dan jawaban tidak
  dicatat [J-3].**
- **Saklar mode** di `.env` backend: `AI_MODE=dataapi|mandiri` (default `dataapi`). Untuk
  `mandiri`, isi juga `AI_LLM_URL`, `AI_LLM_MODEL`, dan `AI_LLM_KEY`, lalu Laravel mengirimnya
  sebagai header §3.5. Bila `mandiri` tapi salah satu nilai kosong, `status` menjawab
  `configured=false` tanpa memanggil Data API, dan `chat` menjawab 503
  `AI_TIDAK_DIKONFIGURASI`. `deploy/backend.env.example` hanya memuat placeholder. Kunci tidak
  pernah masuk log Laravel atau LOG_HISTORY. Mengganti mode cukup dengan mengubah `.env` lalu
  `php artisan config:cache`; halaman pengaturan admin tidak dibuat **[J-7]**.
- Throttle J-2 berlaku di kedua mode.
- `deploy/backend/nginx.conf`: lokasi `/api/v1/ai/chat` memakai `fastcgi_buffering off` dan
  `fastcgi_read_timeout 300s`, sama seperti ekspor. Panduan bare metal di `deploy/README.md`
  ikut diperbarui.

## 5. Frontend Nuxt (`port/front-end-data-statistik/`)

- **Proxy `/_api`** saat ini hanya menerima GET/HEAD. Ditambah satu pengecualian eksplisit:
  `POST /_api/ai/chat` dengan body ≤ 64 KB. Body tersebut diteruskan, lalu respons dialirkan
  tanpa buffer. Metode lain untuk rute lain tetap 405.
- Layer baru `layers/ai/`, port dari `features/ai/`:
  - `pages/ai.vue`: halaman penuh dengan saran pertanyaan dan mode Tanya/BI;
  - `components/`: dock, komposer, pesan, mini-markdown, grafik dari `ChartSpec` (pakai
    `vue-echarts` yang sudah ada), tabel hasil, unduh;
  - `composables/useAi.ts`: membaca stream NDJSON, menyimpan state percakapan per tab, dan
    menghentikan aliran lewat `AbortController`.
- `ai.css` disalin byte-per-byte, mengikuti aturan paritas SPEC portal §5.4. Ikon memakai
  `lucide-vue-next` yang sudah ada.
- **Nav**: item "Jakpar AI" (`/ai`) kembali muncul di posisi yang sama dengan v2. Dock dipasang
  di layout, tetapi disembunyikan di `/ai`.
- Pesan "LLM belum dikonfigurasi" muncul bila `status.configured=false`. Galat 429 tampil
  sebagai pesan yang ramah di percakapan.

## 6. Paritas

Jawaban LLM tidak deterministik, jadi paritas jawaban tidak diuji.

- **Visual**: `/ai` keadaan kosong (1440 dan 390), dock tertutup dan terbuka di satu halaman
  lain. Pengecualian "Nav AI" di `tests/parity/bantu.ts` dihapus, karena header kini bisa
  dibandingkan utuh.
- **Render event**: satu rekaman NDJSON nyata dari v2 diputar ke kedua sisi. Yang dibandingkan
  adalah hasil render langkah, tabel, grafik, dan jawaban dari event yang sama.

## 7. Tes

| Lapis | Yang diuji |
|---|---|
| Data API (pytest) | penjaga SQL (kasus v2 + bypass: komentar, string, `lake.`, table function, multi-statement); loop agen dengan LLM palsu (tool berurutan, `MAX_ITER`, hasil terpotong, pembatalan); batas §3.3 (kuota harian hanya mode `dataapi`); validasi body; `status` tanpa kunci; mode `mandiri`: klien tak terdaftar 403, header sebagian 400, URL `http`/loopback/privat/IPv6 lokal/redirect ditolak, kunci tidak muncul di log maupun event `error`, LLM palsu menerima URL, model, dan kunci dari header |
| Laravel (Pest) | stream diteruskan per baris; throttle 6/menit dan 60/hari; LOG_HISTORY tanpa teks; 503 saat Data API mati; 401 tanpa token; body > 64 KB ditolak; `AI_MODE=mandiri` mengirim header §3.5, `dataapi` tidak; `mandiri` tanpa kunci → `configured=false`/503; kunci tidak ada di log |
| Nuxt (Vitest) | parser NDJSON (baris terpotong antar-chunk, `ping` diabaikan); `useAi` (status, langkah, grafik, error, batal); proxy: POST hanya untuk `ai/chat` |
| e2e (Playwright) | fixture server memutar NDJSON terekam: kirim pertanyaan, langkah tampil, grafik muncul, tombol berhenti, nav ke `/ai` menyembunyikan dock |

Fixture server (`tools/fixture-server/`) mendapat rekaman `POST /v1/ai/chat` dan
`GET /v1/ai/status`, sehingga CI tidak memanggil LLM.

## 8. Dokumen yang diperbarui

Disesuaikan dengan generator `scripts/dokumen/bangun.py`:

- `docs/data-api/openapi.yaml` dan OpenAPI Laravel;
- skenario dan unit testing (modul AI);
- data diagram (alur stream);
- manual book pengguna (cara bertanya, batas harian);
- panduan deploy (env Data API, nginx, cara memilih mode `dataapi`/`mandiri`, syarat model:
  OpenAI-compatible dengan *tool calling*);
- SPEC portal §1: AI dipindah dari "di luar cakupan" ke rujukan dokumen ini.

## 9. Keputusan terbuka

| Kode | Default | Alternatif |
|---|---|---|
| J-1 | Data API: 4 serentak, 300 per hari per klien | angka lain; atau tanpa batas harian |
| J-2 | Laravel: 6 per menit, 60 per hari per IP | angka lain |
| J-3 | LOG_HISTORY tanpa teks pertanyaan | catat teks (pertimbangkan data pribadi pengguna) |
| J-4 | Model dan provider sama dengan v2 | model khusus portal |
| J-5 | Mode BI ikut di-port | hanya mode Tanya |
| J-6 | Agen ada di dua tempat (v2 dan Data API) | follow-up: v2 memanggil agen Data API agar satu sumber |
| J-7 | Mode dipilih lewat `.env` Laravel | halaman pengaturan admin di portal |
| J-8 | Mode `mandiri` hanya untuk klien di `AI_KLIEN_MANDIRI` (awal: `dispar-server`) | semua klien token |

## 10. Urutan kerja dan jalur rilis

1. Data API: fitur `ai` + tes → PR di DisparDataPlatform.
2. Laravel: fitur `Ai` + nginx + tes.
3. Nuxt: proxy POST, layer `ai`, nav, dan dock + tes + paritas.
4. Dokumen §8.

Langkah 2 dan 3 bisa berjalan paralel setelah kontrak §3.2 terkunci; keduanya cukup memakai
fixture server. Semua berkas mendarat di DisparDataPlatform dulu. MR GitLab klien tetap Draft
sampai pemilik meminta perubahan ini dilipat ke sana. Deploy Data API ke 148 menunggu
konfirmasi terpisah.
