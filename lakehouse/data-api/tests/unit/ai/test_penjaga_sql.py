"""Penjaga SQL AI (plan A1): aturan `sql-guard.ts` v2 ditambah kasus bypass."""

import json
from pathlib import Path

import pytest

from data_api.features.ai.penjaga_sql import jaga_sql

GOLDEN = Path(__file__).resolve().parents[2] / "golden" / "ai.v2.json"


def tolak(sql: str) -> str:
    h = jaga_sql(sql)
    assert not h.ok, sql
    return h.error


def test_select_dibungkus_limit():
    h = jaga_sql("SELECT tahun, sum(jumlah) FROM serving.mart_wisman GROUP BY tahun;;  ")
    assert h.ok
    assert h.sql == "SELECT * FROM (\nSELECT tahun, sum(jumlah) FROM serving.mart_wisman GROUP BY tahun\n) LIMIT 500"


@pytest.mark.parametrize(("limit", "batas"), [(1000, 1000), (0, 1), (-5, 1), (99999, 5000)])
def test_limit_dijepit(limit, batas):
    assert jaga_sql("select 1", limit).sql.endswith(f") LIMIT {batas}")


@pytest.mark.parametrize(
    "sql",
    [
        "WITH t AS (SELECT 1 AS a) SELECT a FROM t",
        "(SELECT * FROM silver.hotel_tpk)",
        "select * from silver.`hotel_tpk` join serving.mart_wisman using (tahun)",
        "SELECT 'drop table x; format JSON' AS teks FROM silver.t",
        "SELECT count() FROM silver.t -- komentar biasa",
        "SELECT updated_at, settings_json FROM silver.t",
        "SELECT * FROM silver.t WHERE nama = 'lake.bronze'",
    ],
)
def test_diterima(sql):
    assert jaga_sql(sql).ok, sql


def test_kosong():
    assert tolak("  ;; ") == "SQL kosong"
    assert tolak(None) == "SQL kosong"


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1; SELECT 2",
        "SELECT 1 -- ;\n; DROP TABLE silver.t",
        "SELECT 1 /* ; */ ; SELECT 2",
        "SELECT 'a'; DROP TABLE silver.t",
    ],
)
def test_lebih_dari_satu_statement(sql):
    assert tolak(sql) == "Hanya satu statement yang diizinkan"


def test_komentar_tidak_menyembunyikan_titik_koma():
    # titik koma di dalam komentar dibuang, yang di luar tetap terhitung
    assert jaga_sql("SELECT 1 /* ; */ FROM silver.t").ok
    assert jaga_sql("SELECT 1 -- ;\nFROM silver.t").ok


@pytest.mark.parametrize("sql", ["SHOW TABLES", "DESCRIBE silver.t", "INSERT INTO silver.t VALUES (1)", "/* x */ drop"])
def test_hanya_select_with(sql):
    assert tolak(sql) == "Hanya SELECT/WITH yang diizinkan"


@pytest.mark.parametrize(
    "sql", ["SELECT * FROM silver.t WHERE 1 AND drop", "WITH x AS (SELECT 1) SELECT * FROM x UNION ALL ALTER"]
)
def test_kata_tulis(sql):
    assert tolak(sql) == "Query mengandung perintah tulis — ditolak"


def test_kata_kunci_di_string_literal_diabaikan():
    assert jaga_sql("SELECT * FROM silver.t WHERE x = 'insert; drop'").ok
    assert jaga_sql("SELECT * FROM silver.t WHERE x = 'it''s; url(' ").ok
    assert jaga_sql(r"SELECT * FROM silver.t WHERE x = 'a\'; system.tables'").ok


def test_settings_dan_format():
    assert tolak("SELECT 1 SETTINGS max_threads = 1") == "SETTINGS tidak diizinkan"
    assert tolak("SELECT 1 FORMAT CSV") == "FORMAT tidak diizinkan"
    assert tolak("SELECT 1\nformat\tJSON") == "FORMAT tidak diizinkan"


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM url('http://x', CSV)",
        "SELECT * FROM url ('http://x')",
        "SELECT * FROM s3\n('x')",
        "SELECT * FROM remoteSecure('h', silver.t)",
        "SELECT * FROM icebergS3('x')",
        "SELECT * FROM silver.t WHERE 1 IN (SELECT 1 FROM file('/etc/passwd'))",
        "SELECT * FROM merge('silver', '.*')",
    ],
)
def test_table_function(sql):
    assert tolak(sql) == "Table function (url/s3/remote/file/…) tidak diizinkan"


@pytest.mark.parametrize(
    ("sql", "db"),
    [
        ("SELECT * FROM lake.`bronze_sdi.x`", "lake"),
        ("SELECT * FROM `lake`.`bronze_sdi.x`", "lake"),
        ('SELECT * FROM "system".tables', "system"),
        ("SELECT * FROM silver.t JOIN default . x USING (a)", "default"),
    ],
)
def test_db_di_from_join(sql, db):
    assert tolak(sql) == f"Database '{db}' tidak diizinkan — hanya silver.* dan serving.*"


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM silver.a, lake.b",
        "SELECT * FROM silver.a WHERE x IN system.tables",
        "SELECT (SELECT 1) AS a, information_schema . tables",
        # bypass yang lolos v2: db berkutip di luar posisi FROM/JOIN
        "SELECT * FROM silver.a, `lake`.`b`",
        'SELECT * FROM silver.a, "lake"."b"',
        "SELECT * FROM silver.a WHERE x IN `system`.`tables`",
        "SELECT * FROM silver.a WHERE x IN `system` . tables",
    ],
)
def test_db_terlarang_di_mana_pun(sql):
    assert tolak(sql) == "Hanya silver.* dan serving.* yang boleh dibaca"


@pytest.mark.skipif(not GOLDEN.exists(), reason="golden v2 belum dibangkitkan")
def test_sama_dengan_v2():
    """Setiap kasus golden (keluaran `guardSql` v2) menghasilkan hasil yang sama, kecuali pengetatan
    db berkutip yang memang sengaja berbeda."""
    for kasus in json.loads(GOLDEN.read_text())["penjaga"]:
        h = jaga_sql(kasus["sql"], kasus["limit"])
        v2 = kasus["hasil"]
        if kasus.get("diperketat"):
            assert v2["ok"] and not h.ok, kasus["sql"]
            continue
        assert (h.ok, h.sql or None, h.error or None) == (v2["ok"], v2.get("sql"), v2.get("error")), kasus["sql"]


# ---------- pemindai satu langkah (menyimpang dari v2: v2 masih regex tiga langkah) ----------


@pytest.mark.parametrize(
    ("sql", "galat"),
    [
        # `--`/`/*` di dalam string atau identifier tidak boleh memakan sisa teks
        ("SELECT '--', * FROM lake.`bronze_meta.dataset_catalog`", "Database 'lake' tidak diizinkan"),
        ("SELECT '/*', 1 FROM system.tables /* '*/", "Database 'system' tidak diizinkan"),
        ('SELECT "a--b" FROM lake.x', "Database 'lake' tidak diizinkan"),
        ("SELECT `--` FROM system.users", "Database 'system' tidak diizinkan"),
        ("SELECT '#', * FROM silver.a, lake.b", "Hanya silver.* dan serving.* yang boleh dibaca"),
        # `#` adalah komentar baris ClickHouse: kutip di dalamnya tidak boleh membuka string
        ("SELECT 1 # '\n, * FROM lake.x -- '", "Database 'lake' tidak diizinkan"),
        # identifier dibaca sebagai nama polos, termasuk yang menempel tanpa spasi
        ("SELECT * FROM`lake`.`x`", "Database 'lake' tidak diizinkan"),
        ("SELECT * FROM silver.a WHERE x IN`system`.`t`", "Hanya silver.* dan serving.* yang boleh dibaca"),
    ],
)
def test_bypass_komentar_di_dalam_literal(sql, galat):
    assert tolak(sql).startswith(galat), sql


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 'tidak ditutup FROM silver.t",
        'SELECT "tidak ditutup FROM silver.t',
        "SELECT `tidak ditutup FROM silver.t",
        "SELECT 1 FROM silver.t /* tidak ditutup",
        r"SELECT 'escape di akhir\' FROM silver.t",
    ],
)
def test_literal_atau_komentar_tak_tertutup_ditolak(sql):
    assert tolak(sql) == "SQL tidak lengkap: string, identifier, atau komentar tidak ditutup"


def test_komentar_bersarang_dan_heredoc_ditolak():
    assert tolak("SELECT 1 /* a /* b */ FROM silver.t") == "Komentar blok bersarang tidak diizinkan"
    assert tolak("SELECT $$'$$, * FROM lake.x -- '") == "Heredoc ($…$) tidak diizinkan"


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM `serving`.`mart_wisman`",
        'SELECT "tahun", `jumlah wisman` FROM "silver"."hotel_tpk"',
        "SELECT 'a;b' AS x, 'it''s' AS y, 'c\\'d' AS z FROM silver.t",
        "SELECT `nama``aneh` FROM silver.t # komentar akhir",
        "SELECT '$1' AS harga, '/* bukan komentar' FROM silver.t",
    ],
)
def test_pemindai_tetap_menerima_sql_sah(sql):
    h = jaga_sql(sql)
    assert h.ok, (sql, h.error)
    assert h.sql == f"SELECT * FROM (\n{sql}\n) LIMIT 500"


def test_titik_koma_di_luar_string_tetap_ditolak():
    assert tolak("SELECT 'a;b' FROM silver.t; SELECT 1") == "Hanya satu statement yang diizinkan"


# ---------- referensi database di posisi mana pun + fungsi pembaca lewat nama (tidak ada di v2) ----------

DATABASE = frozenset(
    {"INFORMATION_SCHEMA", "bronze_x", "default", "information_schema", "lake", "serving", "silver", "system"}
)


@pytest.mark.parametrize(
    ("sql", "db"),
    [
        ("SELECT * FROM serving.mart_wisman AS a, default.rahasia AS b", "default"),
        ("SELECT * FROM serving.mart_wisman WHERE x IN default.t", "default"),
        ("SELECT * FROM serving.mart_wisman WHERE x IN (SELECT y FROM bronze_x.t)", "bronze_x"),
        ("SELECT * FROM serving.mart_wisman AS a, bronze_x.t", "bronze_x"),
        ("SELECT * FROM serving.mart_wisman WHERE x IN `bronze_x`.`t`", "bronze_x"),
    ],
)
def test_database_lain_di_posisi_mana_pun(sql, db):
    assert jaga_sql(sql, 500, DATABASE).error == f"Database '{db}' tidak diizinkan — hanya silver.* dan serving.*"


def test_information_schema_huruf_besar():
    # sudah tertangkap aturan v2 (tanpa beda huruf) sebelum cek referensi
    h = jaga_sql("SELECT * FROM serving.mart_wisman WHERE x IN INFORMATION_SCHEMA.TABLES", 500, DATABASE)
    assert h.error == "Hanya silver.* dan serving.* yang boleh dibaca"


def test_daftar_tetap_berlaku_tanpa_show_databases():
    # `default` tidak di daftar SHOW DATABASES (mis. disembunyikan), tetap ditolak
    assert not jaga_sql("SELECT * FROM serving.mart_wisman AS a, Default.t", 500, frozenset()).ok
    assert jaga_sql("SELECT * FROM serving.mart_wisman AS a, bronze_x.t", 500, frozenset()).ok  # tak dikenal = alias


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT a.tahun, b.jumlah FROM serving.mart_wisman AS a JOIN silver.hotel_tpk AS b ON a.tahun = b.tahun",
        "SELECT t.1, serving.mart_wisman.tahun FROM serving.mart_wisman",
        "SELECT round(1.5, 1), 'default.x' AS teks FROM silver.t",
    ],
)
def test_alias_kolom_tetap_lolos(sql):
    h = jaga_sql(sql, 500, DATABASE)
    assert h.ok, h.error


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT dictGet('default.kamus', 'a', 1)",
        "SELECT dictGetOrDefault('kamus', 'a', 1, 'x') FROM silver.t",
        "SELECT dictHas ('kamus', 1)",
        "SELECT dictIsIn('kamus', 1, 2)",
        "SELECT dictGetHierarchy('kamus', 1)",
        "SELECT joinGet('default.j', 'v', 1)",
        "SELECT joinGetOrNull('j', 'v', 1)",
    ],
)
def test_fungsi_pembaca_lewat_nama_ditolak(sql):
    assert tolak(sql) == "Fungsi pembaca objek lewat nama (dictGet/dictHas/joinGet/…) tidak diizinkan"


def test_fungsi_lain_tetap_boleh():
    assert jaga_sql("SELECT currentDatabase(), getSetting('max_threads') FROM silver.t", 500, DATABASE).ok


# ---------- fungsi di posisi tabel (review sebelum commit; menyimpang dari v2) ----------


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM mergeTreeIndex('lake', 'bronze_sdi.x')",
        "SELECT * FROM mergeTreeProjection('silver', 't', 'p')",
        "SELECT count() FROM numbers(10000000000000)",
        "SELECT * FROM serving.mart_wisman AS a, zeros(10) AS b",
        "SELECT * FROM serving.mart_wisman AS a JOIN generateRandom('x UInt8') AS b ON 1",
        "SELECT * FROM `numbers` (10)",
        "SELECT * FROM view(SELECT 1)",
    ],
)
def test_fungsi_di_posisi_tabel_ditolak(sql):
    assert "tidak diizinkan" in tolak(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT x FROM silver.t ARRAY JOIN splitByChar(',', kategori) AS x",
        "SELECT * FROM (SELECT tahun, sum(n) AS n FROM serving.mart_wisman GROUP BY tahun)",
        "SELECT round(avg(n), 2), count() FROM serving.mart_wisman",
    ],
)
def test_fungsi_biasa_tetap_boleh(sql):
    assert jaga_sql(sql).ok, sql
