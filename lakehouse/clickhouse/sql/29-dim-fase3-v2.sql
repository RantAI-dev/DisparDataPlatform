-- Fase 3 Medallion, langkah dimensi (persiapan cutover — BELUM ditukar).
--
-- Tujuan: menyiapkan dimensi kanonik baru dari `konform.dim_*` (yang lengkap:
-- 255 negara + kamus alias, 863 wilayah, 5 tingkat periode) dalam bentuk yang
-- KOMPATIBEL dengan pembaca lama, yaitu tetap punya kolom `match_key` dan
-- `kode_iso3`/`nama_negara`/`nama_wilayah`/`tipe`.
--
-- Kenapa perlu kolom kompatibel: gate `refresh.refresh_wisman`, view
-- `20-silver-wisman.sql`, dan `21-silver-curated.sql` mencocokkan nilai mentah
-- lewat `kunci_cocok(x) = match_key`. Dimensi konform menyimpan kamus itu di
-- tabel `*_kunci` (satu baris per alias), jadi versi baru di sini "melebarkan"
-- kamus itu menjadi `match_key` — cakupan pencocokan hanya bisa bertambah.
--
-- Yang dibuat HANYA nama baru `<dimensi>_v2`. `silver.dim_*` yang dibaca
-- produksi TIDAK disentuh. Penukaran nama dilakukan terpisah oleh
-- `lakehouse/scripts/cutover_dimensi.py` (default: dry-run) setelah paritas
-- dinyatakan lulus; lihat `docs/medallion-DEPLOY.md`.
--
-- Idempoten: aman dijalankan ulang (CREATE OR REPLACE).

-- ── Negara ────────────────────────────────────────────────────────────────
-- Satu baris per alias yang tidak ambigu: nama Indonesia, nama Inggris, kode
-- ISO, dan alias dari berkas referensi. `kode` = ISO 3166-1 alpha-3.
CREATE OR REPLACE TABLE silver.dim_negara_v2
ENGINE = MergeTree
ORDER BY (match_key)
AS
SELECT
    k.kunci        AS match_key,
    n.kode         AS kode_iso3,
    n.nama         AS nama_negara,
    n.kawasan      AS kawasan,
    n.kode         AS kode,
    n.kode_iso2    AS kode_iso2,
    n.nama_inggris AS nama_inggris,
    n.jenis        AS jenis
FROM konform.dim_negara AS n
INNER JOIN konform.dim_negara_kunci AS k ON k.kode = n.kode;

-- ── Wilayah ───────────────────────────────────────────────────────────────
-- 863 baris (provinsi → kab/kota → kecamatan → kelurahan) + alias, dengan
-- `tipe` = tingkat supaya pembaca lama (`w.match_key = kunci_cocok(...)`) tetap
-- jalan tanpa perubahan SQL.
CREATE OR REPLACE TABLE silver.dim_wilayah_v2
ENGINE = MergeTree
ORDER BY (match_key)
AS
SELECT
    k.kunci           AS match_key,
    w.kode            AS kode,
    w.nama            AS nama_wilayah,
    w.tingkat         AS tipe,
    w.tingkat         AS tingkat,
    w.kode_induk      AS kode_induk,
    w.kode_provinsi   AS kode_provinsi,
    w.kode_kabkota    AS kode_kabkota,
    w.kode_kecamatan  AS kode_kecamatan,
    w.nama_kabkota    AS nama_kabkota,
    w.nama_kecamatan  AS nama_kecamatan,
    w.di_dki          AS di_dki
FROM konform.dim_wilayah AS w
INNER JOIN konform.dim_wilayah_kunci AS k
        ON k.kode = w.kode AND k.tingkat = w.tingkat;

-- ── Pintu masuk ───────────────────────────────────────────────────────────
-- Sebelumnya hanya ada `silver.ref_pintu_masuk` (tanpa kamus kunci). Versi ini
-- menambahkan `match_key` dari `konform.dim_pintu_masuk_kunci`.
CREATE OR REPLACE TABLE silver.dim_pintu_masuk_v2
ENGINE = MergeTree
ORDER BY (match_key)
AS
SELECT
    k.kunci        AS match_key,
    p.kode         AS kode,
    p.nama         AS nama,
    p.moda         AS moda,
    p.kode_provinsi AS kode_provinsi
FROM konform.dim_pintu_masuk AS p
INNER JOIN konform.dim_pintu_masuk_kunci AS k ON k.kode = p.kode;

-- ── Periode ───────────────────────────────────────────────────────────────
-- Pembaca lama memakai kalender harian (`tanggal Date`, `tahun`, `bulan_no`,
-- `nama_bulan`, `triwulan`, `semester`). Sumber baru menyimpan 5 tingkat;
-- versi ini memproyeksikan tingkat `hari` ke bentuk lama, dan menambah
-- `periode_id`/`tingkat` untuk pemakaian baru.
CREATE OR REPLACE TABLE silver.dim_periode_v2
ENGINE = MergeTree
ORDER BY (tanggal)
AS
SELECT
    tanggal_awal            AS tanggal,
    tahun                   AS tahun,
    assumeNotNull(bulan_no) AS bulan_no,
    monthName(tanggal_awal) AS nama_bulan,
    assumeNotNull(triwulan) AS triwulan,
    assumeNotNull(semester) AS semester,
    periode_id              AS periode_id,
    tingkat                 AS tingkat,
    tanggal_akhir           AS tanggal_akhir,
    label                   AS label
FROM konform.dim_periode
WHERE tingkat = 'hari';
