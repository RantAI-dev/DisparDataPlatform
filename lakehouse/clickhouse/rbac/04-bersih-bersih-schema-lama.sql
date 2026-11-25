-- ============================================================================
-- Fase 3.4 — bersih-bersih schema lama (JANGAN DIJALANKAN SEKARANG)
-- ============================================================================
-- Prasyarat (semua wajib):
--   1. dispar-v2 & dispar-data-api versi medallion tayang ≥ 48 jam tanpa regresi;
--   2. `02-uji-negatif.sh` lulus;
--   3. cutover dimensi (`lakehouse/scripts/cutover_dimensi.py --terapkan`) sudah
--      dijalankan dan produk sudah dicek;
--   4. `gold.mart_katalog_medallion` tidak lagi menyebut objek yang di-drop,
--      dan `grep -rn "serving\.\|FROM silver\." platform-v2 lakehouse/data-api`
--      tidak menemukan pembaca yang tertinggal (kecuali route Hotel POC yang
--      sudah dimigrasikan lebih dulu);
--   5. backup/restore point tersedia (lihat `docs/DEPLOY-RUNBOOK.md`).
--
-- Ada DUA jenis langkah di bawah: yang bisa dijalankan apa adanya, dan yang
-- harus DIBANGKITKAN dulu (query generator) karena melibatkan ratusan nama.
-- Selalu jalankan versi generator, periksa hasilnya, baru eksekusi.
--
-- Rollback: satu-satunya jalan adalah restore backup — skrip ini menghapus.
-- ============================================================================

-- ── A. serving.* (14 objek, termasuk 7 tabel `*_baru` swap lama) ───────────
DROP TABLE IF EXISTS serving.mart_wisman_baru;
DROP TABLE IF EXISTS serving.mart_wisman_refresh_baru;
DROP TABLE IF EXISTS serving.mart_kunjungan_dtw_baru;
DROP TABLE IF EXISTS serving.mart_kuliner_baru;
DROP TABLE IF EXISTS serving.mart_event_baru;
DROP TABLE IF EXISTS serving.mart_atlas_baru;
DROP TABLE IF EXISTS serving.mart_gci_readiness_baru;
DROP TABLE IF EXISTS serving.mart_wisman;
DROP TABLE IF EXISTS serving.mart_kunjungan_dtw;
DROP TABLE IF EXISTS serving.mart_kuliner;
DROP TABLE IF EXISTS serving.mart_event;
DROP TABLE IF EXISTS serving.mart_atlas;
DROP TABLE IF EXISTS serving.mart_gci_readiness;
DROP TABLE IF EXISTS serving.mart_hotel_scraped_booking;

-- ── B. konform.* (18 objek; dimensi sudah pindah ke silver.dim_*) ─────────
DROP TABLE IF EXISTS konform.tc_f_wisman_negara_bulanan;
DROP TABLE IF EXISTS konform.tc_f_wisman_pintu_bulanan;
DROP TABLE IF EXISTS konform.tc_f_wisnus_kota_bulanan;
DROP TABLE IF EXISTS konform.f_wisman_negara_bulanan;
DROP TABLE IF EXISTS konform.f_wisman_pintu_bulanan;
DROP TABLE IF EXISTS konform.f_wisnus_kota_bulanan;
DROP TABLE IF EXISTS konform.f_wisman_bulanan;
DROP TABLE IF EXISTS konform.f_target_wisman;
DROP TABLE IF EXISTS konform.dim_negara_ambigu;
DROP TABLE IF EXISTS konform.dim_negara_kunci;
DROP TABLE IF EXISTS konform.dim_wilayah_ambigu;
DROP TABLE IF EXISTS konform.dim_wilayah_kunci;
DROP TABLE IF EXISTS konform.dim_pintu_masuk_kunci;
DROP TABLE IF EXISTS konform.dim_negara;
DROP TABLE IF EXISTS konform.dim_wilayah;
DROP TABLE IF EXISTS konform.dim_periode;
DROP TABLE IF EXISTS konform.dim_pintu_masuk;
DROP TABLE IF EXISTS konform.tak_cocok;

-- ── C. silver.dim_* lama (sudah ditukar dengan `_v2`) ─────────────────────
-- Jalankan HANYA setelah cutover_dimensi.py --terapkan sukses.
DROP TABLE IF EXISTS silver.dim_negara_lama;
DROP TABLE IF EXISTS silver.dim_wilayah_lama;
DROP TABLE IF EXISTS silver.dim_periode_lama;
DROP TABLE IF EXISTS silver.dim_pintu_masuk_lama;

-- ── D. silver.* view yang sudah pindah ke silver_sdi.* (296 view) ─────────
-- DIBANGKITKAN, bukan ditulis manual: nama view berasal dari katalog server.
--
--   SELECT concat('DROP VIEW IF EXISTS silver.`', name, '`;') AS sql
--   FROM system.tables
--   WHERE database = 'silver' AND engine = 'View'
--     AND name IN (SELECT name FROM system.tables WHERE database = 'silver_sdi')
--   ORDER BY name
--   INTO OUTFILE 'drop-silver-lama.sql';
--
-- Periksa jumlah barisnya (harus 296) lalu jalankan:
--   clickhouse-client --user dispar --password "$CH_PASSWORD" --multiquery < drop-silver-lama.sql
--
-- Catatan: `silver.ent_*` (tambalan kurasi Fase 2) dan `silver.dim_*` baru
-- TIDAK termasuk — keduanya masih dipakai mart Gold.
