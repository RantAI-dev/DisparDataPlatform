# Flowchart Jakpar AI

Layer Nuxt `ai` (halaman `/ai` dan dock di semua halaman lain), fitur Laravel `Features/Ai` dengan
modul log `ai`. Agen, penjaga SQL, dan klien LLM berjalan di Data API; Laravel dan Nuxt hanya
meneruskan aliran. Tanpa snapshot dan tanpa cache untuk chat.

Rute halaman: `/ai`.

| Rute API (nama) | Laravel | Data API | Kelas |
|---|---|---|---|
| `ai.chat` | `POST /api/v1/ai/chat` | `POST /v1/ai/chat` (NDJSON) | P |
| `ai.status` | `GET /api/v1/ai/status` | `GET /v1/ai/status` | P |

## Chat

```mermaid
flowchart TD
    B["Browser: POST /_api/ai/chat"] --> N{"Proxy Nuxt: POST hanya ai/chat,<br/>body ≤ 64 KB?"}
    N -- tidak --> E4N["405 / 413"]
    N -- ya --> T{"throttle ai per IP<br/>6/menit, 60/hari"}
    T -- lewat --> E429["429"]
    T -- ok --> V{"body valid?"}
    V -- tidak --> E422["422 INVALID_PARAM"]
    V -- ya --> M{"AI_MODE"}
    M -- dataapi --> D["POST /v1/ai/chat"]
    M -- mandiri --> K{"AI_LLM_URL/MODEL/KEY lengkap?"}
    K -- tidak --> E503C["503 AI_TIDAK_DIKONFIGURASI"]
    K -- ya --> DH["POST /v1/ai/chat + X-LLM-URL/Model/Key"]
    D --> R{"Data API menjawab?"}
    DH --> R
    R -- tak terjangkau --> E503["503 UPSTREAM_UNAVAILABLE"]
    R -- galat sebelum aliran --> EG["status + kode Data API diteruskan<br/>(400/403/429/503)"]
    R -- 200 NDJSON --> S["teruskan baris apa adanya, flush per baris<br/>(status, step, step_done, chart, answer, ping)"]
    S --> F{"akhir aliran"}
    F -- done --> L1["LOG_HISTORY status done + langkah"]
    F -- error --> L2["LOG_HISTORY status error"]
    F -- browser putus / tanpa done --> L3["LOG_HISTORY status putus,<br/>aliran ke Data API ditutup"]
```

## Status

```mermaid
flowchart TD
    P["GET /ai (atau dock dibuka)"] --> S["ai.status"]
    S --> M{"AI_MODE"}
    M -- "mandiri, konfigurasi tak lengkap" --> NF["configured = false<br/>(tanpa memanggil Data API)"]
    M -- "dataapi / mandiri lengkap" --> C{"cache 60 s?"}
    C -- ya --> OK["model, configured, mode"]
    C -- tidak --> D["GET /v1/ai/status"] --> OK
    NF --> UI["UI: LLM belum dikonfigurasi"]
```
