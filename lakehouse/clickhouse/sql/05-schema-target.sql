-- Fase 0 Medallion (2026-11-25): database target untuk migrasi bertahap.
--
-- Dibuat berdampingan dengan `serving` lama supaya dispar.rantai.dev tetap
-- hidup selama Fase 1-2. Berkas ini HANYA membuat database kosong; tidak ada
-- tabel, DROP, ALTER, atau EXCHANGE di sini. Idempoten: aman dijalankan ulang.
--
-- Peran masing-masing:
--   _staging    tabel bayangan untuk swap atomik (pengganti serving.*_baru)
--   _meta       tata kelola: quality, karantina, rowcount_history, kolom_tipe,
--               tak_cocok, katalog SDI (dibaca app lewat gold.mart_katalog_medallion)
--   silver_sdi  182 view auto-typed 1:1 dataset SDI (explorer /sdi/[slug])
--   gold        12 mart siap-saji yang dibaca app & dispar-data-api
--
-- Pola publikasi mart (dijalankan oleh lakehouse/transform/mart.py, bukan di sini):
--   1. CREATE OR REPLACE TABLE _staging.<mart> (...) ENGINE = MergeTree ORDER BY (...);
--   2. INSERT INTO _staging.<mart> SELECT ...;
--   3. Bila gold.<mart> sudah ada:
--        EXCHANGE TABLES gold.<mart> AND _staging.<mart>;
--      Bila belum ada:
--        RENAME TABLE _staging.<mart> TO gold.<mart>;
-- Langkah 3 atomik, sehingga pembaca tidak pernah melihat mart setengah terisi.

CREATE DATABASE IF NOT EXISTS _staging;
CREATE DATABASE IF NOT EXISTS _meta;
CREATE DATABASE IF NOT EXISTS silver_sdi;
CREATE DATABASE IF NOT EXISTS gold;
