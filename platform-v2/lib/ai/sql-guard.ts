/**
 * Penjaga SQL buatan AI. Ini lapis pertama saja — lapis kedua adalah akun
 * ClickHouse `dispar_app` (profil `app_readonly`: readonly=1, 30 dtk, 100k baris),
 * yang juga menolak table function seperti url() di mode readonly.
 *
 * Aturan: satu statement SELECT/WITH, hanya database `silver` dan `serving`,
 * tanpa table function, tanpa SETTINGS/FORMAT, dan hasil selalu dibungkus LIMIT.
 * Aturannya sama dengan `penjaga_sql.py` di Data API.
 *
 * Teks dibaca sekali dari kiri ke kanan (`scan`), bukan dengan regex berurutan:
 * dulu `--` atau `/*` di DALAM string memakan kutip penutupnya sehingga
 * `SELECT '--', * FROM lake.x` lolos. String, identifier, atau komentar yang tidak
 * ditutup, komentar blok bersarang, dan heredoc `$…$` ditolak.
 *
 * Setiap referensi `db.nama` di posisi MANA PUN (bukan hanya sesudah FROM/JOIN:
 * comma join, `x IN db.t`, …) ditolak bila `db` adalah database ClickHouse selain
 * `silver`/`serving` (daftar dari `SHOW DATABASES`, diberikan pemanggil) atau ada di
 * `ALWAYS_DENIED`; fungsi yang membaca objek lewat nama string (dictGet*, dictHas,
 * dictIsIn, joinGet*) juga ditolak. `alias.kolom` tetap boleh selama alias bukan
 * nama database.
 */

const WRITE_WORDS =
  /\b(insert|alter|drop|delete|update|create|truncate|attach|detach|rename|grant|revoke|optimize|kill|exchange|undrop|backup|restore)\b/i;

const TABLE_FUNCS =
  /\b(url|urlcluster|s3|s3cluster|gcs|azureblobstorage\w*|hdfs\w*|file|filecluster|remote|remotesecure|cluster|clusterallreplicas|mysql|postgresql|sqlite|mongodb|redis|jdbc|odbc|executable|input|iceberg\w*|deltalake\w*|hudi\w*|merge|loop|viewifpermitted|fuzzjson|generaterandom|ytsaurus|arrowflight)\s*\(/i;

const NAME_READERS = /\b(dictget\w*|dicthas|dictisin|joinget\w*)\s*\(/i;

/** Tetap ditolak walau `SHOW DATABASES` tidak memuatnya (dibandingkan tanpa beda huruf besar/kecil). */
const ALWAYS_DENIED = new Set(["system", "information_schema", "lake", "default"]);
const ALLOWED = new Set(["silver", "serving"]);
/** `nama.nama` di mana pun; bagian tengah `a.b.c` tidak dihitung (didahului titik). */
const REFERENCE = /(?<![\w.])([A-Za-z_][A-Za-z0-9_]*)\s*\.\s*[A-Za-z0-9_]/g;

const UNCLOSED = "SQL tidak lengkap: string, identifier, atau komentar tidak ditutup";

class InvalidSql extends Error {}

/** Isi literal/identifier ber-kutip mulai `i` (sesudah kutip pembuka) → [isi, indeks sesudah penutup]. */
function closeQuote(sql: string, i: number, quote: string): [string, number] {
  let body = "";
  while (i < sql.length) {
    const c = sql[i];
    if (c === "\\" && i + 1 < sql.length) {
      body += sql[i + 1];
      i += 2;
    } else if (c === quote && sql[i + 1] === quote) {
      body += quote;
      i += 2;
    } else if (c === quote) {
      return [body, i + 1];
    } else {
      body += c;
      i += 1;
    }
  }
  throw new InvalidSql(UNCLOSED);
}

/**
 * Teks yang dibaca ClickHouse di luar string dan komentar, dibaca sekali dari kiri ke kanan.
 * String literal → `''`; identifier `"…"`/`` `…` `` → nama polos diapit spasi (supaya cek kata
 * kunci dan db bekerja pada nama sebenarnya); komentar (`--`, `#`, `/* *\/`) → spasi.
 */
function scan(sql: string): string {
  let out = "";
  let i = 0;
  while (i < sql.length) {
    const c = sql[i];
    const two = sql.slice(i, i + 2);
    if (c === "'") {
      i = closeQuote(sql, i + 1, "'")[1];
      out += "''";
    } else if (c === '"' || c === "`") {
      const [name, next] = closeQuote(sql, i + 1, c);
      i = next;
      out += ` ${name} `;
    } else if (two === "--" || c === "#") {
      const end = sql.indexOf("\n", i);
      i = end < 0 ? sql.length : end;
      out += " ";
    } else if (two === "/*") {
      const end = sql.indexOf("*/", i + 2);
      if (end < 0) throw new InvalidSql(UNCLOSED);
      // ClickHouse dan pemindai bisa berbeda soal komentar bersarang; tolak saja.
      if (sql.slice(i + 2, end).includes("/*")) throw new InvalidSql("Komentar blok bersarang tidak diizinkan");
      i = end + 2;
      out += " ";
    } else if (c === "$") {
      throw new InvalidSql("Heredoc ($…$) tidak diizinkan");
    } else {
      out += c;
      i += 1;
    }
  }
  return out;
}

export type GuardResult = { ok: true; sql: string } | { ok: false; error: string };

/** `databases`: nama database ClickHouse yang ada (hasil `SHOW DATABASES`); selain silver/serving ditolak. */
export function guardSql(raw: string, limit = 500, databases: ReadonlySet<string> = new Set()): GuardResult {
  const sql = String(raw ?? "").trim().replace(/;+\s*$/, "");
  if (!sql) return { ok: false, error: "SQL kosong" };
  let bare: string;
  try {
    bare = scan(sql);
  } catch (e) {
    if (e instanceof InvalidSql) return { ok: false, error: e.message };
    throw e;
  }
  if (bare.includes(";")) return { ok: false, error: "Hanya satu statement yang diizinkan" };
  if (!/^\s*\(?\s*(with|select)\b/i.test(bare)) return { ok: false, error: "Hanya SELECT/WITH yang diizinkan" };
  if (WRITE_WORDS.test(bare)) return { ok: false, error: "Query mengandung perintah tulis — ditolak" };
  if (/\bsettings\b/i.test(bare)) return { ok: false, error: "SETTINGS tidak diizinkan" };
  if (/\bformat\s+[a-z]/i.test(bare)) return { ok: false, error: "FORMAT tidak diizinkan" };
  if (TABLE_FUNCS.test(bare)) return { ok: false, error: "Table function (url/s3/remote/file/…) tidak diizinkan" };
  if (NAME_READERS.test(bare))
    return { ok: false, error: "Fungsi pembaca objek lewat nama (dictGet/dictHas/joinGet/…) tidak diizinkan" };
  // Setiap nama tabel berkualifikasi db.tabel harus di silver atau serving.
  for (const m of bare.matchAll(/\b(?:from|join)\s+[`"]?([a-z_][a-z0-9_]*)[`"]?\s*\.\s*[`"]?[a-z0-9_]/gi)) {
    const db = m[1].toLowerCase();
    if (db !== "silver" && db !== "serving")
      return { ok: false, error: `Database '${db}' tidak diizinkan — hanya silver.* dan serving.*` };
  }
  if (/\b(system|information_schema|lake)\s*\.\s*[`"a-z_]/i.test(bare))
    return { ok: false, error: "Hanya silver.* dan serving.* yang boleh dibaca" };
  for (const m of bare.matchAll(REFERENCE)) {
    const db = m[1];
    if (!ALLOWED.has(db) && (databases.has(db) || ALWAYS_DENIED.has(db.toLowerCase())))
      return { ok: false, error: `Database '${db}' tidak diizinkan — hanya silver.* dan serving.*` };
  }
  const cap = Math.max(1, Math.min(limit, 5000));
  return { ok: true, sql: `SELECT * FROM (\n${sql}\n) LIMIT ${cap}` };
}
