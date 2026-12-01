/** Penjaga SQL AI: aturan dasar ditambah kasus bypass (setara `test_penjaga_sql.py` di Data API). */
import assert from "node:assert/strict";
import { describe, test } from "node:test";
import { guardSql } from "./sql-guard.ts";

const DB_ERR = (db: string) => `Database '${db}' tidak diizinkan — hanya silver.* dan serving.*`;
const ONLY_SILVER_SERVING = "Hanya silver.* dan serving.* yang boleh dibaca";

function reject(sql: string, limit = 500, databases?: ReadonlySet<string>): string {
  const g = guardSql(sql, limit, databases);
  assert.equal(g.ok, false, sql);
  return (g as { error: string }).error;
}

function accept(sql: string, databases?: ReadonlySet<string>): string {
  const g = guardSql(sql, 500, databases);
  assert.ok(g.ok, `${sql} → ${g.ok ? "" : g.error}`);
  return g.sql;
}

describe("aturan dasar", () => {
  test("SELECT dibungkus LIMIT", () => {
    assert.equal(
      accept("SELECT tahun, sum(jumlah) FROM serving.mart_wisman GROUP BY tahun;;  "),
      "SELECT * FROM (\nSELECT tahun, sum(jumlah) FROM serving.mart_wisman GROUP BY tahun\n) LIMIT 500",
    );
  });

  test("limit dijepit 1..5000", () => {
    for (const [limit, cap] of [[1000, 1000], [0, 1], [-5, 1], [99999, 5000]]) {
      const g = guardSql("select 1", limit);
      assert.ok(g.ok && g.sql.endsWith(`) LIMIT ${cap}`), String(limit));
    }
  });

  test("query sah diterima", () => {
    for (const sql of [
      "WITH t AS (SELECT 1 AS a) SELECT a FROM t",
      "(SELECT * FROM silver.hotel_tpk)",
      "select * from silver.`hotel_tpk` join serving.mart_wisman using (tahun)",
      "SELECT 'drop table x; format JSON' AS teks FROM silver.t",
      "SELECT count() FROM silver.t -- komentar biasa",
      "SELECT updated_at, settings_json FROM silver.t",
      "SELECT * FROM silver.t WHERE nama = 'lake.bronze'",
    ])
      accept(sql);
  });

  test("kosong", () => {
    assert.equal(reject("  ;; "), "SQL kosong");
  });

  test("lebih dari satu statement", () => {
    for (const sql of [
      "SELECT 1; SELECT 2",
      "SELECT 1 -- ;\n; DROP TABLE silver.t",
      "SELECT 1 /* ; */ ; SELECT 2",
      "SELECT 'a'; DROP TABLE silver.t",
      "SELECT 'a;b' FROM silver.t; SELECT 1",
    ])
      assert.equal(reject(sql), "Hanya satu statement yang diizinkan", sql);
  });

  test("titik koma di dalam komentar dibuang", () => {
    accept("SELECT 1 /* ; */ FROM silver.t");
    accept("SELECT 1 -- ;\nFROM silver.t");
  });

  test("hanya SELECT/WITH", () => {
    for (const sql of ["SHOW TABLES", "DESCRIBE silver.t", "INSERT INTO silver.t VALUES (1)", "/* x */ drop"])
      assert.equal(reject(sql), "Hanya SELECT/WITH yang diizinkan", sql);
  });

  test("kata tulis", () => {
    for (const sql of ["SELECT * FROM silver.t WHERE 1 AND drop", "WITH x AS (SELECT 1) SELECT * FROM x UNION ALL ALTER"])
      assert.equal(reject(sql), "Query mengandung perintah tulis — ditolak", sql);
  });

  test("kata kunci di string literal diabaikan", () => {
    accept("SELECT * FROM silver.t WHERE x = 'insert; drop'");
    accept("SELECT * FROM silver.t WHERE x = 'it''s; url(' ");
    accept("SELECT * FROM silver.t WHERE x = 'a\\'; system.tables'");
  });

  test("SETTINGS dan FORMAT", () => {
    assert.equal(reject("SELECT 1 SETTINGS max_threads = 1"), "SETTINGS tidak diizinkan");
    assert.equal(reject("SELECT 1 FORMAT CSV"), "FORMAT tidak diizinkan");
    assert.equal(reject("SELECT 1\nformat\tJSON"), "FORMAT tidak diizinkan");
  });

  test("table function", () => {
    for (const sql of [
      "SELECT * FROM url('http://x', CSV)",
      "SELECT * FROM url ('http://x')",
      "SELECT * FROM s3\n('x')",
      "SELECT * FROM remoteSecure('h', silver.t)",
      "SELECT * FROM icebergS3('x')",
      "SELECT * FROM silver.t WHERE 1 IN (SELECT 1 FROM file('/etc/passwd'))",
      "SELECT * FROM merge('silver', '.*')",
    ])
      assert.equal(reject(sql), "Table function (url/s3/remote/file/…) tidak diizinkan", sql);
  });

  test("database di FROM/JOIN", () => {
    for (const [sql, db] of [
      ["SELECT * FROM lake.`bronze_sdi.x`", "lake"],
      ["SELECT * FROM `lake`.`bronze_sdi.x`", "lake"],
      ['SELECT * FROM "system".tables', "system"],
      ["SELECT * FROM silver.t JOIN default . x USING (a)", "default"],
    ])
      assert.equal(reject(sql), DB_ERR(db), sql);
  });

  test("database terlarang di posisi mana pun", () => {
    for (const sql of [
      "SELECT * FROM silver.a, lake.b",
      "SELECT * FROM silver.a WHERE x IN system.tables",
      "SELECT (SELECT 1) AS a, information_schema . tables",
      "SELECT * FROM silver.a, `lake`.`b`",
      'SELECT * FROM silver.a, "lake"."b"',
      "SELECT * FROM silver.a WHERE x IN `system`.`tables`",
      "SELECT * FROM silver.a WHERE x IN `system` . tables",
    ])
      assert.equal(reject(sql), ONLY_SILVER_SERVING, sql);
  });
});

describe("pemindai satu langkah", () => {
  test("`--`, `/*`, `#` di dalam string atau identifier tidak memakan sisa teks", () => {
    for (const [sql, err] of [
      ["SELECT '--', * FROM lake.`bronze_meta.dataset_catalog`", "Database 'lake' tidak diizinkan"],
      ["SELECT '/*', 1 FROM system.tables /* '*/", "Database 'system' tidak diizinkan"],
      ['SELECT "a--b" FROM lake.x', "Database 'lake' tidak diizinkan"],
      ["SELECT `--` FROM system.users", "Database 'system' tidak diizinkan"],
      ["SELECT '#', * FROM silver.a, lake.b", ONLY_SILVER_SERVING],
      // `#` adalah komentar baris ClickHouse: kutip di dalamnya tidak boleh membuka string
      ["SELECT 1 # '\n, * FROM lake.x -- '", "Database 'lake' tidak diizinkan"],
      // identifier dibaca sebagai nama polos, termasuk yang menempel tanpa spasi
      ["SELECT * FROM`lake`.`x`", "Database 'lake' tidak diizinkan"],
      ["SELECT * FROM silver.a WHERE x IN`system`.`t`", ONLY_SILVER_SERVING],
    ])
      assert.ok(reject(sql).startsWith(err), sql);
  });

  test("string, identifier, atau komentar tak tertutup ditolak", () => {
    for (const sql of [
      "SELECT 'tidak ditutup FROM silver.t",
      'SELECT "tidak ditutup FROM silver.t',
      "SELECT `tidak ditutup FROM silver.t",
      "SELECT 1 FROM silver.t /* tidak ditutup",
      "SELECT 'escape di akhir\\' FROM silver.t",
    ])
      assert.equal(reject(sql), "SQL tidak lengkap: string, identifier, atau komentar tidak ditutup", sql);
  });

  test("komentar bersarang dan heredoc ditolak", () => {
    assert.equal(reject("SELECT 1 /* a /* b */ FROM silver.t"), "Komentar blok bersarang tidak diizinkan");
    assert.equal(reject("SELECT $$'$$, * FROM lake.x -- '"), "Heredoc ($…$) tidak diizinkan");
  });

  test("SQL sah tetap diterima apa adanya", () => {
    for (const sql of [
      "SELECT * FROM `serving`.`mart_wisman`",
      'SELECT "tahun", `jumlah wisman` FROM "silver"."hotel_tpk"',
      "SELECT 'a;b' AS x, 'it''s' AS y, 'c\\'d' AS z FROM silver.t",
      "SELECT `nama``aneh` FROM silver.t # komentar akhir",
      "SELECT '$1' AS harga, '/* bukan komentar' FROM silver.t",
    ])
      assert.equal(accept(sql), `SELECT * FROM (\n${sql}\n) LIMIT 500`);
  });
});

describe("referensi database di posisi mana pun + fungsi pembaca lewat nama", () => {
  const DATABASES = new Set([
    "INFORMATION_SCHEMA", "bronze_x", "default", "information_schema", "lake", "serving", "silver", "system",
  ]);

  test("database lain di comma join, IN, dan subquery ditolak", () => {
    for (const [sql, db] of [
      ["SELECT * FROM serving.mart_wisman AS a, default.rahasia AS b", "default"],
      ["SELECT * FROM serving.mart_wisman WHERE x IN default.t", "default"],
      ["SELECT * FROM serving.mart_wisman WHERE x IN (SELECT y FROM bronze_x.t)", "bronze_x"],
      ["SELECT * FROM serving.mart_wisman AS a, bronze_x.t", "bronze_x"],
      ["SELECT * FROM serving.mart_wisman WHERE x IN `bronze_x`.`t`", "bronze_x"],
    ])
      assert.equal(reject(sql, 500, DATABASES), DB_ERR(db), sql);
  });

  test("INFORMATION_SCHEMA huruf besar", () => {
    assert.equal(
      reject("SELECT * FROM serving.mart_wisman WHERE x IN INFORMATION_SCHEMA.TABLES", 500, DATABASES),
      ONLY_SILVER_SERVING,
    );
  });

  test("daftar tetap berlaku tanpa SHOW DATABASES", () => {
    // `default` tidak di daftar (mis. disembunyikan), tetap ditolak
    reject("SELECT * FROM serving.mart_wisman AS a, Default.t", 500, new Set());
    accept("SELECT * FROM serving.mart_wisman AS a, bronze_x.t", new Set()); // tak dikenal = alias
  });

  test("alias.kolom tetap lolos", () => {
    for (const sql of [
      "SELECT a.tahun, b.jumlah FROM serving.mart_wisman AS a JOIN silver.hotel_tpk AS b ON a.tahun = b.tahun",
      "SELECT t.1, serving.mart_wisman.tahun FROM serving.mart_wisman",
      "SELECT round(1.5, 1), 'default.x' AS teks FROM silver.t",
    ])
      accept(sql, DATABASES);
  });

  test("dictGet*/dictHas/dictIsIn/joinGet* ditolak", () => {
    for (const sql of [
      "SELECT dictGet('default.kamus', 'a', 1)",
      "SELECT dictGetOrDefault('kamus', 'a', 1, 'x') FROM silver.t",
      "SELECT dictHas ('kamus', 1)",
      "SELECT dictIsIn('kamus', 1, 2)",
      "SELECT dictGetHierarchy('kamus', 1)",
      "SELECT joinGet('default.j', 'v', 1)",
      "SELECT joinGetOrNull('j', 'v', 1)",
    ])
      assert.equal(reject(sql), "Fungsi pembaca objek lewat nama (dictGet/dictHas/joinGet/…) tidak diizinkan", sql);
  });
});
