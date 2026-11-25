# Ekspos Tunnel `data-api.rantai.dev` (Fase 0)

Dokumen ini menyiapkan **langkah** untuk mengekspos `dispar-data-api` lintas
server. Fase 0 **tidak** mengubah Cloudflare Tunnel, Portainer, Env stack, atau
container apa pun. Semua tindakan di bawah adalah operasi produksi dan menunggu
konfirmasi pemilik.

## Topologi yang dituju

```text
Internet
  └─ https://data-api.rantai.dev
       └─ Cloudflare Tunnel `dispar-cloudflared` (host network)
            └─ http://localhost:13040
                 └─ container dispar-data-api (uvicorn :8080)
                      └─ ClickHouse akun dispar_app (read-only)
```

Di host lakehouse, port **13040** dipetakan ke port container **8080**. Data API
hanya membaca `gold.*`, `silver_sdi.*`, dan `_meta.*` lewat akun `dispar_app`;
tidak ada akses `bronze.*` dari aplikasi.

## Prasyarat

- Image `dispar-data-api` sudah dibangun dari `lakehouse/data-api/` (lihat
  `README.md` di folder yang sama).
- Container belum menjadi bagian `lakehouse/compose.yaml` pada commit ini.
  Menambah service adalah perubahan stack produksi; jangan lakukan tanpa
  persetujuan. Contoh pemetaan yang dituju:

  ```yaml
  dispar-data-api:
    build:
      context: ./data-api
    container_name: dispar-data-api
    environment:
      CH_URL: http://lake-clickhouse:8123
      CH_USER: dispar_app
      CH_PASSWORD: ${CH_APP_PASSWORD}
      DATA_API_TOKENS: ${DATA_API_TOKENS}
      PORT: 8080
    ports:
      - "127.0.0.1:13040:8080"
    networks: [lakenet]
  ```

  `127.0.0.1:13040` lebih aman daripada `0.0.0.0:13040`: hanya cloudflared di
  host yang bisa menjangkaunya.

## 1. Siapkan token terpisah

Format `DATA_API_TOKENS` adalah `nama:sha256hex`, dipisah koma. Format ini sudah
didukung `data_api/shared/konfigurasi.py`; tidak ada perubahan kode yang perlu.
Nama yang dipakai:

| Nama | Pemakai | Hak |
|---|---|---|
| `portal-dinas` | Laravel Scheduler di server Dinas (sinkron Oracle 03:00) | seluruh endpoint baca `/v1/*` |
| `dagster` | pipeline Dagster di host lakehouse | sama + `POST /v1/admin/cache/flush` |

Buat hash dari token mentah di mesin yang menyimpan token (jangan pernah commit
token mentah):

```bash
printf %s "$TOKEN_PORTAL_DINAS" | sha256sum | cut -c1-64
printf %s "$TOKEN_DAGSTER" | sha256sum | cut -c1-64
```

Susun Env berikut **hanya di Portainer stack / mesin host**, bukan di repo:

```dotenv
# placeholder — nilai asli tidak boleh masuk git
DATA_API_TOKENS=portal-dinas:<sha256-portal-dinas>,dagster:<sha256-dagster>
```

Nama token ikut tercatat di log (hanya nama, bukan token); `dagster` adalah
satu-satunya nama yang boleh memanggil flush cache. Token lama tetap kompatibel:
daftar boleh berisi satu nama saja, dan urutan nama tidak penting.

## 2. Tambah route tunnel

Di konfigurasi Cloudflare Tunnel `dispar-cloudflared` (dashboard Cloudflare atau
API tunnel milik pemilik), tambahkan ingress:

```yaml
- hostname: data-api.rantai.dev
  service: http://localhost:13040
```

Lalu arahkan DNS `data-api.rantai.dev` (CNAME) ke tunnel yang sama dengan
`dispar.rantai.dev`. Tidak perlu membuka port baru di firewall publik.

## 3. Verifikasi

```bash
# kesehatan tanpa token (endpoint ini publik)
curl -fsS https://data-api.rantai.dev/v1/health

# endpoint ber-token: harus 200 untuk token portal-dinas
curl -fsS -H "Authorization: Bearer $TOKEN_PORTAL_DINAS" \
  'https://data-api.rantai.dev/v1/katalog?tier=primer'

# token dagster boleh flush; token portal-dinas harus 401
curl -fsS -X POST -H "Authorization: Bearer $TOKEN_DAGSTER" \
  https://data-api.rantai.dev/v1/admin/cache/flush
```

Rollback: hapus ingress `data-api.rantai.dev` dari tunnel dan hentikan container
`dispar-data-api`. `dispar.rantai.dev` dan `dispar2.rantai.dev` tidak terpengaruh
karena route-nya terpisah.
