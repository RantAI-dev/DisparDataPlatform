"""Bangun mart Gold P1 (`gold.mart_*`) dari Silver, publikasi atomik.

Lanjutan `marts_p0.py` untuk Fase 2 rencana Medallion. Pola sama: mart dibangun
di `_staging` oleh `transform/mart.py` lalu ditukar atomik ke `gold`, sehingga
pembaca tidak pernah melihat tabel setengah terisi. `serving.*` lama tidak
disentuh.

Definisi mart disimpan sebagai teks SQL supaya bisa ditinjau tanpa menjalankan
ClickHouse; uji `lakehouse/ingest/tests/test_marts_p1.py` menjaga agar setiap
SELECT hanya membaca tabel yang diizinkan (lihat `SUMBER_KHUSUS`).

Jalankan manual (butuh CH_URL/CH_USER/CH_PASSWORD, akun `dispar`):

    uv run --with clickhouse-connect python lakehouse/transform/marts_p1.py [mart ...]

Di Dagster: aset `gold_p1` (lihat `lakehouse/orchestrate/.../definitions.py`).
"""

from __future__ import annotations

import os
import sys

try:  # dimuat sebagai paket (Dagster: PYTHONPATH=/app)
    from .mart import bangun_dan_tukar
except ImportError:  # dimuat sebagai berkas lepas (uji / skrip manual)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from mart import bangun_dan_tukar  # type: ignore[no-redef]

__all__ = ["BANGUN_KHUSUS", "MART", "SUMBER_KHUSUS", "URUTAN", "bangun", "bangun_semua"]

# Mart P1 boleh membaca Silver (`silver.*`) dan, bila Silver tidak punya kolom
# yang diwajibkan kontrak konsumen, tabel tertentu di daftar ini. Setiap entri
# wajib punya alasan tertulis — bukan jalan pintas untuk memindahkan JOIN ke Gold.

MART: dict[str, dict[str, str]] = {
    # ── 2.1.2 SDM & Tenaga Kerja ────────────────────────────────────────────
    # Satu mart, tiga cakupan (pola `mart_pdrb_ekraf`), karena semuanya menjawab
    # pertanyaan "berapa banyak tenaga kerja/pelaku ekraf" dengan satuan orang:
    #   dki                  — seri tahunan DKI + pembanding nasional
    #   subsektor_nasional   — rincian subsektor tingkat nasional
    #   pelaku               — pelaku ekraf DKI terdaftar EKRAF Hub per subsektor
    # Baris `pelaku` BUKAN tenaga kerja (satu pelaku bisa punya beberapa orang);
    # karena itu dipisah kolom cakupan, tidak dijumlahkan.
    "mart_tenaga_kerja": {
        "kolom": """
    cakupan   String,
    tahun     String,
    subsektor String,
    total     Nullable(Float64),
    laki      Nullable(Float64),
    perempuan Nullable(Float64),
    nasional  Nullable(Float64),
    jumlah    Nullable(Float64)""",
        "order_by": "cakupan, tahun, subsektor",
        "select": """
SELECT
    'dki'                                                          AS cakupan,
    toString(toUInt16(tahun))                                      AS tahun,
    ''                                                             AS subsektor,
    toFloat64(sumIf(jumlah_tenaga_kerja, kode_wilayah = 31 AND jenis_kelamin = 'Total'))     AS total,
    toFloat64(sumIf(jumlah_tenaga_kerja, kode_wilayah = 31 AND jenis_kelamin = 'Laki-laki')) AS laki,
    toFloat64(sumIf(jumlah_tenaga_kerja, kode_wilayah = 31 AND jenis_kelamin = 'Perempuan')) AS perempuan,
    toFloat64(sumIf(jumlah_tenaga_kerja, jenis_kelamin = 'Total'))                          AS nasional,
    CAST(NULL, 'Nullable(Float64)')                                AS jumlah
FROM silver.tenaga_kerja_ekraf_per_provinsi
WHERE tahun IS NOT NULL
GROUP BY tahun

UNION ALL

SELECT
    'subsektor_nasional'                                           AS cakupan,
    toString(toUInt16(tahun))                                      AS tahun,
    subsektor                                                      AS subsektor,
    CAST(NULL, 'Nullable(Float64)')                                AS total,
    CAST(NULL, 'Nullable(Float64)')                                AS laki,
    CAST(NULL, 'Nullable(Float64)')                                AS perempuan,
    CAST(NULL, 'Nullable(Float64)')                                AS nasional,
    toFloat64(sum(jumlah_tenaga_kerja))                            AS jumlah
FROM silver.tenaga_kerja_ekraf_per_subsektor_nasional
WHERE tahun IS NOT NULL AND subsektor IS NOT NULL
GROUP BY tahun, subsektor

UNION ALL

SELECT
    'pelaku'                                                       AS cakupan,
    ''                                                             AS tahun,
    subsektor                                                      AS subsektor,
    CAST(NULL, 'Nullable(Float64)')                                AS total,
    CAST(NULL, 'Nullable(Float64)')                                AS laki,
    CAST(NULL, 'Nullable(Float64)')                                AS perempuan,
    CAST(NULL, 'Nullable(Float64)')                                AS nasional,
    toFloat64(count())                                             AS jumlah
FROM silver.sebaran_pelaku_ekraf_jakarta
WHERE subsektor IS NOT NULL
GROUP BY subsektor""",
    },
    # Sertifikasi SDM dipisah dari `mart_tenaga_kerja`: granularitasnya berbeda
    # (program pelatihan × bidang × tahun, bukan jumlah orang bekerja) dan
    # pembersihan nama bidang (`AMP` → `DAN`, spasi ganda) memang pekerjaan
    # pipeline. Dulu dilakukan regex di `platform-v2/lib/dashboard/data.ts`.
    "mart_sertifikasi_sdm": {
        "kolom": """
    tahun  String,
    bidang String,
    jumlah Float64""",
        "order_by": "tahun, bidang",
        "select": """
SELECT
    toString(periode_data)                                         AS tahun,
    trimBoth(replaceRegexpAll(
        replaceRegexpAll(upper(bidang), '\\\\s+AMP\\\\s+', ' DAN '), '\\\\s+', ' '
    ))                                                             AS bidang,
    toFloat64(sum(jumlah_peserta))                                 AS jumlah
FROM (
    SELECT periode_data, bidang, jumlah_peserta
    FROM silver.jumlah_tenaga_kerja_pariwisata_dan_ekonomi_kreatif_yang_tersertifikasi
    UNION ALL
    SELECT periode_data, bidang, jumlah_peserta
    FROM silver.jumlah_tenaga_kerja_pariwisata_dan_ekonomi_kreatif_yang_tersertifikasi_tahun_2023_dan_2024
)
WHERE bidang IS NOT NULL
GROUP BY tahun, bidang""",
    },
    # ── 2.1.1 Akomodasi ────────────────────────────────────────────────────
    # Satu mart tiga cakupan, mengikuti pola `mart_pdrb_ekraf`:
    #   registri — daftar usaha & kamar hotel (satu baris per hotel)
    #   tpk      — tingkat penghunian kamar bulanan per klasifikasi bintang
    #   los      — rata-rata lama menginap bulanan per bintang × jenis tamu
    # Ketiganya dipakai satu halaman (`/gpci/hotel`) dan satu formatter waktu
    # (`periode` = YYYYMM), jadi digabung; baris tidak boleh dijumlahkan lintas
    # cakupan (satuan berbeda: hotel vs persen vs malam).
    "mart_akomodasi": {
        "kolom": """
    cakupan    String,
    urut       UInt32,
    periode    String,
    nama       String,
    alamat     String,
    wilayah    String,
    jenis_usaha String,
    golongan   String,
    kamar      UInt32,
    bintang    String,
    tamu       String,
    nilai      Nullable(Float64)""",
        "order_by": "cakupan, urut",
        "select": """
SELECT
    'registri'                                        AS cakupan,
    _urut                                             AS urut,
    formatDateTime(periode, '%Y%m')                   AS periode,
    coalesce(nama, '')                                AS nama,
    coalesce(alamat, '')                              AS alamat,
    coalesce(wilayah, '')                             AS wilayah,
    coalesce(jenis_usaha, '')                         AS jenis_usaha,
    coalesce(golongan, '')                            AS golongan,
    toUInt32(coalesce(kamar, 0))                      AS kamar,
    ''                                                AS bintang,
    ''                                                AS tamu,
    CAST(NULL, 'Nullable(Float64)')                   AS nilai
FROM (
    SELECT *, rowNumberInAllBlocks() AS _urut
    FROM silver.hotel_registri
    SETTINGS max_threads = 1
)
WHERE periode IS NOT NULL

UNION ALL

SELECT
    'tpk'                                             AS cakupan,
    _urut                                             AS urut,
    formatDateTime(periode, '%Y%m')                   AS periode,
    ''                                                AS nama,
    ''                                                AS alamat,
    ''                                                AS wilayah,
    ''                                                AS jenis_usaha,
    ''                                                AS golongan,
    toUInt32(0)                                       AS kamar,
    coalesce(bintang, '')                             AS bintang,
    ''                                                AS tamu,
    nilai                                             AS nilai
FROM (
    SELECT *, rowNumberInAllBlocks() AS _urut
    FROM silver.hotel_tpk
    SETTINGS max_threads = 1
)
WHERE periode IS NOT NULL

UNION ALL

SELECT
    'los'                                             AS cakupan,
    _urut                                             AS urut,
    formatDateTime(periode, '%Y%m')                   AS periode,
    ''                                                AS nama,
    ''                                                AS alamat,
    ''                                                AS wilayah,
    ''                                                AS jenis_usaha,
    ''                                                AS golongan,
    toUInt32(0)                                       AS kamar,
    coalesce(bintang, '')                             AS bintang,
    coalesce(tamu, '')                                AS tamu,
    nilai                                             AS nilai
FROM (
    SELECT *, rowNumberInAllBlocks() AS _urut
    FROM silver.hotel_los
    SETTINGS max_threads = 1
)
WHERE periode IS NOT NULL""",
    },
    # Snapshot scraping OTA (Booking POC) — satu baris per hotel × tanggal
    # checkin. Dipisah dari `mart_akomodasi` karena sumbernya crawl, bukan
    # statistik resmi, dan bentuk kolomnya mengikuti tabel Bronze-nya (kontrak
    # `/v1/hotel-scraped` mengunci kolom). `urut` menjaga urutan snapshot.
    "mart_hotel_scraped": {
        "kolom": """
    urut            UInt32,
    hotel_id        Nullable(String),
    hotel_name      Nullable(String),
    hotel_url       Nullable(String),
    address         Nullable(String),
    city            Nullable(String),
    country         Nullable(String),
    latitude        Nullable(Float64),
    longitude       Nullable(Float64),
    distance_km     Nullable(Float64),
    star_rating     Nullable(UInt8),
    review_score    Nullable(Float32),
    review_label    Nullable(String),
    review_count    Nullable(UInt32),
    price_idr       Nullable(UInt32),
    price_currency  Nullable(String),
    price_raw       Nullable(String),
    rooms_left      Nullable(UInt16),
    total_room_types Nullable(UInt8),
    is_available    Nullable(UInt8),
    room_types_json Nullable(String),
    checkin         Nullable(String),
    checkout        Nullable(String),
    adults          Nullable(UInt8),
    scraped_at      Nullable(String),
    source          Nullable(String)""",
        "order_by": "urut",
        "select": """
SELECT
    _urut                                                          AS urut,
    hotel_id, hotel_name, hotel_url, address, city, country,
    latitude, longitude, distance_km,
    toUInt8OrNull(toString(star_rating))                                     AS star_rating,
    toFloat32OrNull(toString(review_score))                                  AS review_score,
    review_label,
    toUInt32OrNull(toString(review_count))                                   AS review_count,
    toUInt32OrNull(toString(price_idr))                                      AS price_idr,
    price_currency, price_raw,
    toUInt16OrNull(toString(rooms_left))                                     AS rooms_left,
    toUInt8OrNull(toString(total_room_types))                                AS total_room_types,
    toUInt8OrNull(toString(is_available))                                    AS is_available,
    room_types_json,
    toString(checkin)                                              AS checkin,
    toString(checkout)                                             AS checkout,
    toUInt8OrNull(toString(adults))                                          AS adults,
    toString(scraped_at)                                           AS scraped_at,
    source
FROM (
    SELECT *, rowNumberInAllBlocks() AS _urut
    FROM silver.ent_hotel_scraped
    SETTINGS max_threads = 1
)""",
    },
    # ── 2.1.5 GMTI (Ramah Muslim) ───────────────────────────────────────────
    # Empat mart, bukan satu, karena granularitasnya memang berbeda dan dipakai
    # berbeda oleh `/v1/gmti/*` serta `/v1/spasial`:
    #   mart_gmti           — satu baris per fasilitas (ibadah SIMAS + tempat halal)
    #   mart_gmti_kecamatan — agregat per kecamatan (masjid/mushalla/total)
    #   mart_gmti_tipologi  — agregat per tipologi bangunan ibadah
    #   mart_gmti_capaian   — daftar penghargaan/indeks (bukan fasilitas)
    # Kolom `urut` (bukan angka bisnis) menjaga urutan baris sumber: konsumen
    # menampilkan daftar apa adanya, dan `award` mengambil entri GMTI pertama.
    # Sumber `capaian` adalah `silver.gmti_capaian` (turunan
    # `bronze_file.gmti_capaian`), BUKAN `bronze_sec.capaian_pariwisata_ramah_muslim`
    # yang teksnya berbeda — kontrak REST mengunci teks yang tayang (keputusan
    # pemilik). Sama untuk angka: mart dibangun dari sumber yang sekarang dipakai
    # API supaya paritas 0.
    "mart_gmti": {
        "kolom": """
    kategori   String,
    urut       UInt32,
    id         String,
    nama       String,
    pilar      Nullable(String),
    jenis      Nullable(String),
    tipologi   Nullable(String),
    kota       Nullable(String),
    kecamatan  Nullable(String),
    alamat     Nullable(String),
    lat        Nullable(Float64),
    lon        Nullable(Float64),
    dataset    Nullable(String),
    href       Nullable(String),
    sertifikat Nullable(String),
    catatan    Nullable(String)""",
        "order_by": "kategori, urut",
        "select": """
SELECT
    'ibadah'                                                   AS kategori,
    _urut                                                      AS urut,
    id                                                         AS id,
    name                                                       AS nama,
    CAST(NULL, 'Nullable(String)')                             AS pilar,
    jenis                                                      AS jenis,
    tipologi                                                   AS tipologi,
    kota                                                       AS kota,
    kecamatan                                                  AS kecamatan,
    address                                                    AS alamat,
    toFloat64OrNull(lat)                                       AS lat,
    toFloat64OrNull(lon)                                       AS lon,
    'SIMAS Kemenag'                                            AS dataset,
    CAST(NULL, 'Nullable(String)')                             AS href,
    CAST(NULL, 'Nullable(String)')                             AS sertifikat,
    CAST(NULL, 'Nullable(String)')                             AS catatan
FROM (
    SELECT *, rowNumberInAllBlocks() AS _urut
    FROM silver.ent_gmti_ibadah
    SETTINGS max_threads = 1
)

UNION ALL

SELECT
    'tempat'                                                   AS kategori,
    _urut                                                      AS urut,
    id                                                         AS id,
    name                                                       AS nama,
    pillar                                                     AS pilar,
    kind                                                       AS jenis,
    CAST(NULL, 'Nullable(String)')                             AS tipologi,
    city                                                       AS kota,
    district                                                   AS kecamatan,
    address                                                    AS alamat,
    lat                                                        AS lat,
    lon                                                        AS lon,
    dataset                                                    AS dataset,
    href                                                       AS href,
    cert                                                       AS sertifikat,
    note                                                       AS catatan
FROM (
    SELECT *, rowNumberInAllBlocks() AS _urut
    FROM silver.ent_gmti_tempat
    SETTINGS max_threads = 1
)""",
    },
    "mart_gmti_kecamatan": {
        "kolom": """
    kecamatan String,
    kota      String,
    geo_key   String,
    masjid    UInt32,
    mushalla  UInt32,
    total     UInt32,
    urut      UInt32""",
        "order_by": "urut",
        "select": """
SELECT
    coalesce(kecamatan, '')         AS kecamatan,
    coalesce(kota, '')              AS kota,
    coalesce(geokey, '')            AS geo_key,
    toUInt32(coalesce(masjid, 0))   AS masjid,
    toUInt32(coalesce(mushalla, 0)) AS mushalla,
    toUInt32(coalesce(total, 0))    AS total,
    _urut                           AS urut
FROM (
    SELECT *, rowNumberInAllBlocks() AS _urut
    FROM silver.gmti_kecamatan
    SETTINGS max_threads = 1
)""",
    },
    "mart_gmti_tipologi": {
        "kolom": """
    tipologi String,
    jenis    String,
    jumlah   UInt32,
    urut     UInt32""",
        "order_by": "urut",
        "select": """
SELECT
    coalesce(tipologi, '')        AS tipologi,
    coalesce(jenis, '')           AS jenis,
    toUInt32(coalesce(count, 0))  AS jumlah,
    _urut                         AS urut
FROM (
    SELECT *, rowNumberInAllBlocks() AS _urut
    FROM silver.gmti_tipologi
    SETTINGS max_threads = 1
)""",
    },
    "mart_gmti_capaian": {
        "kolom": """
    nama      String,
    pemberi   Nullable(String),
    tahun     Nullable(String),
    tingkat   Nullable(String),
    deskripsi Nullable(String),
    urut      UInt32""",
        "order_by": "urut",
        "select": """
SELECT
    nama                                                       AS nama,
    pemberi                                                    AS pemberi,
    if(tahun IS NULL, CAST(NULL, 'Nullable(String)'),
       toString(toUInt16(tahun)))                              AS tahun,
    tingkat                                                    AS tingkat,
    deskripsi                                                  AS deskripsi,
    _urut                                                      AS urut
FROM (
    SELECT *, rowNumberInAllBlocks() AS _urut
    FROM silver.gmti_capaian
    SETTINGS max_threads = 1
)""",
    },
    # ── 2.1.3 Kuliner ───────────────────────────────────────────────────────
    # Satu mart untuk delapan tabel sumber halaman restoran. Bentuknya baris
    # panjang (`cakupan` + kolom gabungan) karena konsumennya masih menjalankan
    # dedup/filter yang sama seperti saat membaca Bronze; yang dipindah ke Gold
    # hanyalah sumber barisnya (Zero hardcode TS, bukan ubah perilaku).
    #   gci_kurasi/gci_osm/gci_rating/gci_alamat/gci_harga/gci_resto_hotel
    #       → `/gci/pariwisata/restoran-gci` & `/v1/atlas/restoran-gci`
    #   direktori_kurasi/direktori_osm
    #       → `/gci/pariwisata/direktori-restoran` & `/v1/atlas/direktori-restoran`
    # `urut` = urutan berkas sumber (dipakai dedup & `localeCompare` yang stabil).
    "mart_kuliner": {
        "kolom": """
    cakupan      String,
    urut         UInt32,
    id           String,
    name         String,
    cuisine      String,
    category     String,
    area         String,
    city         String,
    address      Nullable(String),
    hotel        Nullable(String),
    tier         String,
    source       Nullable(String),
    rating       Nullable(Float64),
    review_count Nullable(Float64),
    rating_source Nullable(String),
    place_id     Nullable(String),
    price_level  Nullable(String),
    price_source Nullable(String),
    needs_verify Nullable(String),
    found        Nullable(String),
    lat          Nullable(Float64),
    lng          Nullable(Float64),
    osm_id       Nullable(String),
    price_range  Nullable(String),
    price_note   Nullable(String),
    highlights   Nullable(String),
    description  Nullable(String),
    sources      Nullable(String),
    phone        Nullable(String),
    website      Nullable(String)""",
        "order_by": "cakupan, urut",
        "select": """
SELECT
    'gci_kurasi' AS cakupan, _urut AS urut, id, name,
    coalesce(cuisine, '') AS cuisine, '' AS category, coalesce(area, '') AS area,
    coalesce(city, '') AS city, address, hotel, coalesce(tier, '') AS tier,
    CAST(NULL, 'Nullable(String)') AS source,
    toFloat64OrNull(toString(rating))             AS rating,
    toFloat64OrNull(toString(reviewcount))        AS review_count,
    ratingsource AS rating_source, placeid AS place_id, pricelevel AS price_level,
    pricesource AS price_source, needsverify AS needs_verify,
    CAST(NULL, 'Nullable(String)') AS found,
    CAST(NULL, 'Nullable(Float64)') AS lat, CAST(NULL, 'Nullable(Float64)') AS lng,
    CAST(NULL, 'Nullable(String)') AS osm_id,
    CAST(NULL, 'Nullable(String)') AS price_range, CAST(NULL, 'Nullable(String)') AS price_note,
    CAST(NULL, 'Nullable(String)') AS highlights, CAST(NULL, 'Nullable(String)') AS description,
    CAST(NULL, 'Nullable(String)') AS sources, CAST(NULL, 'Nullable(String)') AS phone,
    CAST(NULL, 'Nullable(String)') AS website
FROM (SELECT *, rowNumberInAllBlocks() AS _urut FROM silver.ent_gci_venue_kurasi SETTINGS max_threads = 1)

UNION ALL
SELECT
    'gci_osm' AS cakupan, _urut, id, name, coalesce(cuisine, ''), '', coalesce(area, ''),
    coalesce(city, ''), address, hotel, coalesce(tier, ''), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(Float64)'), CAST(NULL, 'Nullable(Float64)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'),
    toFloat64OrNull(toString(lat)), toFloat64OrNull(toString(lng)), osmid,
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)')
FROM (SELECT *, rowNumberInAllBlocks() AS _urut FROM silver.ent_gci_venue_osm SETTINGS max_threads = 1)

UNION ALL
SELECT
    'gci_rating' AS cakupan, _urut, id, '' AS name, '', '', '', '',
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), '', source,
    toFloat64OrNull(toString(rating))             AS rating,
    toFloat64OrNull(toString(reviewcount))        AS review_count,
    CAST(NULL, 'Nullable(String)'), placeid, CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), found,
    CAST(NULL, 'Nullable(Float64)'), CAST(NULL, 'Nullable(Float64)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)')
FROM (SELECT *, rowNumberInAllBlocks() AS _urut FROM silver.ent_gci_venue_rating SETTINGS max_threads = 1)

UNION ALL
SELECT
    'gci_alamat' AS cakupan, _urut, id, '', '', '', '', '',
    address, CAST(NULL, 'Nullable(String)'), '', CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(Float64)'), CAST(NULL, 'Nullable(Float64)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), found,
    CAST(NULL, 'Nullable(Float64)'), CAST(NULL, 'Nullable(Float64)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)')
FROM (SELECT *, rowNumberInAllBlocks() AS _urut FROM silver.ent_gci_venue_alamat SETTINGS max_threads = 1)

UNION ALL
SELECT
    'gci_harga' AS cakupan, _urut, id, '', '', '', '', '',
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), '', source,
    CAST(NULL, 'Nullable(Float64)'), CAST(NULL, 'Nullable(Float64)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    pricelevel, CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), found,
    CAST(NULL, 'Nullable(Float64)'), CAST(NULL, 'Nullable(Float64)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)')
FROM (SELECT *, rowNumberInAllBlocks() AS _urut FROM silver.ent_gci_venue_harga SETTINGS max_threads = 1)

UNION ALL
SELECT
    'gci_resto_hotel' AS cakupan, _urut, id, coalesce(name, ''), '', '', '', '',
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), '', source,
    CAST(NULL, 'Nullable(Float64)'), CAST(NULL, 'Nullable(Float64)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(Float64)'), CAST(NULL, 'Nullable(Float64)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)')
FROM (SELECT *, rowNumberInAllBlocks() AS _urut FROM silver.ent_gci_resto_hotel SETTINGS max_threads = 1)

UNION ALL
SELECT
    'direktori_kurasi' AS cakupan, _urut, id, name,
    coalesce(cuisine, ''), coalesce(category, ''), coalesce(area, ''), coalesce(city, ''),
    address, CAST(NULL, 'Nullable(String)'), '', source,
    toFloat64OrNull(toString(rating)), toFloat64OrNull(toString(reviewcount)),
    ratingsource, CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    toFloat64OrNull(toString(lat)), toFloat64OrNull(toString(lng)), CAST(NULL, 'Nullable(String)') AS osm_id,
    pricerange, pricenote, highlights, description, sources,
    CAST(NULL, 'Nullable(String)') AS phone, CAST(NULL, 'Nullable(String)') AS website
FROM (SELECT *, rowNumberInAllBlocks() AS _urut FROM silver.ent_restoran_kurasi SETTINGS max_threads = 1)
UNION ALL
SELECT
    'direktori_osm' AS cakupan, _urut, id, name,
    coalesce(cuisine, ''), coalesce(category, ''), coalesce(area, ''), coalesce(city, ''),
    address, CAST(NULL, 'Nullable(String)'), '', CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(Float64)'), CAST(NULL, 'Nullable(Float64)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'),
    toFloat64OrNull(toString(lat)), toFloat64OrNull(toString(lng)), osmid,
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'), phone, website
FROM (SELECT *, rowNumberInAllBlocks() AS _urut FROM silver.ent_restoran_osm SETTINGS max_threads = 1)""",
    },
    # ── 2.1.4 Event, MICE & Seni ────────────────────────────────────────────
    # Empat cakupan dengan granularitas berbeda, disatukan karena satu domain
    # tayang dan dipakai bersama oleh `/v1/atlas/pertunjukan`, halaman
    # `/gci/pariwisata/pertunjukan-budaya`, `/gci/pariwisata/seni-pertunjukan`,
    # dan indikator GCI seni:
    #   pertunjukan  — satu baris per acara (GCI Events 2025–2026)
    #   seni_venue   — satu baris per venue (events/artists JSON)
    #   artis_tampil — daftar artis yang terbukti tampil di Jakarta
    #   artis_chart  — Billboard/Spotify top-10 per tahun
    "mart_event_mice": {
        "kolom": """
    cakupan     String,
    urut        UInt32,
    id          String,
    nama        String,
    kategori    String,
    tanggal     String,
    venue       String,
    kota        String,
    alamat      String,
    penyelenggara String,
    jenis       String,
    pengunjung  String,
    catatan     String,
    sumber      String,
    tahun       String,
    lat         Nullable(Float64),
    lon         Nullable(Float64),
    events      Nullable(String),
    artists     Nullable(String),
    event_count Nullable(UInt32),
    gold        Nullable(String),
    negara      Nullable(String),
    peringkat   Nullable(UInt16),
    chart       Nullable(String),
    years       Nullable(String)""",
        "order_by": "cakupan, urut",
        "select": """
SELECT
    'pertunjukan' AS cakupan, _urut AS urut, id AS id, coalesce(name, '') AS nama,
    coalesce(category, '') AS kategori, coalesce(date, '') AS tanggal,
    coalesce(venue, '') AS venue, '' AS kota, '' AS alamat,
    coalesce(organizer, '') AS penyelenggara, coalesce(type, '') AS jenis,
    coalesce(visitors, '') AS pengunjung, coalesce(note, '') AS catatan,
    coalesce(source, '') AS sumber, '' AS tahun,
    CAST(NULL, 'Nullable(Float64)') AS lat, CAST(NULL, 'Nullable(Float64)') AS lon,
    CAST(NULL, 'Nullable(String)') AS events, CAST(NULL, 'Nullable(String)') AS artists,
    CAST(NULL, 'Nullable(UInt32)') AS event_count, CAST(NULL, 'Nullable(String)') AS gold,
    CAST(NULL, 'Nullable(String)') AS negara, CAST(NULL, 'Nullable(UInt16)') AS peringkat,
    CAST(NULL, 'Nullable(String)') AS chart, CAST(NULL, 'Nullable(String)') AS years
FROM (SELECT *, rowNumberInAllBlocks() AS _urut FROM silver.ent_event_pertunjukan SETTINGS max_threads = 1)

UNION ALL
SELECT
    'seni_venue' AS cakupan, _urut, '' AS id, coalesce(venue, '') AS nama, '' AS kategori,
    '' AS tanggal, coalesce(venue, '') AS venue, coalesce(wilayah, '') AS kota,
    coalesce(address, '') AS alamat, '' AS penyelenggara, '' AS jenis, '' AS pengunjung,
    '' AS catatan, '' AS sumber, '' AS tahun,
    toFloat64OrNull(toString(lat)), toFloat64OrNull(toString(lon)),
    events, artists, toUInt32OrNull(toString(eventcount)), gold,
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(UInt16)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)')
FROM (SELECT *, rowNumberInAllBlocks() AS _urut FROM silver.ent_seni_venue SETTINGS max_threads = 1)

UNION ALL
SELECT
    'artis_tampil' AS cakupan, _urut, '' AS id, coalesce(artist, '') AS nama, '' AS kategori,
    '' AS tanggal, coalesce(venue, '') AS venue, '' AS kota, coalesce(venue, '') AS alamat,
    '' AS penyelenggara, '' AS jenis, '' AS pengunjung, '' AS catatan,
    coalesce(source, '') AS sumber, '' AS tahun,
    CAST(NULL, 'Nullable(Float64)'), CAST(NULL, 'Nullable(Float64)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(UInt32)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(UInt16)'),
    CAST(NULL, 'Nullable(String)'), years
FROM (SELECT *, rowNumberInAllBlocks() AS _urut FROM silver.ent_artis_tampil_jakarta SETTINGS max_threads = 1)

UNION ALL
SELECT
    'artis_chart' AS cakupan, _urut, '' AS id, coalesce(artis, '') AS nama, '' AS kategori,
    '' AS tanggal, '' AS venue, '' AS kota, '' AS alamat,
    '' AS penyelenggara, '' AS jenis, '' AS pengunjung, '' AS catatan,
    coalesce(sumber, '') AS sumber,
    if(tahun IS NULL, '', toString(toUInt16(tahun))) AS tahun,
    CAST(NULL, 'Nullable(Float64)'), CAST(NULL, 'Nullable(Float64)'),
    CAST(NULL, 'Nullable(String)'), CAST(NULL, 'Nullable(String)'),
    CAST(NULL, 'Nullable(UInt32)'), CAST(NULL, 'Nullable(String)'),
    coalesce(negara_asal, '') AS negara,
    toUInt16OrNull(toString(peringkat)) AS peringkat,
    coalesce(chart, '') AS chart, CAST(NULL, 'Nullable(String)')
FROM (SELECT *, rowNumberInAllBlocks() AS _urut FROM silver.ent_artis_top_global_chart SETTINGS max_threads = 1)""",
    },
}

# Mart yang wajib membaca sumber di luar Silver, beserta alasannya. Kosong =
# seluruh SELECT cukup dari `silver.*`. (Fase 2.1.1 dst. mengisi ini bila perlu.)
SUMBER_KHUSUS: dict[str, str] = {}

# Mart yang tidak bisa dinyatakan sebagai satu SELECT dan dibangun prosedural
# oleh modul Python (alasan wajib tertulis di sini):
#   mart_gci_gpci_readiness — pemilihan kolom ukuran mengikuti metadata kolom
#       (`/jumlah|total|.../`, ambang 90% numerik) dan membaca tabel Silver yang
#       namanya baru diketahui saat jalan; hasilnya JSON bersarang (dataset,
#       nilai terbaru, tren) persis seperti respons app.
#   mart_atlas_spasial — `kecamatan` pra-hitung butuh point-in-polygon atas
#       GeoJSON, yang bukan tabel ClickHouse.
BANGUN_KHUSUS: dict[str, str] = {
    "mart_gci_gpci_readiness": "kesiapan indikator butuh pemilihan kolom dinamis per dataset",
    "mart_atlas_spasial": "kecamatan pra-hitung dari GeoJSON (bukan tabel ClickHouse)",
}

# Nama modul pembangun untuk mart prosedural (diimpor saat dipakai).
_MODUL_KHUSUS = {
    "mart_gci_gpci_readiness": "kesiapan",
    "mart_atlas_spasial": "atlas_spasial",
}

URUTAN: tuple[str, ...] = (
    "mart_tenaga_kerja",
    "mart_sertifikasi_sdm",
    "mart_akomodasi",
    "mart_hotel_scraped",
    "mart_gmti",
    "mart_gmti_kecamatan",
    "mart_gmti_tipologi",
    "mart_gmti_capaian",
    "mart_kuliner",
    "mart_event_mice",
    "mart_atlas_spasial",
    "mart_gci_gpci_readiness",
)


def definisi(nama: str) -> dict[str, str]:
    """Definisi satu mart; KeyError dengan pesan jelas bila nama tak dikenal."""
    if nama in BANGUN_KHUSUS:
        raise KeyError(f"mart prosedural tidak punya definisi SELECT: {nama!r}")
    if nama not in MART:
        raise KeyError(f"mart tidak dikenal: {nama!r} (pilihan: {', '.join(URUTAN)})")
    return MART[nama]


def klien():
    """Klien ClickHouse dari env CH_URL/CH_HOST (akun `dispar`, bukan `dispar_app`)."""
    from urllib.parse import urlparse

    import clickhouse_connect

    url = urlparse(os.environ.get("CH_URL", ""))
    host = url.hostname or os.environ.get("CH_HOST", "lake-clickhouse")
    port = url.port or int(os.environ.get("CH_PORT", "8123"))
    return clickhouse_connect.get_client(
        host=host,
        port=port,
        username=os.environ.get("CH_USER", "dispar"),
        password=os.environ.get("CH_PASSWORD", ""),
    )


def bangun(ch, nama: str) -> str:
    """Bangun satu mart di `_staging` lalu publikasikan ke `gold`. Kembalikan mode tukar."""
    if nama in BANGUN_KHUSUS:
        import importlib

        if __package__:
            modul = importlib.import_module(f".{_MODUL_KHUSUS[nama]}", __package__)
        else:  # dijalankan sebagai berkas lepas (skrip manual)
            modul = importlib.import_module(_MODUL_KHUSUS[nama])
        return modul.bangun(ch)
    d = definisi(nama)
    return bangun_dan_tukar(ch, nama, kolom=d["kolom"], select=d["select"], order_by=d["order_by"])


def bangun_semua(ch, nama: list[str] | None = None) -> dict[str, str]:
    """Bangun mart yang diminta (default seluruh URUTAN). Kembalikan {mart: mode}."""
    hasil: dict[str, str] = {}
    for m in nama or URUTAN:
        hasil[m] = bangun(ch, m)
    return hasil


def _main(argv: list[str]) -> int:
    for mart, mode in bangun_semua(klien(), argv or None).items():
        print(f"{mart}: {mode}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
