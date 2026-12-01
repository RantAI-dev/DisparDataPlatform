/**
 * Golden v2 untuk fitur AI Data API (plan Jakpar AI A1, A3, A4): menjalankan kode v2 asli
 * (`platform-v2/lib/ai/{data-map,sql-guard,agent}.ts`) terhadap ClickHouse palsu yang menjawab dari
 * `lake.json` (logika sama dengan `tests/palsu_ai.py`), lalu menulis `tests/golden/ai.v2.json`.
 *
 * Jalankan dari platform-v2/ (alias `@/` dari tsconfig-nya):
 *   ./node_modules/.bin/tsx ../lakehouse/data-api/tests/fixtures/ai/golden_v2.ts
 *
 * Tidak menyentuh jaringan selain server palsu di 127.0.0.1.
 */
import fs from "node:fs";
import http from "node:http";
import path from "node:path";

type Baris = Record<string, unknown>;
type Tabel = { kolom?: [string, string][]; baris?: Baris[]; ulang?: number; rusak?: boolean };
type Lake = { katalog: Record<string, Baris[] | null>; tabel: Record<string, Record<string, Tabel>> };

const DIR = __dirname;
const LAKE: Lake = JSON.parse(fs.readFileSync(path.join(DIR, "lake.json"), "utf8"));
const KELUAR = path.resolve(DIR, "../../golden/ai.v2.json");

const teksCh = (v: unknown) => String(v);
const barisTabel = (t: Tabel) => Array.from({ length: t.ulang ?? 1 }, () => t.baris ?? []).flat();

function statistik(s: string, rows: Baris[]): Baris {
  const nilai = (c: string) => rows.map((r) => r[c]).filter((v) => v !== null && v !== undefined);
  const out: Baris = { __n: String(rows.length) };
  for (const [, fn, c, alias] of s.matchAll(/toString\((min|max)\(`([^`]+)`\)\) AS (\w+)/g)) {
    const v = nilai(c) as (string | number)[];
    out[alias] = v.length ? teksCh(v.reduce((a, b) => ((fn === "min" ? b < a : b > a) ? b : a))) : null;
  }
  for (const [, c, alias] of s.matchAll(/uniq\(`([^`]+)`\) AS (\w+)/g)) out[alias] = String(new Set(nilai(c)).size);
  for (const [, n, c, alias] of s.matchAll(/groupUniqArray\((\d+)\)\(`([^`]+)`\)\)\) AS (\w+)/g)) {
    out[alias] = [...new Set(nilai(c).map(teksCh))].sort().slice(0, Number(n)).map((x) => x.slice(0, 48));
  }
  return out;
}

function jawab(sqlMentah: string): { status: number; body: string } {
  const s = sqlMentah.replace(/\s*FORMAT JSONEachRow\s*$/, "").split(/\s+/).join(" ").trim();
  const baris = (rows: Baris[]) => ({ status: 200, body: rows.map((r) => JSON.stringify(r) + "\n").join("") });
  const galat = (m: string) => ({ status: 404, body: m });
  let m: RegExpMatchArray | null;
  if ((m = s.match(/^SHOW TABLES FROM (silver|serving)$/))) return baris(Object.keys(LAKE.tabel[m[1]]).map((name) => ({ name })));
  if ((m = s.match(/FROM lake\.`(\w+)\.dataset_catalog`$/))) {
    const isi = LAKE.katalog[m[1]];
    if (!isi) return galat("Code: 60. DB::Exception: katalog tidak ada");
    return baris(isi.map((r) => Object.fromEntries(["table_name", "title", "description", "tier"].map((c) => [c, r[c] || ""]))));
  }
  if ((m = s.match(/^DESCRIBE TABLE (silver|serving)\.`([^`]+)`$/))) {
    const t = LAKE.tabel[m[1]][m[2]];
    if (t.rusak) return galat("Code: 60. DB::Exception: Table silver.rusak does not exist. (UNKNOWN_TABLE)");
    return baris((t.kolom ?? []).map(([name, type]) => ({ name, type, default_type: "", comment: "" })));
  }
  if ((m = s.match(/FROM (silver|serving)\.`([^`]+)`$/)) && s.startsWith("SELECT count() AS __n"))
    return baris([statistik(s, barisTabel(LAKE.tabel[m[1]][m[2]]))]);
  return galat(`SQL tak dikenal: ${s.slice(0, 200)}`);
}

const KASUS_PENJAGA: { sql: string; limit?: number; diperketat?: boolean }[] = [
  { sql: "SELECT tahun, sum(jumlah) FROM serving.mart_wisman GROUP BY tahun;;  " },
  { sql: "select 1", limit: 1000 },
  { sql: "select 1", limit: 0 },
  { sql: "select 1", limit: 99999 },
  { sql: "WITH t AS (SELECT 1 AS a) SELECT a FROM t" },
  { sql: "(SELECT * FROM silver.hotel_tpk)" },
  { sql: "select * from silver.`hotel_tpk` join serving.mart_wisman using (tahun)" },
  { sql: "SELECT 'drop table x; format JSON' AS teks FROM silver.t" },
  { sql: "SELECT updated_at, settings_json FROM silver.t" },
  { sql: "  ;; " },
  { sql: "SELECT 1; SELECT 2" },
  { sql: "SELECT 1 -- ;\n; DROP TABLE silver.t" },
  { sql: "SELECT 1 /* ; */ ; SELECT 2" },
  { sql: "SELECT 1 /* ; */ FROM silver.t" },
  { sql: "SHOW TABLES" },
  { sql: "/* x */ drop" },
  { sql: "SELECT * FROM silver.t WHERE 1 AND drop" },
  { sql: "SELECT * FROM silver.t WHERE x = 'insert; drop'" },
  { sql: "SELECT * FROM silver.t WHERE x = 'it''s; url(' " },
  { sql: "SELECT * FROM silver.t WHERE x = 'a\\'; system.tables'" },
  { sql: "SELECT 1 SETTINGS max_threads = 1" },
  { sql: "SELECT 1\nformat\tJSON" },
  { sql: "SELECT * FROM url ('http://x')" },
  { sql: "SELECT * FROM s3\n('x')" },
  { sql: "SELECT * FROM icebergS3('x')" },
  { sql: "SELECT * FROM `lake`.`bronze_sdi.x`" },
  { sql: 'SELECT * FROM "system".tables' },
  { sql: "SELECT * FROM silver.t JOIN default . x USING (a)" },
  { sql: "SELECT * FROM silver.a, lake.b" },
  { sql: "SELECT (SELECT 1) AS a, information_schema . tables" },
  { sql: "SELECT * FROM silver.a, `lake`.`b`", diperketat: true },
  { sql: 'SELECT * FROM silver.a, "lake"."b"', diperketat: true },
  { sql: "SELECT * FROM silver.a WHERE x IN `system`.`tables`", diperketat: true },
  { sql: "SELECT '--', * FROM lake.`bronze_meta.dataset_catalog`", diperketat: true },
  { sql: "SELECT '/*', 1 FROM system.tables /* '*/", diperketat: true },
  { sql: 'SELECT "a--b" FROM lake.x', diperketat: true },
  { sql: "SELECT `--` FROM system.users", diperketat: true },
];

const KASUS_ANGKA: { jawaban: string; pool: number[]; pertanyaan: string }[] = [
  { jawaban: "Total wisman 2025 adalah **1.950** orang.", pool: [1950], pertanyaan: "berapa wisman 2025?" },
  { jawaban: "Total 1.950 orang, naik 12,5% dari 1.733.", pool: [1950, 0.125], pertanyaan: "x" },
  { jawaban: "Sekitar 2,3 juta wisman dan 4 rb event.", pool: [2_310_000, 3_990], pertanyaan: "x" },
  { jawaban: "Angka 2.500 dan 3,141 serta 10,000.5 di `kode 9999` dan ```\n12345\n```", pool: [2500], pertanyaan: "x" },
  { jawaban: "Pada 2024 ada 31 hari dan 45 kamar; 45 juga ditanyakan.", pool: [], pertanyaan: "kamar 45" },
  { jawaban: "Nilainya 99.9% dan 0,5 serta 1,2 miliar.", pool: [0.999, 0.5, 1_200_000_000], pertanyaan: "x" },
  { jawaban: "a1234 b,5678 7.000, 8.000. 12.345,67 1,234,567.8", pool: [], pertanyaan: "x" },
  { jawaban: Array.from({ length: 15 }, (_, i) => `${100 + i}`).join(" "), pool: [], pertanyaan: "x" },
];

const CARI: { query: string; k?: number }[] = [
  { query: "hotel bintang tingkat hunian" },
  { query: "wisman per negara 2025", k: 6 },
  { query: "Event" },
  { query: "TIONGKOK jepang", k: 5 },
  { query: "data jumlah total" },
  { query: "" },
  { query: "kolom_31" },
];
const TEMUKAN = ["serving.mart_wisman", "`silver`.`hotel_tpk`", "MART_WISMAN", "silver.mart_wisman", " Event_2025 ", "tidak_ada"];

async function main() {
  const server = http.createServer((req, res) => {
    let isi = "";
    req.on("data", (c) => (isi += c));
    req.on("end", () => {
      const sql = isi || new URL(req.url ?? "/", "http://x").searchParams.get("query") || "";
      const r = jawab(sql);
      res.writeHead(r.status, { "Content-Type": "text/plain; charset=utf-8" });
      res.end(r.body);
    });
  });
  await new Promise<void>((ok) => server.listen(0, "127.0.0.1", ok));
  const port = (server.address() as { port: number }).port;
  process.env.CH_URL = `http://127.0.0.1:${port}`;
  process.env.CH_USER = "palsu";
  process.env.CH_PASSWORD = "palsu";

  const dm = await import("../../../../../platform-v2/lib/ai/data-map");
  const { guardSql } = await import("../../../../../platform-v2/lib/ai/sql-guard");
  const { unverifiedNumbers } = await import("../../../../../platform-v2/lib/ai/agent");

  const peta = await dm.getDataMap();
  const golden = {
    _catatan: "Dibangkitkan oleh tests/fixtures/ai/golden_v2.ts dari kode v2; jangan diedit tangan.",
    peta: { tables: peta.tables },
    bagian_katalog: dm.catalogSection(peta),
    detail: Object.fromEntries(peta.tables.map((t) => [t.fq, dm.detailBlock(t)])),
    ringkas: Object.fromEntries(peta.tables.map((t) => [t.fq, dm.compactLine(t)])),
    cari: CARI.map((c) => ({ ...c, hasil: dm.searchTables(peta, c.query, c.k).map((t) => t.fq) })),
    temukan: TEMUKAN.map((ref) => ({ ref, hasil: dm.findTable(peta, ref)?.fq ?? null })),
    penjaga: KASUS_PENJAGA.map((k) => ({ ...k, limit: k.limit ?? 500, hasil: guardSql(k.sql, k.limit) })),
    angka: KASUS_ANGKA.map((k) => ({ ...k, hasil: unverifiedNumbers(k.jawaban, new Set(k.pool), k.pertanyaan) })),
  };
  fs.writeFileSync(KELUAR, JSON.stringify(golden, null, 2) + "\n");
  server.close();
  console.log(`ditulis ${KELUAR}`);
  process.exit(0);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
