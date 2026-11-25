"""Bangun 4 mart Gold P0 (`gold.mart_*`) dari Silver, publikasi atomik.

Modul ini adalah sisi eksekusi Fase 1 rencana Medallion: mart dibangun di
`_staging` oleh `lakehouse/transform/mart.py` lalu ditukar atomik ke `gold`,
sehingga pembaca tidak pernah melihat tabel setengah terisi. Database `serving`
lama TIDAK disentuh — mart di sini adalah tujuan baru, dan paritas angkanya
diperiksa oleh `lakehouse/scripts/paritas_fase1.py`.

Definisi mart sengaja menyimpan SQL sebagai teks supaya bisa ditinjau tanpa
menjalankan ClickHouse; uji `lakehouse/ingest/tests/test_marts_p0.py` menjaga
agar setiap SELECT hanya membaca tabel Silver yang diizinkan (tidak pernah
`bronze.*`, `lake.*`, atau `serving.*`).

Jalankan manual (butuh CH_URL/CH_USER/CH_PASSWORD, akun `dispar`):

    uv run --with clickhouse-connect python lakehouse/transform/marts_p0.py [mart ...]

Di Dagster: aset `gold_p0` (lihat `lakehouse/orchestrate/.../definitions.py`).
"""

from __future__ import annotations

import os
import sys

try:  # dimuat sebagai paket (Dagster: PYTHONPATH=/app)
    from .mart import bangun_dan_tukar
except ImportError:  # dimuat sebagai berkas lepas (uji / skrip manual)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from mart import bangun_dan_tukar  # type: ignore[no-redef]

__all__ = ["MART", "URUTAN", "bangun", "bangun_semua"]

# ── Definisi mart ───────────────────────────────────────────────────────────
# Setiap entri: kolom staging, kunci ORDER BY, dan SELECT pengisi.
# Aturan penulisan SELECT:
#   - hanya Silver (`silver.*`) dan dimensi baru (`silver.dim_*`);
#   - NULL dipertahankan sebagai NULL (bukan 0) untuk angka yang memang tidak
#     dilaporkan sumber — konsumen membedakan "tidak ada data" dari "nol";
#   - urutan baris eksplisit di kunci ORDER BY supaya hasil deterministik.

MART: dict[str, dict[str, str]] = {
    # Bulanan × negara × pintu masuk, plus target RPJMD tahunan.
    # Kolom & angka sama dengan `serving.mart_wisman` (dibangun 30-gold.sql dari
    # `silver.wisman`); `target_tahunan` diambil dari `silver.target_wisman`.
    "mart_wisman": {
        "kolom": """
    kode_negara String,
    negara      String,
    kawasan     String,
    tahun       UInt16,
    bulan_no    UInt8,
    bulan       String,
    pintu_masuk String,
    jumlah      Float64,
    target_tahunan Float64""",
        "order_by": "tahun, kode_negara, bulan_no",
        "select": """
SELECT
    w.kode_negara                                      AS kode_negara,
    w.negara                                           AS negara,
    w.kawasan                                          AS kawasan,
    toUInt16(coalesce(w.tahun, 0))                     AS tahun,
    toUInt8(coalesce(w.bulan_no, 0))                   AS bulan_no,
    coalesce(w.bulan, '(tidak diketahui)')             AS bulan,
    w.pintu_masuk                                      AS pintu_masuk,
    sum(w.jumlah)                                      AS jumlah,
    toFloat64(coalesce(any(t.target_wisman), 0))       AS target_tahunan
FROM silver.wisman AS w
LEFT JOIN silver.target_wisman AS t
       ON toUInt16(coalesce(t.tahun, 0)) = toUInt16(coalesce(w.tahun, 0))
GROUP BY w.kode_negara, w.negara, w.kawasan, toUInt16(coalesce(w.tahun, 0)),
         toUInt8(coalesce(w.bulan_no, 0)), coalesce(w.bulan, '(tidak diketahui)'), w.pintu_masuk""",
    },
    # Pintu masuk, dua granularitas dalam satu mart:
    #   semesteran — `silver.jumlah_wisatawan` (SDI, semester 1/2)
    #   bulanan    — `silver.wisman_per_pintu_masuk_bulanan_bps` (BPS)
    # Dipisah lewat kolom `granularitas` karena jendela waktunya berbeda dan
    # tidak boleh dijumlahkan bersama (risiko dobel hitung).
    "mart_wisman_pintu": {
        "kolom": """
    granularitas String,
    tahun        UInt16,
    bulan_no     UInt8,
    semester     UInt8,
    pintu_masuk  String,
    jumlah       Float64""",
        "order_by": "granularitas, tahun, bulan_no, semester, pintu_masuk",
        "select": """
SELECT
    'semesteran'                                    AS granularitas,
    toUInt16(toYear(periode_data))                   AS tahun,
    toUInt8(0)                                      AS bulan_no,
    toUInt8(coalesce(semester, 0))                   AS semester,
    coalesce(pintu_masuk, '(tidak diketahui)')       AS pintu_masuk,
    sum(jumlah)                                      AS jumlah
FROM silver.jumlah_wisatawan
WHERE periode_data IS NOT NULL
GROUP BY tahun, semester, pintu_masuk

UNION ALL

SELECT
    'bulanan'                                        AS granularitas,
    toUInt16(tahun)                                  AS tahun,
    toUInt8(bulan)                                   AS bulan_no,
    toUInt8(0)                                       AS semester,
    coalesce(pintu_masuk, '(tidak diketahui)')       AS pintu_masuk,
    sum(jumlah_kunjungan)                            AS jumlah
FROM silver.wisman_per_pintu_masuk_bulanan_bps
WHERE periode IS NOT NULL
GROUP BY tahun, bulan, pintu_masuk""",
    },
    # Perjalanan wisnus bulanan per kota tujuan + share DKI + YoY bulan sama
    # tahun sebelumnya (NULL bila tahun sebelumnya tidak ada / nol).
    "mart_wisnus": {
        "kolom": """
    periode   String,
    tahun     UInt16,
    bulan_no  UInt8,
    kota      String,
    jumlah    Float64,
    share_dki Nullable(Float64),
    yoy_pct   Nullable(Float64)""",
        "order_by": "periode, kota",
        "select": """
WITH dasar AS (
    SELECT
        formatDateTime(periode, '%Y-%m')  AS periode,
        toUInt16(tahun)                   AS tahun,
        toUInt8(bulan)                    AS bulan_no,
        kota_tujuan                       AS kota,
        sum(jumlah_perjalanan)            AS jumlah
    FROM silver.wisnus_perjalanan_per_kota_tujuan
    WHERE periode IS NOT NULL AND kota_tujuan IS NOT NULL
    GROUP BY periode, tahun, bulan_no, kota
)
SELECT
    b.periode                          AS periode,
    b.tahun                            AS tahun,
    b.bulan_no                         AS bulan_no,
    b.kota                             AS kota,
    b.jumlah                           AS jumlah,
    if(s.total = 0, CAST(NULL, 'Nullable(Float64)'), b.jumlah / s.total) AS share_dki,
    if(p.jumlah IS NULL OR p.jumlah = 0, CAST(NULL, 'Nullable(Float64)'),
       round((b.jumlah - p.jumlah) / p.jumlah * 100, 2))                 AS yoy_pct
FROM dasar AS b
INNER JOIN (SELECT periode, sum(jumlah) AS total FROM dasar GROUP BY periode) AS s
        ON s.periode = b.periode
LEFT JOIN dasar AS p
       ON p.kota = b.kota AND p.tahun = b.tahun - 1 AND p.bulan_no = b.bulan_no
ORDER BY b.periode, b.kota""",
    },
    # Kunjungan bulanan ke destinasi per jenis wisatawan (SDI Disparekraf) +
    # alamat/koordinat. `jumlah` NULL = sumber tidak melaporkan angkanya
    # (bukan nol); aturan ini WARGA tetap dan dipakai konsumen untuk grafik.
    # Catatan: penggabungan 31 DTW kurasi (`silver.kunjungan_dtw`, periode
    # berbentuk teks "Juli 2026"/"Kuartal I 2026") serta kunjungan harian
    # Ragunan BELUM dilakukan — granularitasnya tidak sama dengan grid bulanan
    # SDI, jadi butuh kesepakatan pemetaan periode (Fase 2).
    "mart_kunjungan_dtw": {
        "kolom": """
    periode    String,
    tahun      UInt16,
    bulan_no   UInt8,
    destinasi  String,
    jenis      String,
    jenis_asli String,
    jumlah     Nullable(Float64),
    alamat     String,
    latitude   Nullable(Float64),
    longitude  Nullable(Float64)""",
        "order_by": "periode, destinasi, jenis_asli",
        "select": """
SELECT
    formatDateTime(periode_data, '%Y-%m')            AS periode,
    toUInt16(toYear(periode_data))                   AS tahun,
    toUInt8(toMonth(periode_data))                   AS bulan_no,
    obyek_wisata                                     AS destinasi,
    if(upper(jenis_wisatawan) LIKE '%MANCANEGARA%', 'Wisman', 'Wisnus') AS jenis,
    jenis_wisatawan                                  AS jenis_asli,
    if(count(jumlah_kunjungan) = 0, CAST(NULL, 'Nullable(Float64)'),
       sum(jumlah_kunjungan))                        AS jumlah,
    coalesce(any(alamat), '')                        AS alamat,
    any(latitude)                                    AS latitude,
    any(longitude)                                   AS longitude
FROM silver.jumlah_kunjungan_wisatawan_ke_obyek_wisata_menurut_lokasi_di_provinsi_dki_jakarta
WHERE periode_data IS NOT NULL AND obyek_wisata IS NOT NULL AND jenis_wisatawan IS NOT NULL
GROUP BY periode, tahun, bulan_no, destinasi, jenis_asli""",
    },
    # PDRB ekonomi kreatif dalam satu mart, dipisah kolom `cakupan`:
    #   makro     — ADHB/ADHK ekraf vs DKI, kontribusi, pertumbuhan (9 periode)
    #   subsektor — 16 subsektor × 7 periode (ADHB/ADHK/tumbuh)
    #   target    — target kontribusi RPJMD 2025–2029
    # Satu tabel supaya konsumen tidak perlu tahu tiga sumber berbeda; baris
    # `target` tidak boleh dijumlahkan dengan baris lain (cakupan berbeda).
    # `urut` subsektor mengikuti `silver.dim_subsektor_ekraf` (urutan sumber).
    "mart_pdrb_ekraf": {
        "kolom": """
    cakupan   String,
    periode   String,
    subsektor String,
    urut      UInt8,
    adhb      Nullable(Float64),
    adhk      Nullable(Float64),
    tumbuh    Nullable(Float64),
    adhb_dki  Nullable(Float64),
    kontribusi Nullable(Float64),
    tumbuh_dki Nullable(Float64),
    tumbuh_non_ekraf Nullable(Float64),
    target_kontribusi_persen Nullable(Float64)""",
        "order_by": "cakupan, periode, urut",
        "select": """
SELECT
    'makro'                                                    AS cakupan,
    coalesce(m.periode, '')                                    AS periode,
    ''                                                         AS subsektor,
    toUInt8(0)                                                 AS urut,
    m.adhb_ekraf                                               AS adhb,
    m.adhk_ekraf                                               AS adhk,
    m.tumbuh_ekraf                                             AS tumbuh,
    m.adhb_dki                                                 AS adhb_dki,
    m.kontribusi                                               AS kontribusi,
    m.tumbuh_dki                                               AS tumbuh_dki,
    m.tumbuh_non_ekraf                                         AS tumbuh_non_ekraf,
    t.target_kontribusi_persen                                 AS target_kontribusi_persen
FROM silver.pdrb_ekraf_makro AS m
LEFT JOIN silver.target_kontribusi_ekraf_rpjmd AS t
       ON toUInt16(coalesce(t.tahun, 0)) =
          toUInt16(multiIf(like(coalesce(m.periode, ''), 'S1 %'),
                           substring(coalesce(m.periode, ''), 4),
                           coalesce(m.periode, '')))

UNION ALL

SELECT
    'subsektor'                                                AS cakupan,
    coalesce(s.periode, '')                                    AS periode,
    s.subsektor                                                AS subsektor,
    d.urut                                                     AS urut,
    s.adhb                                                     AS adhb,
    s.adhk                                                     AS adhk,
    s.tumbuh                                                   AS tumbuh,
    CAST(NULL, 'Nullable(Float64)')                            AS adhb_dki,
    CAST(NULL, 'Nullable(Float64)')                            AS kontribusi,
    CAST(NULL, 'Nullable(Float64)')                            AS tumbuh_dki,
    CAST(NULL, 'Nullable(Float64)')                            AS tumbuh_non_ekraf,
    CAST(NULL, 'Nullable(Float64)')                            AS target_kontribusi_persen
FROM silver.pdrb_ekraf_subsektor AS s
INNER JOIN silver.dim_subsektor_ekraf AS d ON d.nama = s.subsektor

UNION ALL

SELECT
    'target'                                                   AS cakupan,
    toString(toUInt16(tahun))                                  AS periode,
    ''                                                         AS subsektor,
    toUInt8(0)                                                 AS urut,
    CAST(NULL, 'Nullable(Float64)')                            AS adhb,
    CAST(NULL, 'Nullable(Float64)')                            AS adhk,
    CAST(NULL, 'Nullable(Float64)')                            AS tumbuh,
    CAST(NULL, 'Nullable(Float64)')                            AS adhb_dki,
    CAST(NULL, 'Nullable(Float64)')                            AS kontribusi,
    CAST(NULL, 'Nullable(Float64)')                            AS tumbuh_dki,
    CAST(NULL, 'Nullable(Float64)')                            AS tumbuh_non_ekraf,
    target_kontribusi_persen                                   AS target_kontribusi_persen
FROM silver.target_kontribusi_ekraf_rpjmd
WHERE tahun IS NOT NULL""",
    },
    # Target RPJMD sebagai mart tersendiri: referensi tahunan yang harus tetap
    # utuh walau realisasinya belum ada (mis. target wisman 2027–2030).
    # Karena itu target TIDAK hanya menumpang di `mart_wisman` (baris 2027+
    # belum ada realisasinya) — konsumen `TARGET_WISMAN` membaca mart ini.
    "mart_target_rpjmd": {
        "kolom": """
    indikator   String,
    tahun       String,
    satuan      String,
    dasar_hukum String,
    target      Float64""",
        "order_by": "indikator, tahun",
        "select": """
SELECT
    'wisman'                        AS indikator,
    toString(toUInt16(tahun))       AS tahun,
    coalesce(satuan, '')            AS satuan,
    coalesce(dasar_hukum, '')       AS dasar_hukum,
    toFloat64(target_wisman)        AS target
FROM silver.target_wisman
WHERE tahun IS NOT NULL

UNION ALL

SELECT
    'kontribusi_ekraf'                      AS indikator,
    toString(toUInt16(tahun))               AS tahun,
    coalesce(satuan, '')                    AS satuan,
    coalesce(dasar_hukum, '')               AS dasar_hukum,
    toFloat64(target_kontribusi_persen)     AS target
FROM silver.target_kontribusi_ekraf_rpjmd
WHERE tahun IS NOT NULL""",
    },
}

# Urutan publikasi: dimensi yang dipakai mart (dim_subsektor_ekraf) dibangun
# lebih dulu oleh `clickhouse/sql/25-dim-fase1.sql`; di sini tinggal mart.
URUTAN: tuple[str, ...] = (
    "mart_wisman",
    "mart_wisman_pintu",
    "mart_wisnus",
    "mart_kunjungan_dtw",
    "mart_pdrb_ekraf",
    "mart_target_rpjmd",
)


def definisi(nama: str) -> dict[str, str]:
    """Definisi satu mart; KeyError dengan pesan jelas bila nama tak dikenal."""
    if nama not in MART:
        raise KeyError(f"mart tidak dikenal: {nama!r} (pilihan: {', '.join(URUTAN)})")
    return MART[nama]


def klien():
    """Klien ClickHouse dari env CH_URL/CH_HOST (akun `dispar`, bukan `dispar_app`).

    Mart perlu CREATE/INSERT/EXCHANGE, jadi akun read-only aplikasi tidak cukup.
    """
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
