import { q } from "./client";
import { buildClauses, FilterError, kindOf, type ColKind, type Facet, type RowQuery } from "./query-filter";

/**
 * Primitif data lakehouse — pengganti tabel Postgres lama (dataset/datasetSync/
 * datasetColumn/record). Bentuk kembalian identik dengan drizzle lama.
 *
 * Dua sumber metadata di-UNION:
 *   bronze_meta.*      — dataset primer SDI (tier=primer)
 *   bronze_meta_sec.*  — dataset sekunder olahan (tier=sekunder)
 *
 * BARIS diambil dari lapisan SILVER SDI (`silver_sdi.<table_name>`) — view
 * bertipe 1:1 hasil `generate_silver.py` — bukan Bronze mentah. Database
 * `silver.*` lama masih ditulis selama transisi, tetapi explorer sudah pindah:
 * hanya `silver_sdi` yang berisi seluruh 182 dataset SDI dengan kolom `id`.
 *
 * Kolom `id` SDI ADA di `silver_sdi` (dipakai penelusuran), tetapi disembunyikan
 * di sini agar bentuk respons explorer tetap sama seperti sebelum Fase 3.
 */

const META = "lake.`bronze_meta.dataset_catalog`";
const META_SEC = "lake.`bronze_meta_sec.dataset_catalog`";
const SYNC = "lake.`bronze_meta.dataset_sync`";
const SYNC_SEC = "lake.`bronze_meta_sec.dataset_sync`";
const COL = "lake.`bronze_meta.dataset_column`";
const COL_SEC = "lake.`bronze_meta_sec.dataset_column`";

/** Database rumah view SDI auto-typed (Fase 3). `silver.*` = transisi. */
const SILVER = "silver_sdi";

export type CatalogRow = {
  slug: string; title: string; description: string; tags: string[];
  views: number; updated_at: string | null; tier: string; table_name: string;
};

/** Katalog SEMUA dataset (primer + sekunder). */
export async function catalog(): Promise<CatalogRow[]> {
  const rows = await q<{
    slug: string; title: string; description: string; tags: string;
    views: string; updated_at: string; tier: string; table_name: string;
  }>(
    `SELECT slug, title, description, tags, toString(views) AS views, updated_at, tier, table_name FROM ${META}
     UNION ALL
     SELECT slug, title, description, tags, toString(views) AS views, updated_at, tier, table_name FROM ${META_SEC}`,
  );
  return rows.map((r) => ({
    slug: r.slug, title: r.title, description: r.description,
    tags: safeJsonArray(r.tags), views: Number(r.views) || 0,
    updated_at: r.updated_at || null, tier: r.tier, table_name: r.table_name,
  }));
}

export type SyncRow = {
  slug: string; title: string; description: string; sumberData: string[];
  frekuensi: string | null; satuan: string | null; klasifikasi: string | null;
  kontak: string | null; author: string | null; total: number; table_name: string;
};

/** Metadata satu dataset (cari di primer, lalu sekunder). */
export async function sync(slug: string): Promise<SyncRow | null> {
  const rows = await q<Record<string, string>>(
    `SELECT slug, title, description, sumber_data, frekuensi, satuan, klasifikasi,
            kontak, author, toString(total) AS total, table_name FROM ${SYNC} WHERE slug={slug:String}
     UNION ALL
     SELECT slug, title, description, sumber_data, frekuensi, satuan, klasifikasi,
            kontak, author, toString(total) AS total, table_name FROM ${SYNC_SEC} WHERE slug={slug:String}
     LIMIT 1`,
    { slug },
  );
  const r = rows[0];
  if (!r) return null;
  return {
    slug: r.slug, title: r.title, description: r.description,
    sumberData: safeJsonArray(r.sumber_data),
    frekuensi: r.frekuensi || null, satuan: r.satuan || null,
    klasifikasi: r.klasifikasi || null, kontak: r.kontak || null,
    author: r.author || null, total: Number(r.total) || 0, table_name: r.table_name,
  };
}

/** Map slug→total untuk SEMUA dataset (readiness). */
export async function syncTotals(): Promise<Map<string, number>> {
  const rows = await q<{ slug: string; total: string }>(
    `SELECT slug, toString(total) AS total FROM ${SYNC}
     UNION ALL SELECT slug, toString(total) AS total FROM ${SYNC_SEC}`,
  );
  return new Map(rows.map((r) => [r.slug, Number(r.total) || 0]));
}

export type ColumnDef = { key: string; description: string | null; type: string | null; ordinal: number };

/** Definisi kolom satu dataset (primer lalu sekunder). */
export async function columns(slug: string): Promise<ColumnDef[]> {
  const rows = await q<{ key_asli: string; deskripsi: string; tipe: string; ord: string }>(
    `SELECT key_asli, deskripsi, tipe, toString(ord) AS ord FROM ${COL} WHERE slug={slug:String}
     UNION ALL
     SELECT key_asli, deskripsi, tipe, toString(ord) AS ord FROM ${COL_SEC} WHERE slug={slug:String}
     ORDER BY ord`,
    { slug },
  );
  return rows.map((r) => ({
    key: r.key_asli, description: r.deskripsi || null,
    type: r.tipe || null, ordinal: Number(r.ord) || 0,
  }));
}

/**
 * Kolom yang ditampilkan/di-export untuk satu dataset: definisi kolom SDI +
 * kolom Silver yang tidak terdaftar di metadata SDI. SDI tidak pernah
 * mendaftarkan `periode_data` sebagai kolom (ia ditempel ke tiap baris), jadi
 * tanpa ini periode hilang dari tabel, grafik, dan export. `periode_data`
 * ditaruh paling depan; kolom tambahan lain di belakang. Kolom metadata yang tidak
 * ada di Silver (mis. `id` yang sengaja dibuang generator Silver) tidak ditampilkan,
 * karena isinya pasti kosong.
 */
export async function displayColumns(slug: string): Promise<ColumnDef[]> {
  // `columns()` mengurutkan `ord` sebagai teks (0, 1, 10, 2, …). Urutan itu sengaja
  // tidak diubah di sana karena readiness.ts memilih "kolom pertama yang cocok" darinya;
  // tabel memakai urutan angka.
  const cols = (await columns(slug)).sort((a, b) => a.ordinal - b.ordinal);
  if (!cols.length) return cols;
  const table = await tableFor(slug);
  if (!table || !(await silverAda()).has(table)) return cols;
  const schema = await schemaFor(table);
  const known = new Set(cols.map((c) => c.key));
  const extra = [...schema.keys()]
    .filter((k) => !known.has(k))
    .map((k): ColumnDef => ({ key: k, description: null, type: null, ordinal: 0 }));
  const lead = extra.filter((c) => c.key === "periode_data");
  const rest = extra.filter((c) => c.key !== "periode_data");
  return [...lead, ...cols.filter((c) => schema.has(c.key)), ...rest];
}

/**
 * Rentang `periode_data` satu dataset dari Silver: {min, max} sebagai string
 * ("2025-01-01" untuk kolom Date, "2018" untuk kolom tahun). null bila tidak ada.
 */
export async function periode(slug: string): Promise<{ min: string; max: string } | null> {
  const table = await tableFor(slug);
  if (!table || !(await silverAda()).has(table)) return null;
  if (!(await schemaFor(table)).has("periode_data")) return null;
  const rows = await q<{ lo: string | null; hi: string | null }>(
    `SELECT toString(min(periode_data)) AS lo, toString(max(periode_data)) AS hi
     FROM ${SILVER}.\`${table}\` WHERE periode_data IS NOT NULL`,
  );
  const r = rows[0];
  if (!r?.lo || !r?.hi) return null;
  return { min: r.lo, max: r.hi };
}

/** Peta slug→Set(kunci) beberapa dataset (primer + sekunder). */
export async function columnKeys(slugs: string[]): Promise<Map<string, Set<string>>> {
  const map = new Map<string, Set<string>>();
  if (!slugs.length) return map;
  const rows = await q<{ slug: string; key_asli: string }>(
    `SELECT slug, key_asli FROM ${COL} WHERE slug IN {slugs:Array(String)}
     UNION ALL SELECT slug, key_asli FROM ${COL_SEC} WHERE slug IN {slugs:Array(String)}`,
    { slugs },
  );
  for (const c of rows) {
    let set = map.get(c.slug);
    if (!set) map.set(c.slug, (set = new Set()));
    set.add(c.key_asli);
  }
  return map;
}

/** Peta slug→tier (primer + sekunder). */
export async function tiers(slugs: string[]): Promise<Map<string, string>> {
  const map = new Map<string, string>();
  if (!slugs.length) return map;
  const rows = await q<{ slug: string; tier: string }>(
    `SELECT slug, tier FROM ${META} WHERE slug IN {slugs:Array(String)}
     UNION ALL SELECT slug, tier FROM ${META_SEC} WHERE slug IN {slugs:Array(String)}`,
    { slugs },
  );
  for (const r of rows) map.set(r.slug, r.tier);
  return map;
}

/** table_name (nama tabel Silver/Bronze) untuk sebuah slug. */
async function tableFor(slug: string): Promise<string | null> {
  const rows = await q<{ table_name: string }>(
    `SELECT table_name FROM ${META} WHERE slug={slug:String}
     UNION ALL SELECT table_name FROM ${META_SEC} WHERE slug={slug:String} LIMIT 1`,
    { slug },
  );
  return rows[0]?.table_name ?? null;
}

/** Tabel Silver yang tersedia (baris ditampilkan dari sini = processed). */
let _silverCache: Set<string> | null = null;
async function silverAda(): Promise<Set<string>> {
  if (_silverCache) return _silverCache;
  const rows = await q<{ name: string }>(`SHOW TABLES FROM ${SILVER}`);
  _silverCache = new Set(rows.map((r) => r.name));
  return _silverCache;
}

/* ── Medallion (Bronze / Silver SDI / Silver Core / Gold) ────────────────── */

export type Medallion = "bronze" | "silver" | "gold";
export type MedallionInfo = {
  level: Medallion;
  /** Nama tabel di lake (Bronze/Silver). */
  table: string;
  /** Mart penyaji yang memakai dataset ini (hanya untuk level "gold"). */
  mart?: string;
};

/**
 * Satu baris `gold.mart_katalog_medallion` — katalog medallion yang dibangun
 * pipeline (aset Dagster `gold_katalog`), bukan dihitung aplikasi.
 *
 * Dulu lapisan tiap dataset ditebak di sini dari `GOLD_SOURCES` hardcode +
 * `SHOW TABLES FROM serving`. Kini seluruh lineage (Bronze → Silver → Gold),
 * domain, kualitas, dan karantina datang dari satu mart; app cukup `SELECT`.
 */
export type KatalogRow = {
  layer: "bronze" | "silver_sdi" | "silver_core" | "gold";
  namespace: string;
  nama_tabel: string;
  judul: string;
  domain: string;
  domain_dasar: string;
  jumlah_baris: number | null;
  terakhir_update: string | null;
  quality_pass: number;
  quality_warn: number;
  quality_fail: number;
  jumlah_karantina: number;
  upstream_tables: string[];
  downstream_marts: string[];
  dipakai_di_halaman: string[];
};

const KATALOG = "gold.mart_katalog_medallion";
const KATALOG_TTL_MS = 10 * 60 * 1000;

/**
 * Isi katalog medallion (cache 10 menit). Cache kosong tidak pernah disimpan,
 * supaya kegagalan sementara tidak membuat explorer kosong selama TTL.
 */
let _katalogCache: { at: number; rows: KatalogRow[] } | null = null;
export async function katalogMedallion(): Promise<KatalogRow[]> {
  if (_katalogCache && Date.now() - _katalogCache.at < KATALOG_TTL_MS) return _katalogCache.rows;
  const rows = await q<Record<string, unknown>>(
    `SELECT layer, namespace, nama_tabel, judul, domain, domain_dasar,
            toString(jumlah_baris) AS jumlah_baris,
            toString(terakhir_update) AS terakhir_update,
            toString(quality_pass) AS quality_pass, toString(quality_warn) AS quality_warn,
            toString(quality_fail) AS quality_fail, toString(jumlah_karantina) AS jumlah_karantina,
            upstream_tables, downstream_marts, dipakai_di_halaman
     FROM ${KATALOG}`,
  );
  const hasil = rows.map((r): KatalogRow => ({
    layer: r.layer as KatalogRow["layer"],
    namespace: String(r.namespace ?? ""),
    nama_tabel: String(r.nama_tabel ?? ""),
    judul: String(r.judul ?? ""),
    domain: String(r.domain ?? ""),
    domain_dasar: String(r.domain_dasar ?? ""),
    jumlah_baris: r.jumlah_baris ? Number(r.jumlah_baris) : null,
    terakhir_update: r.terakhir_update ? String(r.terakhir_update) : null,
    quality_pass: Number(r.quality_pass ?? 0),
    quality_warn: Number(r.quality_warn ?? 0),
    quality_fail: Number(r.quality_fail ?? 0),
    jumlah_karantina: Number(r.jumlah_karantina ?? 0),
    upstream_tables: daftarTeks(r.upstream_tables),
    downstream_marts: daftarTeks(r.downstream_marts),
    dipakai_di_halaman: daftarTeks(r.dipakai_di_halaman),
  }));
  if (hasil.length) _katalogCache = { at: Date.now(), rows: hasil };
  return hasil;
}

/** Array(String) dari ClickHouse bisa datang sebagai array atau teks JSON. */
function daftarTeks(v: unknown): string[] {
  if (Array.isArray(v)) return v.map(String);
  if (typeof v === "string" && v) return safeJsonArray(v);
  return [];
}

/** Baris katalog dikelompokkan per nama tabel (satu nama bisa ada di 2 lapis). */
async function katalogPerTabel(): Promise<Map<string, KatalogRow[]>> {
  const map = new Map<string, KatalogRow[]>();
  for (const r of await katalogMedallion()) {
    let list = map.get(r.nama_tabel);
    if (!list) map.set(r.nama_tabel, (list = []));
    list.push(r);
  }
  return map;
}

/** Lapisan tertinggi yang dicapai satu tabel (dari katalog pipeline). */
function infoMedallion(table: string, rows: KatalogRow[]): MedallionInfo {
  const sdi = rows.find((r) => r.layer === "silver_sdi");
  const core = rows.find((r) => r.layer === "silver_core");
  const bronze = rows.find((r) => r.layer === "bronze");
  // `downstream_marts` sudah dihitung pipeline (langsung atau lewat satu view).
  const mart = [sdi, core, bronze].flatMap((r) => r?.downstream_marts ?? [])[0];
  if (mart) return { level: "gold", table, mart };
  if (sdi || core) return { level: "silver", table };
  return { level: "bronze", table };
}

/**
 * Peta slug → lapisan medallion tertinggi yang sudah dicapai dataset:
 *   bronze — baru tersalin apa adanya ke lake (belum punya model bertipe),
 *   silver — sudah punya model bersih & bertipe (inilah yang ditampilkan),
 *   gold   — sudah dipakai mart penyaji dashboard.
 */
export async function medallion(): Promise<Map<string, MedallionInfo>> {
  const [rows, kat] = await Promise.all([catalog(), katalogPerTabel()]);
  const map = new Map<string, MedallionInfo>();
  for (const r of rows) {
    const table = r.table_name;
    if (!table) continue;
    map.set(r.slug, infoMedallion(table, kat.get(table) ?? []));
  }
  return map;
}

/**
 * Medallion untuk dataset lokal (halaman Atlas) yang datanya juga ada di lake
 * sebagai berkas Bronze. Kunci = id dataset sekunder pada lib/secondary.ts.
 * Dataset yang belum masuk lake sengaja tidak dipetakan (tidak diberi label).
 */
export const ATLAS_TABLES: Record<string, string> = {
  "sec-gci-resto": "atlas_restoran",
  "sec-events": "atlas_pertunjukan",
};

/** Medallion untuk tabel berkas Atlas (di luar katalog SDI). */
export async function medallionForTables(
  tables: string[],
): Promise<Map<string, MedallionInfo>> {
  const kat = await katalogPerTabel();
  const map = new Map<string, MedallionInfo>();
  for (const table of tables) map.set(table, infoMedallion(table, kat.get(table) ?? []));
  return map;
}

/** Hitungan kumulatif untuk UI Medallion Explorer. */
export type KatalogRingkas = {
  lapis: { layer: string; jumlah: number; baris: number }[];
  domain: { domain: string; jumlah: number }[];
  kualitas: { layer: string; pass: number; warn: number; fail: number; karantina: number }[];
};

export async function katalogRingkas(): Promise<KatalogRingkas> {
  const rows = await katalogMedallion();
  const lapis = new Map<string, { jumlah: number; baris: number }>();
  const domain = new Map<string, number>();
  const kualitas = new Map<string, { pass: number; warn: number; fail: number; karantina: number }>();
  for (const r of rows) {
    const l = lapis.get(r.layer) ?? { jumlah: 0, baris: 0 };
    lapis.set(r.layer, { jumlah: l.jumlah + 1, baris: l.baris + (r.jumlah_baris ?? 0) });
    domain.set(r.domain, (domain.get(r.domain) ?? 0) + 1);
    const q = kualitas.get(r.layer) ?? { pass: 0, warn: 0, fail: 0, karantina: 0 };
    kualitas.set(r.layer, {
      pass: q.pass + r.quality_pass,
      warn: q.warn + r.quality_warn,
      fail: q.fail + r.quality_fail,
      karantina: q.karantina + r.jumlah_karantina,
    });
  }
  const urutan = ["bronze", "silver_sdi", "silver_core", "gold"];
  return {
    lapis: urutan.filter((x) => lapis.has(x)).map((x) => ({ layer: x, ...lapis.get(x)! })),
    domain: [...domain].map(([d, n]) => ({ domain: d, jumlah: n })).sort((a, b) => a.domain.localeCompare(b.domain, "id")),
    kualitas: urutan.filter((x) => kualitas.has(x)).map((x) => ({ layer: x, ...kualitas.get(x)! })),
  };
}

/** Kolom audit lakehouse — disembunyikan dari tampilan. */
const AUDIT = new Set(["_ingested_at", "_source_url", "_batch_id", "_row_hash", "_tenant"]);
/**
 * Kolom yang ADA di `silver_sdi` tetapi tidak boleh muncul di respons explorer.
 * `id` sengaja dipertahankan di view (jejak baris sumber) namun dibuang di sini
 * supaya bentuk respons sama dengan masa `silver.*` (yang tidak punya `id`).
 */
const DISEMBUNYIKAN = new Set(["id"]);

/** Daftar kolom eksplisit (urutan tabel) untuk SELECT — bukan `SELECT *`. */
function proyeksi(schema: Map<string, string>): string {
  const kolom = [...schema.keys()].map((k) => `\`${k}\``);
  return kolom.length ? kolom.join(", ") : "*";
}
function stripAudit(r: Record<string, unknown>): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const k of Object.keys(r)) if (!AUDIT.has(k)) out[k] = r[k];
  return out;
}

/** Seluruh baris dataset dari SILVER (processed). */
export async function rowsForRaw(slug: string): Promise<Record<string, unknown>[]> {
  const table = await tableFor(slug);
  if (!table || !(await silverAda()).has(table)) return [];
  const schema = await schemaFor(table);
  const rows = await q<Record<string, unknown>>(`SELECT ${proyeksi(schema)} FROM ${SILVER}.\`${table}\``);
  return rows.map(stripAudit);
}

export const rowsFor = rowsForRaw;

/**
 * Skema tabel Silver: nama kolom → tipe ClickHouse, tanpa kolom audit.
 * Di-cache 5 menit supaya filter tidak memanggil DESCRIBE di setiap request,
 * tetapi perubahan skema dari pipeline tetap terbaca.
 */
const SCHEMA_TTL_MS = 5 * 60 * 1000;
const _schemaCache = new Map<string, { at: number; schema: Map<string, string> }>();
async function schemaFor(table: string): Promise<Map<string, string>> {
  const hit = _schemaCache.get(table);
  if (hit && Date.now() - hit.at < SCHEMA_TTL_MS) return hit.schema;
  const rows = await q<{ name: string; type: string }>(`DESCRIBE TABLE ${SILVER}.\`${table}\``);
  const schema = new Map(
    rows.filter((r) => !AUDIT.has(r.name) && !DISEMBUNYIKAN.has(r.name)).map((r) => [r.name, r.type]),
  );
  _schemaCache.set(table, { at: Date.now(), schema });
  return schema;
}

/** Tabel Silver + skema sebuah slug, atau null bila belum ada di Silver. */
async function silverTable(slug: string): Promise<{ ref: string; schema: Map<string, string> } | null> {
  const table = await tableFor(slug);
  if (!table || !(await silverAda()).has(table)) return null;
  return { ref: `${SILVER}.\`${table}\``, schema: await schemaFor(table) };
}

/** Baris dataset dipaginasi dengan pencarian, filter, dan sort, dari SILVER (processed). */
export async function rowsPage(
  slug: string, offset: number, limit: number, rq: RowQuery,
): Promise<{ rows: Record<string, unknown>[]; count: number }> {
  const t = await silverTable(slug);
  if (!t) return { rows: [], count: 0 };
  const { where, orderBy, params } = buildClauses(rq, t.schema);
  const [rows, cnt] = await Promise.all([
    q<Record<string, unknown>>(
      `SELECT ${proyeksi(t.schema)} FROM ${t.ref} ${where} ${orderBy} LIMIT {limit:UInt32} OFFSET {offset:UInt32}`,
      { ...params, limit, offset },
    ),
    q<{ c: string }>(`SELECT toString(count()) AS c FROM ${t.ref} ${where}`, params),
  ]);
  return { rows: rows.map(stripAudit), count: Number(cnt[0]?.c ?? 0) };
}

/** Seluruh baris yang cocok dengan pencarian/filter/sort (untuk unduhan). */
export async function rowsFiltered(slug: string, rq: RowQuery): Promise<Record<string, unknown>[]> {
  const t = await silverTable(slug);
  if (!t) return [];
  const { where, orderBy, params } = buildClauses(rq, t.schema);
  const rows = await q<Record<string, unknown>>(
    `SELECT ${proyeksi(t.schema)} FROM ${t.ref} ${where} ${orderBy}`, params,
  );
  return rows.map(stripAudit);
}

export const FACET_MAX_VALUES = 50;

/**
 * Pilihan filter per kolom, dihitung atas SELURUH dataset (bukan hasil filter)
 * supaya pilihan tidak hilang saat filter lain aktif.
 */
export async function facets(slug: string): Promise<Facet[]> {
  const t = await silverTable(slug);
  if (!t) return [];
  const cols = [...t.schema].map(([key, type]) => ({ key, kind: kindOf(type) as ColKind }));
  const ranged = cols.filter((c) => c.kind === "angka" || c.kind === "tanggal");
  const texts = cols.filter((c) => c.kind === "teks");

  const stats = new Map<string, string>();
  const exprs = [
    ...ranged.flatMap((c, i) => [`toString(min(\`${c.key}\`)) AS mn${i}`, `toString(max(\`${c.key}\`)) AS mx${i}`]),
    // uniqUpTo cukup menjawab "≤ batas atau tidak" tanpa menghitung semua nilai unik.
    ...texts.map((c, i) => `toString(uniqUpTo(${FACET_MAX_VALUES + 1})(\`${c.key}\`)) AS u${i}`),
  ];
  if (exprs.length) {
    const [row] = await q<Record<string, string>>(`SELECT ${exprs.join(", ")} FROM ${t.ref}`);
    for (const [k, v] of Object.entries(row ?? {})) stats.set(k, v);
  }

  // Nilai semua kolom kategori (≤ FACET_MAX_VALUES unik) dalam satu query.
  const small = texts.filter((_, i) => Number(stats.get(`u${i}`)) <= FACET_MAX_VALUES);
  const valuesOf = new Map<string, { v: string; n: number }[]>(small.map((c) => [c.key, []]));
  if (small.length) {
    const rows = await q<{ k: string; v: string; n: string }>(
      small.map((c, i) =>
        `SELECT {k${i}:String} AS k, toString(\`${c.key}\`) AS v, toString(count()) AS n FROM ${t.ref}
         WHERE \`${c.key}\` IS NOT NULL AND toString(\`${c.key}\`) != '' GROUP BY v`,
      ).join(" UNION ALL "),
      Object.fromEntries(small.map((c, i) => [`k${i}`, c.key])),
    );
    for (const r of rows) valuesOf.get(r.k)!.push({ v: r.v, n: Number(r.n) });
    for (const list of valuesOf.values()) list.sort((a, b) => b.n - a.n || a.v.localeCompare(b.v, "id"));
  }

  return cols.map((c): Facet => {
    const ri = ranged.indexOf(c);
    if (ri >= 0) return { key: c.key, kind: c.kind as "angka" | "tanggal", min: stats.get(`mn${ri}`), max: stats.get(`mx${ri}`) };
    const values = valuesOf.get(c.key);
    return values ? { key: c.key, kind: "kategori", values } : { key: c.key, kind: "none" };
  });
}

export type Agg = "sum" | "avg" | "count" | "max" | "min";
/** Batas kelompok yang dikembalikan; grafik sendiri memotong ke 30 teratas. */
const AGG_MAX_GROUPS = 1000;

/**
 * Agregasi untuk grafik atas SELURUH baris yang cocok dengan pencarian/filter.
 * Label kosong → "—"; nilai y teks diubah ke angka (koma → titik) seperti di klien.
 */
export async function aggregate(
  slug: string, rq: RowQuery, x: string, y: string, agg: Agg,
): Promise<{ name: string; value: number }[]> {
  const t = await silverTable(slug);
  if (!t) return [];
  if (!t.schema.has(x) || (agg !== "count" && !t.schema.has(y))) throw new FilterError("Kolom grafik tidak dikenal");
  const { where, params } = buildClauses({ ...rq, sort: null }, t.schema);
  const label = `if(trim(ifNull(toString(\`${x}\`), '')) = '', '—', trim(toString(\`${x}\`)))`;
  const num = `toFloat64OrNull(replaceAll(replaceAll(toString(\`${y}\`), ' ', ''), ',', '.'))`;
  const value = agg === "count" ? "count()" : `${agg}(${num})`;
  const having = agg === "count" ? "" : `HAVING count(${num}) > 0`;
  const rows = await q<{ name: string; value: string }>(
    `SELECT ${label} AS name, toString(${value}) AS value FROM ${t.ref} ${where}
     GROUP BY name ${having} ORDER BY ${value} DESC LIMIT ${AGG_MAX_GROUPS}`,
    params,
  );
  return rows.map((r) => ({ name: r.name, value: Number(r.value) }));
}

function safeJsonArray(s: string): string[] {
  if (!s) return [];
  try {
    const v = JSON.parse(s);
    return Array.isArray(v) ? v.map(String) : [];
  } catch {
    return [];
  }
}
