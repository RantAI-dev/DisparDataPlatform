# Runbook Deploy — Medallion Fase 3 (Dagster → Data API → dispar-v2 → RBAC)

Panduan **urutan pasti** menayangkan Fase 3 Medallion ke
<https://dispar.rantai.dev> dan `dispar-data-api`, tanpa downtime data.

Ditulis untuk dijalankan sendiri, sekali baca sampai habis. **Jangan lompat
urutan**: setiap langkah mengandalkan langkah sebelumnya. Tidak ada langkah di
sini yang boleh dijalankan sebelum seluruh verifikasi langkah sebelumnya lulus.

> **Produksi hidup.** Baca `docs/DEPLOY-RUNBOOK.md` untuk akses Portainer,
> jebakan Env stack, dan pola rollback container. Dokumen ini hanya memuat
> urutan yang khas medallion.

Konteks singkat:

| Sebelum | Sesudah |
|---|---|
| app & API baca `serving.*`, `silver.*`, `konform.*`, `lake.bronze_file.*` | `gold.mart_*`, `silver_sdi.*`, `_meta.v_katalog*` |
| Dagster bercabang (`konform` vs `curated_gold`) | satu jalur linier + flush cache di ujung |
| `dispar_app` punya grant lebar `ON *.*` (hanya `readonly=1` yang menahan) | grant sempit: `gold.*`, `silver_sdi.*`, metadata katalog, `_meta.v_katalog*` |

Artefak yang dipakai runbook ini (semua sudah ada di branch
`feat/medallion-fase3`):

| Berkas | Isi |
|---|---|
| `lakehouse/orchestrate/dispar_orchestrate/definitions.py` | graf linier 15 aset |
| `lakehouse/transform/katalog.py` | `gold.mart_katalog_medallion` |
| `lakehouse/clickhouse/sql/29-dim-fase3-v2.sql` | `silver.dim_*_v2` (persiapan cutover) |
| `lakehouse/scripts/cutover_dimensi.py` | verifikasi + tukar nama dimensi (dry-run bawaan) |
| `lakehouse/clickhouse/rbac/01-grant-dispar-app.sql` | kunci RBAC |
| `lakehouse/clickhouse/rbac/02-uji-negatif.sh` | uji negatif RBAC |
| `lakehouse/clickhouse/rbac/03-rollback-rbac.sql` | rollback RBAC |
| `lakehouse/clickhouse/rbac/04-bersih-bersih-schema-lama.sql` | drop schema lama (belum dijalankan) |

---

## 0. Prasyarat (sekali, sebelum hari-H)

```bash
# di laptop
git checkout feat/medallion-fase3
cd platform-v2 && ./node_modules/.bin/tsc --noEmit && ./node_modules/.bin/next build
cd ../lakehouse/data-api && .venv/bin/python -m pytest -q
cd ../ingest && .venv/bin/python -m pytest -q

export CH_URL=http://192.168.18.148:18123 CH_USER=dispar CH_PASSWORD=…   # akun pipeline
```

Yang harus hijau sebelum mulai:

1. `tsc` + `next build` lulus; `pytest` data-api 420 lulus; ingest 352 lulus.
2. Paritas Fase 1 & 2 **0 selisih**:
   ```bash
   lakehouse/ingest/.venv/bin/python lakehouse/scripts/paritas_fase1.py
   lakehouse/ingest/.venv/bin/python lakehouse/scripts/paritas_fase2.py
   ```
3. `gold.mart_katalog_medallion` sudah ada di .148 dan terisi (dibangun manual
   saat pengembangan; aset Dagster akan menjaganya setiap hari):
   ```bash
   curl -s "$CH_URL/?user=dispar&password=$CH_PASSWORD" --data-binary \
     "SELECT layer, count() FROM gold.mart_katalog_medallion GROUP BY layer ORDER BY layer FORMAT TSV"
   # bronze ~298, silver_sdi ~296, silver_core ~31, gold 19
   ```
4. `silver.dim_*_v2` sudah dibangun (boleh dijalankan sekarang — hanya nama baru):
   ```bash
   lakehouse/ingest/.venv/bin/python - <<'PY'
   import os, pathlib, re, clickhouse_connect
   ch = clickhouse_connect.get_client(host="192.168.18.148", port=18123,
        username=os.environ["CH_USER"], password=os.environ["CH_PASSWORD"])
   sql = re.sub(r"--[^\n]*", "", pathlib.Path("lakehouse/clickhouse/sql/29-dim-fase3-v2.sql").read_text())
   for s in filter(None, (x.strip() for x in sql.split(";"))):
       ch.command(s)
   print("dim_*_v2 siap")
   PY
   ```
5. Konfirmasi pemilik: **jendela deploy** (deploy Dagster + API + app ±10 menit)
   dan **jendela RBAC** (setelah 48 jam).

---

## 1. Dagster lebih dulu (paling penting)

Tujuan: `gold_p0`/`gold_p1`/`gold_katalog` mulai diperbarui **harian** sebelum
konsumen membaca Gold. Tanpa langkah ini, mart hanya segar sekali (hasil build
manual) dan cache Data API tidak pernah ter-flush otomatis.

```bash
scripts/deploy-dagster.sh --cek      # build + smoke + cek server (tidak mengubah apa pun)
scripts/deploy-dagster.sh            # kirim image & swap container lake-dagster
```

Verifikasi:

```bash
# 1. container hidup & definisi memuat aset baru
curl -s http://192.168.18.148:13030/server_info | head -c 200

# 2. graf linier: silver_sdi → quality_gate → silver_core → curated_gold →
#    gold_p0 → gold_p1 → gold_katalog → gold_iceberg → flush_data_api
curl -s -X POST http://192.168.18.148:13030/graphql \
  -H 'Content-Type: application/json' \
  -d '{"query":"{assetNodes{assetKey{path}}}"}' | python3 -m json.tool | grep -E 'silver_sdi|silver_core|gold_katalog' 
```

3. Jalankan **satu kali** seluruh pipeline (boleh dari UI Dagster: *Runs →
   Launch run* → job `refresh_lakehouse`, atau mutation `launchRun`):

```bash
curl -s -X POST http://192.168.18.148:13030/graphql -H 'Content-Type: application/json' -d '{
 "query":"mutation{launchRun(executionParams:{selector:{jobName:\"refresh_lakehouse\"},runConfigData:{}}) {run {runId status}}}"
}'
```

Tunggu sampai semua aset hijau (±30–60 menit, tergantung SDI). Setelah selesai:

```bash
# mart segar & katalog bertambah barisnya (bukan kosong)
curl -s "$CH_URL/?user=dispar&password=$CH_PASSWORD" --data-binary \
  "SELECT max(terakhir_update) FROM gold.mart_katalog_medallion FORMAT TSV"
```

Rollback: pola container swap yang sama seperti `scripts/deploy-dagster.sh`;
container lama tersimpan sebagai `lake-dagster-rollback-<sha>`:

```bash
# stop baru → rename ke -gagal, kembalikan rollback → start (lewat Portainer API)
curl -sk -X POST -H "X-API-Key: $PORTAINER_API_KEY" \
  "https://192.168.18.148:9443/api/endpoints/3/docker/containers/lake-dagster/stop?t=10"
curl -sk -X POST -H "X-API-Key: $PORTAINER_API_KEY" \
  "https://192.168.18.148:9443/api/endpoints/3/docker/containers/lake-dagster/rename?name=lake-dagster-gagal-$(git rev-parse --short HEAD)"
curl -sk -X POST -H "X-API-Key: $PORTAINER_API_KEY" \
  "https://192.168.18.148:9443/api/endpoints/3/docker/containers/lake-dagster-rollback-<sha>/rename?name=lake-dagster"
curl -sk -X POST -H "X-API-Key: $PORTAINER_API_KEY" \
  "https://192.168.18.148:9443/api/endpoints/3/docker/containers/lake-dagster/start"
```

> **Catatan:** jangan deploy Dagster bersamaan dengan `refresh_lakehouse` yang
> sedang jalan — skrip menolak, dan itu benar.

---

## 2. Data API (`dispar-data-api`)

Konsumen baca `gold.mart_*` + `silver_sdi.*`; kontrak REST & golden tidak
berubah (`meta.source` tetap label lama yang dikunci `openapi.yaml`).

```bash
scripts/deploy-data-api.sh --cek
scripts/deploy-data-api.sh
```

Verifikasi (token portal dari `DATA_API_TOKENS`, jangan cetak nilainya):

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://192.168.18.148:13040/v1/health   # 200

# dataset explorer: 200 + jumlah baris masuk akal
curl -s -H "Authorization: Bearer $TOKEN" \
  "http://192.168.18.148:13040/v1/dataset/<slug>/baris?size=2" | python3 -m json.tool | head -30

# katalog: `layer_counts` masih sama seperti sebelum deploy
curl -s -H "Authorization: Bearer $TOKEN" \
  "http://192.168.18.148:13040/v1/katalog?size=1" | python3 -c \
  'import json,sys; d=json.load(sys.stdin)["data"]; print(d["layer_counts"])'
```

Uji panggung dari laptop (butuh `CH_*` akun app):

```bash
cd lakehouse/data-api && CH_URL=http://192.168.18.148:18123 CH_USER=dispar_app \
  CH_PASSWORD=… .venv/bin/python -m pytest -q -m panggung
# Hanya 2 kegagalan lama test_atlas_live.py::test_spasial_* yang boleh ada.
```

Rollback: `dispar-data-api-rollback-<sha>` dibuat otomatis oleh skrip; pola
rename sama seperti di atas (`containers/dispar-data-api/...`).

---

## 3. dispar-v2

```bash
git push origin feat/medallion-fase3:main    # prasyarat deploy-v2.sh (HEAD harus di origin/main)
scripts/deploy-v2.sh
```

> Skrip menolak bila `HEAD` belum ada di `origin/main`. Bila stack masih
> menarik dari repo lama, dorong juga ke sana (`git push lama main`) — lihat
> `docs/DEPLOY-RUNBOOK.md`. Jangan lupa **Env stack lengkap** bila memakai jalur
> redeploy stack, bukan jalur image swap.

Verifikasi cepat (semua harus 200 dan tidak ada error di log container):

```bash
for u in / /sdi /medallion /gmti /gmti/map /spatial /gci /gpci /katalog; do
  printf '%-12s %s\n' "$u" "$(curl -s -o /dev/null -w '%{http_code}' https://dispar.rantai.dev$u)"
done

# explorer dataset (satu slug yang datanya besar + satu yang kecil)
for s in data_jumlah_wisatawan_mancanegara_berdasarkan_kebangsaan atlas_restoran; do
  curl -s -o /dev/null -w "$s %{http_code}\n" "https://dispar.rantai.dev/sdi/$s"
done

# API internal explorer
curl -s https://dispar.rantai.dev/api/sdi/medallion | python3 -c \
 'import json,sys; d=json.load(sys.stdin); print(d["counts"]); print(d["ringkas"]["lapis"])'
```

Angka di `/medallion` harus cocok dengan katalog ClickHouse langkah 0.3
(bronze ~298, silver_sdi ~296, silver_core ~31, gold 19).

Rollback: otomatis (skrip swap balik bila `:13032`/publik bukan 200). Manual:
stop `dispar-v2` → rename `dispar-v2-gagal-<sha>` → rename
`dispar-v2-rollback-<sha>` → `dispar-v2` → start.

---

## 4. Verifikasi paritas menyeluruh (gerbang sebelum RBAC)

```bash
# 1. angka antar-lapisan: gold vs sumber
lakehouse/ingest/.venv/bin/python lakehouse/scripts/paritas_fase1.py
lakehouse/ingest/.venv/bin/python lakehouse/scripts/paritas_fase2.py

# 2. explorer: silver_sdi vs silver lama (harus identik, `id` dikecualikan)
curl -s "$CH_URL/?user=dispar&password=$CH_PASSWORD" --data-binary "
SELECT count() FROM (
  SELECT name FROM system.tables WHERE database='silver' AND engine='View'
  EXCEPT SELECT name FROM system.tables WHERE database='silver_sdi') FORMAT TSV"

# 3. GMTI: 1.105 titik, meta 8.331/4.041/4.290
curl -s https://dispar.rantai.dev/api/spatial | python3 -c \
 'import json,sys; d=json.load(sys.stdin); print(len(d.get("points",[])))'

# 4. halaman yang bergantung Gold: /gci /gpci /dashboard/wisman /dashboard/pdrb-ekraf
```

Semua wajib **0 selisih**. Kalau ada yang tidak nol: **jangan lanjut ke RBAC**;
rollback langkah 2/3 lebih dulu dan catat selisihnya.

---

## 5. Diamkan 48 jam

Tidak ada perubahan. Yang dipantau:

- Dagster: 2× `refresh_lakehouse` selesai hijau (02:00), termasuk `gold_katalog`
  dan `flush_data_api`.
- `https://dispar.rantai.dev` 200; tidak ada `ACCESS_DENIED` di log.
- `gold.mart_katalog_medallion` bertambah `terakhir_update` setiap hari.
- Keluhan pengguna: nol.

Baru setelah itu lanjut ke langkah 6.

---

## 6. Kunci RBAC (siapkan → terapkan)

> Berkas SQL sudah ada, tetapi **belum pernah dijalankan**. Baca daftar grant di
> `01-grant-dispar-app.sql` lebih dulu; di situ juga tercatat satu **eksepsi
> sementara** untuk route Hotel POC (`serving.mart_hotel_scraped_booking`).

```bash
# 1. (disarankan) migrasikan /api/hotels/scraped ke gold.mart_hotel_scraped
#    lebih dulu, lalu hapus blok "EKSEPSI SEMENTARA" di skrip grant.
# 2. terapkan
clickhouse-client -h 192.168.18.148 --port 19000 --user dispar --password "$CH_PASSWORD" \
  --multiquery < lakehouse/clickhouse/rbac/01-grant-dispar-app.sql

# 3. uji negatif (wajib lulus semua)
CH_URL=http://192.168.18.148:18123 CH_APP_USER=dispar_app CH_APP_PASSWORD=… \
  bash lakehouse/clickhouse/rbac/02-uji-negatif.sh

# 4. uji asap app setelah RBAC
for u in / /sdi /medallion /gmti /spatial /gci /gpci; do
  printf '%-12s %s\n' "$u" "$(curl -s -o /dev/null -w '%{http_code}' https://dispar.rantai.dev$u)"
done
```

Yang **wajib** ditolak: `SELECT 1 FROM lake.\`bronze_file.gmti_ibadah\``,
`silver.wisman`, `_staging.*`, `_silver_meta.*`, `system.tables`, dan
`serving.mart_wisman` → `ACCESS_DENIED`.

Rollback: `03-rollback-rbac.sql` (mengembalikan grant lebar 2026-11-25).

> **Kenapa `lake.bronze_meta.*` tetap diberi grant?** Explorer & AI membaca
> judul/deskripsi/daftar kolom dataset dari sana. Itu metadata katalog, bukan
> data Bronze. Bila nanti dipindah ke `_meta`, cabut grant `lake.*` sepenuhnya.

---

## 7. Cutover dimensi (EXCHANGE/RENAME) — **sebelum** membersihkan `konform.*`

> **Urutan berbeda dari rencana awal** (`bersih-bersih → EXCHANGE`). Skrip
> `29-dim-fase3-v2.sql` membangun `silver.dim_*_v2` **dari** `konform.dim_*`,
> dan pipeline menjalankannya setiap hari. Kalau `konform.*` di-drop lebih dulu,
> build `_v2` gagal. Maka: tukar dimensi dulu, tunggu satu siklus, baru drop.

```bash
# 1. pratinjau (dry-run): baris, cakupan lama vs baru per dimensi
lakehouse/ingest/.venv/bin/python lakehouse/scripts/cutover_dimensi.py

# 2. tukar (atomik per dimensi; skrip mencetak perintah rollback-nya)
lakehouse/ingest/.venv/bin/python lakehouse/scripts/cutover_dimensi.py --terapkan
```

Verifikasi setelah tukar:

```bash
curl -s "$CH_URL/?user=dispar&password=$CH_PASSWORD" --data-binary "
SELECT 'negara', count() FROM silver.dim_negara
UNION ALL SELECT 'wilayah', count() FROM silver.dim_wilayah
UNION ALL SELECT 'periode', count() FROM silver.dim_periode
UNION ALL SELECT 'pintu', count() FROM silver.dim_pintu_masuk FORMAT TSV"
# negara 721, wilayah 1600, periode 16801, pintu 32

# gate wisman harus tetap lulus (memakai match_key dimensi baru)
lakehouse/ingest/.venv/bin/python -c "
from dispar_ingest.refresh import refresh_wisman; print(refresh_wisman())"
```

Rollback: jalankan perintah `RENAME` yang dicetak skrip (kembalikan `_lama`),
atau `cutover_dimensi.py` dengan `sql_balik` per dimensi.

Satu siklus Dagster setelah cutover harus tetap hijau (view `20-silver-wisman`,
`21-silver-curated`, dan mart P0 memakai `match_key` yang dipertahankan).

---

## 8. Bersih-bersih schema lama (destruktif, tidak bisa dibatalkan)

Prasyarat: langkah 6 lulus, langkah 7 stabil ≥ 1 siklus harian, dan
`/api/hotels/scraped` sudah tidak membaca `serving.*`.

```bash
# 1. pastikan tidak ada pembaca tertinggal
grep -rn "FROM serving\.\|FROM silver\.\`\|silver\.wisman" \
  platform-v2/ lakehouse/data-api/ --include=*.ts --include=*.tsx --include=*.py | grep -v node_modules | grep -v ".next"

# 2. bangkitkan daftar 296 view silver lama (lihat blok D di berkas)
# 3. jalankan drop (periksa dulu isi berkasnya!)
clickhouse-client -h 192.168.18.148 --port 19000 --user dispar --password "$CH_PASSWORD" \
  --multiquery < lakehouse/clickhouse/rbac/04-bersih-bersih-schema-lama.sql

# 4. katalog medallion dibangun ulang oleh Dagster malam itu; atau paksa:
#    jalankan aset gold_katalog di Dagster UI
```

Verifikasi: `SELECT count() FROM system.tables WHERE database='serving'` → 0;
`konform` → 0; `gold.mart_katalog_medallion` tidak lagi memuat baris
`silver_core` untuk view yang di-drop.

Rollback: **tidak ada** — hanya restore backup. Pastikan backup
`lakehouse/ingest` (aset `ops_backup_maintenance`) sukses malam sebelumnya.

---

## Ringkasan urutan & gerbang

| # | Langkah | Gerbang lanjut |
|---|---|---|
| 0 | Prasyarat & build | tsc, next build, pytest, paritas 0 |
| 1 | Dagster | 1 run `refresh_lakehouse` hijau, `gold_katalog` terisi |
| 2 | Data API | `/v1/health` 200, panggung hanya 2 gagal lama |
| 3 | dispar-v2 | semua halaman 200, `/medallion` cocok katalog |
| 4 | Paritas | 0 selisih fase1 & fase2, explorer identik |
| 5 | Diam 48 jam | 2× pipeline hijau, nol keluhan |
| 6 | RBAC | uji negatif lulus semua |
| 7 | Cutover dimensi | cakupan tidak turun, gate wisman lulus |
| 8 | Bersih-bersih | satu siklus harian stabil setelah langkah 7 |
