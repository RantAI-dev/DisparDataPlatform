#!/usr/bin/env bash
# Uji negatif RBAC `dispar_app` (Fase 3.4) — JANGAN dijalankan sebelum
# 01-grant-dispar-app.sql diterapkan.
#
# Yang diuji: setiap objek yang TIDAK boleh dibaca harus ditolak ClickHouse
# dengan ACCESS_DENIED, dan objek yang memang dipakai app harus tetap 200.
#
# Pemakaian:
#   CH_URL=http://192.168.18.148:18123 CH_APP_USER=dispar_app \
#   CH_APP_PASSWORD=... ./02-uji-negatif.sh
#
# Keluar dengan kode 1 bila ada asersi yang gagal.

set -uo pipefail

CH_URL="${CH_URL:-http://localhost:18123}"
CH_APP_USER="${CH_APP_USER:-dispar_app}"
CH_APP_PASSWORD="${CH_APP_PASSWORD:?CH_APP_PASSWORD wajib diisi dari Env stack Portainer}"
gagal=0

# jalankan <sql> → cetak status http + potongan respons
jalankan() {
  local sql="$1"
  curl -s -o /tmp/opencode/rbac_body.txt -w '%{http_code}' \
    "$CH_URL/?user=$CH_APP_USER&password=$CH_APP_PASSWORD" --data-binary "$sql"
}

harus_ditolak() {
  local label="$1" sql="$2" kode
  kode=$(jalankan "$sql")
  if [[ "$kode" == "403" ]] || grep -q "ACCESS_DENIED" /tmp/opencode/rbac_body.txt; then
    echo "OK   ditolak: $label"
  else
    echo "GAGAL  $label TIDAK ditolak (HTTP $kode): $(head -c 140 /tmp/opencode/rbac_body.txt)"
    gagal=1
  fi
}

harus_boleh() {
  local label="$1" sql="$2" kode
  kode=$(jalankan "$sql")
  if [[ "$kode" == "200" ]]; then
    echo "OK   boleh:   $label"
  else
    echo "GAGAL  $label ditolak (HTTP $kode): $(head -c 140 /tmp/opencode/rbac_body.txt)"
    gagal=1
  fi
}

echo "── Wajib DITOLAK (lapisan yang bukan hak app) ─────────────────────"
harus_ditolak "Bronze file (gmti_ibadah)"        "SELECT 1 FROM lake.\`bronze_file.gmti_ibadah\` LIMIT 1"
harus_ditolak "Bronze SDI mentah"                "SELECT 1 FROM lake.\`bronze_sdi.data_jumlah_wisatawan\` LIMIT 1"
harus_ditolak "Database silver.* lama"           "SELECT 1 FROM silver.wisman LIMIT 1"
harus_ditolak "Staging (_staging)"               "SELECT 1 FROM _staging.mart_wisman LIMIT 1"
harus_ditolak "Tata kelola mentah (_silver_meta)" "SELECT 1 FROM _silver_meta.quality LIMIT 1"
harus_ditolak "Katalog internal (system.tables)" "SELECT 1 FROM system.tables LIMIT 1"
harus_ditolak "serving.* mart lama (selain POC)" "SELECT 1 FROM serving.mart_wisman LIMIT 1"

echo
echo "── Wajib BOLEH (dibaca kode baru) ────────────────────────────────"
harus_boleh "Gold: mart_wisman"                  "SELECT 1 FROM gold.mart_wisman LIMIT 1"
harus_boleh "Gold: mart_katalog_medallion"       "SELECT 1 FROM gold.mart_katalog_medallion LIMIT 1"
harus_boleh "Silver SDI: satu dataset"           "SELECT 1 FROM silver_sdi.data_jumlah_wisatawan LIMIT 1"
harus_boleh "Metadata katalog SDI"               "SELECT 1 FROM lake.\`bronze_meta.dataset_catalog\` LIMIT 1"
harus_boleh "_meta.v_katalog_medallion"          "SELECT 1 FROM _meta.v_katalog_medallion LIMIT 1"
harus_boleh "serving.mart_hotel_scraped_booking (POC, sementara)" \
  "SELECT 1 FROM serving.mart_hotel_scraped_booking LIMIT 1"

echo
if [[ "$gagal" == "0" ]]; then
  echo "SEMUA ASERSI LULUS."
else
  echo "ADA ASERSI GAGAL — jangan lanjut ke langkah bersih-bersih."
fi
exit "$gagal"
