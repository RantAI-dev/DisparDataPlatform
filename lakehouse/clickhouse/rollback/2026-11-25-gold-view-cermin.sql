-- Jejak rollback Fase 1 Medallion (2026-11-25).
-- DDL asli 6 VIEW cermin Iceberg di database gold, hasil SHOW CREATE TABLE
-- pada ClickHouse 26.7.3.19 (192.168.18.148, user dispar) SEBELUM di-DROP.
-- View ini hanya berisi SELECT * FROM lake.<gold.mart_*> (cermin Iceberg dari
-- asset Dagster gold_iceberg); tidak ada app/data-api yang membacanya.
-- Pulihkan (bila perlu) dengan menjalankan pernyataan CREATE di bawah.

CREATE VIEW gold.mart_wisman
(
    `kode_negara` String,
    `negara` String,
    `kawasan` String,
    `tahun` Int32,
    `bulan_no` Int32,
    `bulan` String,
    `pintu_masuk` String,
    `jumlah` Float64
)
AS SELECT *
FROM lake.`gold.mart_wisman`
;

CREATE VIEW gold.mart_kunjungan_dtw
(
    `destinasi` String,
    `periode` String,
    `wisnus` Float64,
    `wisman` Float64,
    `total` Float64,
    `sumber` String,
    `tanggal_terbit` Nullable(Date32)
)
AS SELECT *
FROM lake.`gold.mart_kunjungan_dtw`
;

CREATE VIEW gold.mart_kuliner
(
    `wilayah` String,
    `kode_wilayah` String,
    `jenis_usaha` String,
    `tahun` Int32,
    `jumlah_usaha` Int32,
    `total_kapasitas` Float64
)
AS SELECT *
FROM lake.`gold.mart_kuliner`
;

CREATE VIEW gold.mart_atlas
(
    `kategori` String,
    `jumlah_poi` Int32,
    `rata_rating` Float64,
    `ada_koordinat` Int32
)
AS SELECT *
FROM lake.`gold.mart_atlas`
;

CREATE VIEW gold.mart_event
(
    `tahun` Int32,
    `jumlah_event` Int32
)
AS SELECT *
FROM lake.`gold.mart_event`
;

CREATE VIEW gold.mart_gci_readiness
(
    `kode` String,
    `framework` String,
    `dimensi` String,
    `grup` String,
    `nama` String,
    `definisi` String,
    `pemilik` String,
    `data_tersedia` Int32,
    `readiness` String,
    `readiness_urut` Int32
)
AS SELECT *
FROM lake.`gold.mart_gci_readiness`
;

