-- ============================================================================
-- Fase 3.4 — ROLLBACK penguncian RBAC `dispar_app`
-- ============================================================================
-- Pakai bila setelah 01-grant-dispar-app.sql ada halaman/endpoint yang gagal
-- karena ACCESS_DENIED. Skrip ini mengembalikan keadaan 2026-11-25 (grant
-- lebar ON *.*) — proteksi tetap ada lewat profil `<readonly>1`, tetapi TIDAK
-- ada lagi pembatasan per database.
--
--   clickhouse-client --user dispar --password "$CH_PASSWORD" --multiquery < 03-rollback-rbac.sql
--
-- Grant asli dicatat apa adanya dari `SHOW GRANTS FOR dispar_app` sebelum
-- penguncian. Urutan penting: cabut dulu grant sempit, baru pasang yang lebar.
-- ============================================================================

REVOKE ALL ON gold.* FROM dispar_app;
REVOKE ALL ON silver_sdi.* FROM dispar_app;
REVOKE ALL ON _meta.v_katalog_medallion FROM dispar_app;
REVOKE ALL ON _meta.v_quality FROM dispar_app;
REVOKE ALL ON _meta.v_karantina FROM dispar_app;
REVOKE ALL ON _meta.v_rowcount FROM dispar_app;
REVOKE ALL ON lake.`bronze_meta.dataset_catalog` FROM dispar_app;
REVOKE ALL ON lake.`bronze_meta.dataset_sync` FROM dispar_app;
REVOKE ALL ON lake.`bronze_meta.dataset_column` FROM dispar_app;
REVOKE ALL ON lake.`bronze_meta_sec.dataset_catalog` FROM dispar_app;
REVOKE ALL ON lake.`bronze_meta_sec.dataset_sync` FROM dispar_app;
REVOKE ALL ON lake.`bronze_meta_sec.dataset_column` FROM dispar_app;
REVOKE ALL ON serving.mart_hotel_scraped_booking FROM dispar_app;

-- Keadaan awal (grant lebar). `readonly=1` di profil app_readonly tetap aktif,
-- jadi ini hanya mengembalikan hak, bukan mengizinkan tulis.
GRANT SOURCES ON *.* TO dispar_app;
GRANT TABLE ENGINE ON * TO dispar_app;
GRANT SET DEFINER ON * TO dispar_app;
GRANT CHECK, SHOW, SELECT, INSERT, ALTER, CREATE, DROP, UNDROP TABLE, TRUNCATE,
      OPTIMIZE, BACKUP, KILL QUERY, KILL TRANSACTION, MOVE PARTITION BETWEEN SHARDS,
      SYSTEM, dictGet, displaySecretsInShowAndSelect, INTROSPECTION, CLUSTER, FILE,
      URL, REMOTE, MONGO, REDIS, MYSQL, POSTGRES, SQLITE, ODBC, JDBC, HDFS, S3,
      HIVE, AZURE, KAFKA, NATS, RABBITMQ, YTSAURUS, ARROW FLIGHT, SOURCES
   ON *.* TO dispar_app;
