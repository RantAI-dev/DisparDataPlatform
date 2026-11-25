-- ============================================================================
-- Fase 3.4 Medallion — kunci RBAC akun aplikasi `dispar_app`
-- ============================================================================
-- JANGAN DIJALANKAN SEBELUM URUTAN DI `docs/medallion-DEPLOY.md` DIPENUHI:
--   1. Dagster sudah beberapa hari membangun gold.mart_* (P0/P1/katalog);
--   2. dispar-v2 & dispar-data-api versi medallion sudah tayang;
--   3. paritas & uji asap lulus, 48 jam tanpa regresi.
--
-- Keadaan SEBELUM skrip ini (terukur 2026-11-25 di 192.168.18.148):
--   GRANT SOURCES ON *.*, GRANT TABLE ENGINE ON *, GRANT SET DEFINER ON *,
--   dan satu GRANT besar (SELECT, INSERT, ALTER, DROP, TRUNCATE, SYSTEM, …)
--   ON *.* — jadi pembatasan hari ini HANYA bergantung pada profil
--   `<readonly>1`. Skrip ini menjadikan pembatasan itu nyata di level GRANT.
--
-- Dijalankan sebagai user `dispar` (punya access_management=1):
--   clickhouse-client --user dispar --password "$CH_PASSWORD" --multiquery < 01-grant-dispar-app.sql
--
-- Sifat: idempoten (aman diulang). Tidak ada DDL data — hanya hak akses.
-- ============================================================================

-- 1. Bersihkan grant lebar yang ada.
REVOKE ALL ON *.* FROM dispar_app;

-- 2. Gold: seluruh mart siap-saji (dashboard, Data API, Medallion Explorer).
GRANT SELECT ON gold.* TO dispar_app;

-- 3. Silver SDI: 298 view auto-typed 1:1 dataset (explorer /sdi, ekspor, AI,
--    penemuan titik /spatial).
GRANT SELECT ON silver_sdi.* TO dispar_app;

-- 4. Metadata katalog SDI — SATU-SATUNYA objek `lake.*` yang dibaca kode baru.
--    Explorer butuh judul/deskripsi/kolom dataset; AI butuh katalog untuk
--    memberi konteks. Tabel Bronze TIDAK diberikan.
GRANT SELECT ON lake.`bronze_meta.dataset_catalog` TO dispar_app;
GRANT SELECT ON lake.`bronze_meta.dataset_sync` TO dispar_app;
GRANT SELECT ON lake.`bronze_meta.dataset_column` TO dispar_app;
GRANT SELECT ON lake.`bronze_meta_sec.dataset_catalog` TO dispar_app;
GRANT SELECT ON lake.`bronze_meta_sec.dataset_sync` TO dispar_app;
GRANT SELECT ON lake.`bronze_meta_sec.dataset_column` TO dispar_app;

-- 5. Tata kelola: hanya pintu baca katalog (bukan tabel mentah _meta/_silver_meta).
GRANT SELECT ON _meta.v_katalog_medallion TO dispar_app;
GRANT SELECT ON _meta.v_quality TO dispar_app;
GRANT SELECT ON _meta.v_karantina TO dispar_app;
GRANT SELECT ON _meta.v_rowcount TO dispar_app;

-- 6. EKSEPSI SEMENTARA (hapus setelah langkah bersih-bersih):
--    `app/api/hotels/scraped/route.ts` (Hotel POC) masih membaca mart lama.
--    Migrasikan ke `gold.mart_hotel_scraped` dulu, baru cabut grant ini.
GRANT SELECT ON serving.mart_hotel_scraped_booking TO dispar_app;

-- 7. SHOW/DESCRIBE: `SHOW TABLES` & `DESCRIBE TABLE` dipakai explorer dan
--    builder peta data AI. Di ClickHouse modern hak `SELECT` pada objek sudah
--    cukup untuk keduanya; bila versi server menolak, tambahkan:
-- GRANT SHOW ON gold.* TO dispar_app;
-- GRANT SHOW ON silver_sdi.* TO dispar_app;
