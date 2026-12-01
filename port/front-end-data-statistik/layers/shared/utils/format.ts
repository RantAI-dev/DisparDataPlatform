/**
 * Format dan parser angka gaya Indonesia (inventaris A §4.5), disatukan dari lib/agg.ts,
 * components/dashboard/Kit.tsx, dan lib/gmti.ts platform-v2. Nama `idNum` di React dipakai untuk
 * dua hal berbeda; di sini parsernya bernama `parseIdNum`.
 */

export type Row = Record<string, unknown>;
export type Point = { label: string; value: number };

/** 1234567 → "1.234.567", 51.85 → "51,85" (formatter semua chart; `idNum` lib/gmti.ts). */
export const idfmt = (v: number) => v.toLocaleString("id-ID");

/** Kolom pengenal yang tampil apa adanya di tabel dataset (lib/format-sel.ts v2). */
const KOLOM_PENGENAL = /(^|_)(nib|kbli|kode|telepon|telp|hp|kontak|nik|npwp|id)(_|$)/i;

/**
 * Sel tabel dataset (SdiTable dan /sdi/[slug]): kosong → "—"; deret digit > 4 diberi pemisah
 * ribuan id-ID, kecuali pengenal: nilai berawalan 0 (telepon, kode ber-nol depan) dan kolom
 * pengenal (NIB, telepon, kode, KBLI, NIK, NPWP). Tanpa ini NIB "0222010232817" tampil
 * "222.010.232.817".
 */
export function fmtSel(key: string, v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  const s = String(v);
  if (/^\d{5,}$/.test(s) && !s.startsWith("0") && !KOLOM_PENGENAL.test(key)) return Number(s).toLocaleString("id-ID");
  return s;
}

/** Angka dengan d desimal tetap (Kit.tsx). */
export const idNum = (v: number, d = 0) => v.toLocaleString("id-ID", { maximumFractionDigits: d, minimumFractionDigits: d });

/**
 * Parse angka Indonesia. Angka JS dikembalikan apa adanya; string memakai konvensi Indonesia
 * (titik ribuan, koma desimal) bila bentuknya jelas, selain itu titik dianggap desimal:
 * "1.234.567"->1234567, "1.000"->1000, "1.234,5"->1234.5, "51,85"->51.85,
 * "1,234,567"->1234567, "12.5"->12.5, "Rp 3.645.837"->3645837.
 * Menyimpang dari K-10: lib/agg.ts lama salah membaca titik ribuan (diperbaiki bersamaan di v2).
 */
export function parseIdNum(v: unknown): number | null {
  if (typeof v === "number") return Number.isFinite(v) ? v : null;
  let s = String(v ?? "").trim();
  if (!s) return null;
  s = s.replace(/[^\d.,-]/g, "");
  if (/^-?[1-9]\d{0,2}(\.\d{3})+(,\d+)?$/.test(s)) s = s.replace(/\./g, "").replace(",", ".");
  else if (/^-?\d+,\d+$/.test(s)) s = s.replace(",", ".");
  else s = s.replace(/,/g, "");
  const n = Number(s);
  return Number.isFinite(n) ? n : null;
}

export const BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"];

/** Format label periode: "201801" -> "Jan 2018"; "2024" tetap "2024". */
export function fmtPeriode(s: string): string {
  const m = /^(\d{4})(\d{2})$/.exec(String(s ?? ""));
  if (m) {
    const mo = Number(m[2]);
    if (mo >= 1 && mo <= 12) return `${BULAN[mo - 1]} ${m[1]}`;
  }
  return String(s ?? "");
}

/** Jumlahkan `valueKey` per `groupKey`. */
export function groupSum(rows: Row[], groupKey: string, valueKey: string): Point[] {
  const m = new Map<string, number>();
  for (const r of rows) {
    const k = String(r[groupKey] ?? "—");
    m.set(k, (m.get(k) ?? 0) + (parseIdNum(r[valueKey]) ?? 0));
  }
  return [...m].map(([label, value]) => ({ label, value }));
}

/** Hitung jumlah baris per `groupKey` (untuk registry/event: tiap baris = 1 record). */
export function groupCount(rows: Row[], groupKey: string): Point[] {
  const m = new Map<string, number>();
  for (const r of rows) {
    const k = String(r[groupKey] ?? "—");
    m.set(k, (m.get(k) ?? 0) + 1);
  }
  return [...m].map(([label, value]) => ({ label, value }));
}

/** Series per periode (sum nilai, atau count baris bila valueKey tak diberi). */
export function byPeriod(rows: Row[], periodKey: string, valueKey?: string): Point[] {
  const agg = valueKey ? groupSum(rows, periodKey, valueKey) : groupCount(rows, periodKey);
  return agg.sort((a, b) => a.label.localeCompare(b.label));
}

export function topN(arr: Point[], n = 10): Point[] {
  return [...arr].sort((a, b) => b.value - a.value).slice(0, n);
}

export function total(arr: Point[]): number {
  return arr.reduce((s, x) => s + x.value, 0);
}

/** Nilai kolom `sumber` yang berupa label teks (bukan tautan) → ditampilkan sebagai tag sumber. */
export const labelSumber = (key: string, v: unknown) => key === "sumber" && !!v && !/^https?:\/\//i.test(String(v));
