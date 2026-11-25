-- Fase 1 Medallion (2026-11-25): tiga dimensi baru lapisan `silver`.
--
-- Hanya NAMA BARU yang dibuat di sini. Dimensi lama (`silver.dim_negara`,
-- `dim_wilayah`, `dim_periode`, `dim_bulan`) TIDAK disentuh karena masih dibaca
-- kode yang tayang (`dispar_ingest.refresh.refresh_wisman`, `konform`, app v2).
-- Konsolidasi `konform.dim_*` → `silver.dim_*` dengan nama sama dijadwalkan
-- Fase 3 (butuh cutover pembaca sekaligus), lihat laporan Fase 1.
--
-- Idempoten: CREATE OR REPLACE + INSERT, aman dijalankan ulang tiap refresh.
-- Berkas ini dijalankan setelah view Silver otomatis ada (`2*.sql`), yaitu oleh
-- `dispar_ingest.refresh.apply_curated_gold` dan `scripts/apply-sql.sh`.

-- ── silver.dim_subsektor_ekraf ──────────────────────────────────────────────
-- 16 subsektor ekonomi kreatif + warna tetap. Sumber nama: `silver.pdrb_ekraf_subsektor`
-- (PDRB Ekraf DKI, BPS × Disparekraf); warna sama dengan
-- `platform-v2/lib/dashboard/subsektor-colors.ts` supaya subsektor berwarna sama
-- di semua grafik. Nama sengaja persis seperti di sumber agar join tanpa padanan.
CREATE OR REPLACE TABLE silver.dim_subsektor_ekraf (
    urut  UInt8,
    nama  String,
    kunci String,
    warna String
) ENGINE = MergeTree ORDER BY urut;

INSERT INTO silver.dim_subsektor_ekraf
SELECT * FROM VALUES(
    'urut UInt8, nama String, kunci String, warna String',
    (1,  'Arsitektur',                        'arsitektur',                     '#64748b'),
    (2,  'Desain Interior',                   'desain interior',                '#0891b2'),
    (3,  'Desain Komunikasi Visual',          'desain komunikasi visual',       '#7c3aed'),
    (4,  'Desain Produk',                     'desain produk',                  '#db2777'),
    (5,  'Film, Animasi, dan Video',          'film animasi dan video',         '#f0a13a'),
    (6,  'Fotografi',                         'fotografi',                      '#0d9488'),
    (7,  'Kriya',                             'kriya',                          '#a16207'),
    (8,  'Kuliner',                           'kuliner',                        '#ed6b23'),
    (9,  'Musik',                             'musik',                          '#9333ea'),
    (10, 'Fashion',                           'fashion',                        '#e11d48'),
    (11, 'Aplikasi dan Pengembang Permainan', 'aplikasi dan pengembang permainan', '#2563eb'),
    (12, 'Penerbitan',                        'penerbitan',                     '#65a30d'),
    (13, 'Periklanan',                        'periklanan',                     '#0e7c42'),
    (14, 'Televisi dan Radio',                'televisi dan radio',             '#0369a1'),
    (15, 'Seni Pertunjukan',                  'seni pertunjukan',               '#c2410c'),
    (16, 'Seni Rupa',                         'seni rupa',                      '#4f46e5')
);

-- ── silver.dim_destinasi ───────────────────────────────────────────────────
-- Daftar destinasi/DTW + koordinat. Dua sumber digabung apa adanya:
--   1. SDI "jumlah kunjungan wisatawan ke obyek wisata menurut lokasi" (29 obyek,
--      lengkap dengan alamat & koordinat),
--   2. `silver.kunjungan_dtw` (31 DTW hasil kurasi) untuk destinasi yang belum
--      punya baris koordinat.
-- Penyamaan nama longgar (mis. "TIJA Ancol" vs "TAMAN IMPIAN JAYA ANCOL")
-- SENGAJA belum dilakukan: butuh keputusan pemilik data, dijadwalkan Fase 3.
CREATE OR REPLACE TABLE silver.dim_destinasi (
    kode      String,
    nama      String,
    alamat    String,
    latitude  Nullable(Float64),
    longitude Nullable(Float64),
    sumber    String
) ENGINE = MergeTree ORDER BY kode;

INSERT INTO silver.dim_destinasi
-- Satu baris per `kode`. Bila destinasi yang sama muncul di kedua sumber,
-- baris SDI menang (punya alamat & koordinat): `prioritas` 1 < 2.
SELECT
    kode,
    argMin(nama, prioritas)      AS nama,
    argMin(alamat, prioritas)    AS alamat,
    argMin(latitude, prioritas)  AS latitude,
    argMin(longitude, prioritas) AS longitude,
    argMin(sumber, prioritas)    AS sumber
FROM (
    SELECT
        lower(replaceRegexpAll(obyek_wisata, '[^a-zA-Z0-9]+', '-')) AS kode,
        obyek_wisata                    AS nama,
        coalesce(any(alamat), '')       AS alamat,
        max(latitude)                   AS latitude,
        max(longitude)                  AS longitude,
        'SDI obyek wisata'              AS sumber,
        toUInt8(1)                      AS prioritas
    FROM silver.jumlah_kunjungan_wisatawan_ke_obyek_wisata_menurut_lokasi_di_provinsi_dki_jakarta
    WHERE obyek_wisata IS NOT NULL
    GROUP BY obyek_wisata

    UNION ALL

    SELECT
        lower(replaceRegexpAll(destinasi, '[^a-zA-Z0-9]+', '-')) AS kode,
        destinasi                       AS nama,
        ''                              AS alamat,
        CAST(NULL, 'Nullable(Float64)') AS latitude,
        CAST(NULL, 'Nullable(Float64)') AS longitude,
        'silver.kunjungan_dtw'          AS sumber,
        toUInt8(2)                      AS prioritas
    FROM silver.kunjungan_dtw
    WHERE destinasi IS NOT NULL
    GROUP BY destinasi
)
GROUP BY kode;

-- ── silver.dim_indikator_global ────────────────────────────────────────────
-- 28 indikator GCI (8) + GPCI (20) dengan nomor urut stabil per framework.
-- Sumber: `silver.dim_indikator` (sudah memuat kode/framework/dimensi/grup/
-- definisi/pemilik/readiness). Kolom `official_no` dan nilai benchmark BELUM
-- ditambahkan: belum ada berkas sumbernya di lake — dicatat sebagai utang data
-- Fase 2, jangan diisi taksiran.
CREATE OR REPLACE TABLE silver.dim_indikator_global (
    urut           UInt8,
    kode           String,
    framework      String,
    dimensi        String,
    grup           String,
    nama           String,
    definisi       String,
    pemilik        String,
    data_tersedia  UInt8,
    readiness      String,
    readiness_urut UInt8
) ENGINE = MergeTree ORDER BY (framework, urut);

INSERT INTO silver.dim_indikator_global
SELECT
    toUInt8(row_number() OVER (PARTITION BY framework ORDER BY kode)) AS urut,
    kode,
    coalesce(framework, '')       AS framework,
    coalesce(dimensi, '')         AS dimensi,
    coalesce(grup, '')            AS grup,
    coalesce(nama, kode)          AS nama,
    coalesce(definisi, '')        AS definisi,
    coalesce(pemilik, '')         AS pemilik,
    toUInt8(coalesce(data_tersedia, 0)) AS data_tersedia,
    coalesce(readiness, '')       AS readiness,
    toUInt8(multiIf(readiness = 'ready', 2, readiness = 'partial', 1, 0)) AS readiness_urut
FROM silver.dim_indikator
WHERE kode IS NOT NULL;
