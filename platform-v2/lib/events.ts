/**
 * GCI — Pertunjukan Musik & Acara Budaya Besar Jakarta 2025–2026
 * ==============================================================
 * Dataset untuk Global City Index (GCI), indikator: "Jumlah pertunjukan musik
 * internasional dan acara budaya besar lainnya di Jakarta dalam setahun".
 * Cakupan: DKI Jakarta, tahun 2025 & 2026. Data 2026 dikumpulkan via riset web
 * (subagent) per Juni 2026; sebagian masih terjadwal/akan datang.
 *
 * Format kolom seragam:
 *  - date     : satu hari "YYYY-MM-DD", atau rentang "YYYY-MM-DD s/d YYYY-MM-DD"
 *               (beberapa hanya diketahui bulannya, mis. "Mei 2025").
 *  - visitors : ANGKA saja ("" bila tak ada sumber). Konteksnya di `note`.
 *  - note     : keterangan tambahan (kapasitas/perkiraan/target/total/2 hari/dst).
 *
 * "Jumlah Pengunjung" tidak pernah dikarang. Daftar = dasar, perlu spot-check tim.
 */

export type EventCategory =
  | "Konser Musik"
  | "Festival Musik"
  | "Seni Tari"
  | "Teater / Musikal"
  | "Orkestra / Klasik"
  | "Seni Tradisional"
  | "Seni Rupa"
  | "Film"
  | "Budaya"
  | "Budaya Pop"
  | "Fashion"
  | "Fan Meeting";

export const EVENT_CATEGORIES: EventCategory[] = [
  "Konser Musik",
  "Festival Musik",
  "Seni Tari",
  "Teater / Musikal",
  "Orkestra / Klasik",
  "Seni Tradisional",
  "Seni Rupa",
  "Film",
  "Budaya",
  "Budaya Pop",
  "Fashion",
  "Fan Meeting",
];

export type GciEvent = {
  id: string;
  /** Nama Penyelenggara / Organizer */
  organizer: string;
  /** Nama Pertunjukan / Name of Performance */
  name: string;
  /** Tanggal Pertunjukan — satu hari atau rentang (A s/d B) */
  date: string;
  /** Tempat Pertunjukan / Place of Performance — selalu DKI Jakarta */
  venue: string;
  /** Jenis Pertunjukan / Type of Performance */
  type: string;
  /** Jumlah Pengunjung — ANGKA saja ("" bila tak ada) */
  visitors: string;
  /** Keterangan — konteks angka/tanggal (kapasitas, perkiraan, total, dst) */
  note: string;
  /** Kategori kasar untuk filter web (bukan kolom deliverable) */
  category: EventCategory;
  /** Sumber — URL bukti verifikasi */
  source: string;
};

const BULAN: Record<string, number> = {
  januari: 1, februari: 2, maret: 3, april: 4, mei: 5, juni: 6,
  juli: 7, agustus: 8, september: 9, oktober: 10, november: 11, desember: 12,
};

/** Kunci urut kronologis dari string tanggal (best-effort). */
export function eventDateSort(date: string): number {
  const iso = date.match(/(\d{4})-(\d{2})-(\d{2})/);
  if (iso) return Number(iso[1] + iso[2] + iso[3]);
  const m = date.toLowerCase().match(/([a-z]+)\s+(\d{4})/);
  if (m && BULAN[m[1]]) return Number(`${m[2]}${String(BULAN[m[1]]).padStart(2, "0")}00`);
  const y = date.match(/(\d{4})/);
  if (y) return Number(`${y[1]}0000`);
  return 99999999;
}

/** Event dengan angka pengunjung yang masih perkiraan/kapasitas (perlu verifikasi). */
export function eventNeedsVerify(e: GciEvent): boolean {
  return /perkiraan|kapasitas|target|estimasi|terjual/i.test(e.note);
}

/** Susun `GCI_EVENTS` (urut kronologis) dari baris `gold.mart_event_mice`. */
export function susunEvents(rows: GciEvent[]): GciEvent[] {
  return [...rows].sort((a, b) => eventDateSort(a.date) - eventDateSort(b.date));
}

export function eventStats(events: GciEvent[], year?: string) {
  const base = year
    ? events.filter((e) => (e.date.match(/(20\d{2})/)?.[1] ?? "") === year)
    : events;
  return {
    total: base.length,
    musik: base.filter(
      (e) => e.category === "Konser Musik" || e.category === "Festival Musik"
    ).length,
    konser: base.filter((e) => e.category === "Konser Musik").length,
    festival: base.filter((e) => e.category === "Festival Musik").length,
    budaya: base.filter(
      (e) => e.category !== "Konser Musik" && e.category !== "Festival Musik"
    ).length,
    withVisitors: base.filter((e) => e.visitors && !eventNeedsVerify(e)).length,
  };
}
