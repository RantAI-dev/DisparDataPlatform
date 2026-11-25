/**
 * GCI — Pendataan Restoran Kelas Atas Jakarta
 * ============================================
 * Dataset terpisah untuk Inventarisasi & Monitoring Data Capaian Kota Jakarta
 * berdasarkan Global City Index (GCI), indikator:
 * "Jumlah restoran kelas atas dan keberagaman kuliner internasional di Jakarta".
 *
 * Fokus permintaan: restoran di hotel bintang 3 & 4, serta restoran & cafe
 * kelas atas di seluruh Jakarta. Data restoran hotel bintang 5 sudah diperoleh
 * dari JHA (via bidang PA) — di sini ditandai tier "Hotel ★5" agar mudah
 * dipisahkan / dikecualikan supaya tidak dobel.
 *
 * Rating & jumlah ulasan = perkiraan per Juni 2026 dari agregator publik
 * (Wanderlog/TripAdvisor yang menarik data Google). Angka Google berubah tiap
 * hari — verifikasi cepat di Google Maps sebelum submit final.
 *
 * Berbeda dari direktori "Restoran Internasional" (lib/restaurants.ts) yang
 * bersifat katalog umum: dataset ini disusun khusus untuk format kolom Google
 * Sheet GCI dan diorganisir berdasarkan tier hotel.
 */


export type GciTier =
  | "Hotel ★5"
  | "Hotel ★4"
  | "Hotel ★3"
  | "Restoran"
  | "Cafe";

// Hotel ★5 sengaja TIDAK ditampilkan: sudah dari JHA, dan permintaan hanya
// restoran hotel bintang 3 & 4.
export const TIER_ORDER: GciTier[] = [
  "Hotel ★4",
  "Hotel ★3",
  "Restoran",
  "Cafe",
];

export type GciRestaurant = {
  id: string;
  /** Kolom "Nama" */
  name: string;
  /** Kolom "Jenis Cuisine" */
  cuisine: string;
  /** Kawasan + sub-wilayah (mis. "SCBD, Jakarta Selatan") — fallback bila
   *  alamat jalan tidak tersedia. */
  area: string;
  /** Kolom "Alamat" — alamat jalan dari OSM addr:* (kosong bila OSM tak punya). */
  address?: string;
  /** Sub-wilayah DKI (diturunkan dari area) */
  city: string;
  /** Hotel induk bila restoran berada di dalam hotel */
  hotel?: string;
  tier: GciTier;
  /** Kolom "Rating" (0–5). Kosong untuk entri massal OSM (diisi tim). */
  rating?: number;
  /** Kolom "Jumlah Ulasan" */
  reviewCount?: number;
  /** Kolom "Sumber Rating" */
  ratingSource?: "Google";
  /** "curated" = ada rating terkurasi · "osm" = massal dari OpenStreetMap */
  source: "curated" | "osm";
  lat?: number;
  lng?: number;
  /** Google Place ID (bila rating berhasil di-resolve) — untuk link Maps akurat & dedup. */
  placeId?: string;
  /** Tingkat harga ($–$$$$) dari `gold.mart_kuliner` (cakupan gci_harga). */
  priceLevel?: "$" | "$$" | "$$$" | "$$$$";
  /** Asal price level: Google Places, reuse lokal, atau perkiraan editorial. */
  priceSource?: "Google" | "local" | "editorial";
  /** true bila angka rating/ulasan masih perlu diverifikasi tim */
  needsVerify?: boolean;
};

export const CITY_ORDER = [
  "Jakarta Pusat",
  "Jakarta Selatan",
  "Jakarta Utara",
  "Jakarta Barat",
  "Jakarta Timur",
  "Kepulauan Seribu",
] as const;

/** Turunkan sub-wilayah DKI dari teks area. */
function deriveCity(area: string): string {
  const a = area.toLowerCase();
  if (a.includes("jakarta selatan")) return "Jakarta Selatan";
  if (a.includes("jakarta pusat")) return "Jakarta Pusat";
  if (a.includes("jakarta utara")) return "Jakarta Utara";
  if (a.includes("jakarta barat")) return "Jakarta Barat";
  if (a.includes("jakarta timur")) return "Jakarta Timur";
  const SELATAN = ["senopati", "kemang", "scbd", "kebayoran", "kuningan", "setiabudi", "gunawarman", "cilandak", "cipete", "tebet", "wijaya", "pondok indah", "senayan"];
  const PUSAT = ["thamrin", "menteng", "sudirman", "tanah abang", "plaza indonesia", "grand indonesia", "cikini", "gondangdia", "kemayoran"];
  const UTARA = ["kelapa gading", "pik", "pantai indah kapuk", "pluit", "ancol"];
  const BARAT = ["ketapang", "glodok", "puri", "kota tua", "grogol", "kembangan"];
  if (SELATAN.some((k) => a.includes(k))) return "Jakarta Selatan";
  if (PUSAT.some((k) => a.includes(k))) return "Jakarta Pusat";
  if (UTARA.some((k) => a.includes(k))) return "Jakarta Utara";
  if (BARAT.some((k) => a.includes(k))) return "Jakarta Barat";
  return "Jakarta Pusat";
}

/** Tautan Google Maps. Pakai place_id (paling akurat) bila ada, lalu koordinat,
 *  terakhir baru pencarian nama+area. */
export function gciMapsUrl(r: GciRestaurant): string {
  if (r.placeId) {
    const q = encodeURIComponent(`${r.name} ${r.area}`);
    return `https://www.google.com/maps/search/?api=1&query=${q}&query_place_id=${r.placeId}`;
  }
  if (r.lat !== undefined && r.lng !== undefined) {
    return `https://www.google.com/maps/search/?api=1&query=${r.lat},${r.lng}`;
  }
  const q = encodeURIComponent(`${r.name} ${r.area} Jakarta`);
  return `https://www.google.com/maps/search/?api=1&query=${q}`;
}

/** Isi kolom "Alamat": alamat jalan bila ada, jika tidak fallback ke kawasan. */
export function gciAddress(r: GciRestaurant): string {
  return r.address && r.address.trim() ? r.address : r.area;
}


/** Bentuk baris sumber yang dikirim pembaca Gold (server) ke `susunGci`. */
export type GciKurasi = {
  id: string;
  name: string;
  cuisine: string;
  area: string;
  address?: string | null;
  city: string;
  hotel?: string | null;
  tier: GciTier;
  rating?: number | null;
  reviewCount?: number | null;
  ratingSource?: string | null;
  placeId?: string | null;
  priceLevel?: string | null;
  priceSource?: string | null;
  needsVerify?: boolean;
};

export type GciOsm = {
  id: string;
  name: string;
  cuisine: string;
  area: string;
  address?: string | null;
  city: string;
  hotel?: string | null;
  tier: GciTier;
  lat?: number | null;
  lng?: number | null;
  osmId?: string | null;
};

export type GciSumber = {
  kurasi: GciKurasi[];
  osm: GciOsm[];
  rating: Record<string, { found: boolean; rating?: number | null; reviewCount?: number | null; placeId?: string | null }>;
  alamat: Record<string, { address?: string | null }>;
  harga: Record<string, { priceLevel?: string | null; source?: string | null }>;
  resto: Record<string, { name: string }>;
};

/** Nama yang dinormalisasi untuk dedup curated vs OSM. */
function nameKey(s: string): string {
  return s
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9]+/g, "");
}

/** Jarak meter kasar antar dua titik (cukup untuk dedup jarak-dekat). */
function metersBetween(a: GciRestaurant, b: GciRestaurant): number {
  if (a.lat == null || a.lng == null || b.lat == null || b.lng == null) return Infinity;
  const dx = (a.lat - b.lat) * 111000;
  const dy = (a.lng - b.lng) * 111000 * Math.cos((a.lat * Math.PI) / 180);
  return Math.hypot(dx, dy);
}

/**
 * Dedup berbasis bukti, bukan cleansing kasar:
 *  1. place_id Google sama → tempat fisik yang sama. Simpan SATU: utamakan
 *     entri kurasi, lalu nama paling deskriptif (terpanjang).
 *  2. Tanpa place_id → dedup hanya bila nama (ternormalisasi) sama DAN jaraknya
 *     ≤60 m. Chain dengan nama sama di lokasi berbeda TIDAK digabung.
 */
function dedupe(list: GciRestaurant[]): GciRestaurant[] {
  const ranked = [...list].sort((a, b) => {
    const ca = a.source === "curated" ? 0 : 1;
    const cb = b.source === "curated" ? 0 : 1;
    if (ca !== cb) return ca - cb;
    return b.name.length - a.name.length;
  });
  const seenPid = new Set<string>();
  const kept: GciRestaurant[] = [];
  for (const r of ranked) {
    if (r.placeId) {
      if (seenPid.has(r.placeId)) continue;
      seenPid.add(r.placeId);
      kept.push(r);
      continue;
    }
    const k = nameKey(r.name);
    const dup = kept.find((o) => !o.placeId && nameKey(o.name) === k && metersBetween(o, r) <= 60);
    if (dup) continue;
    kept.push(r);
  }
  // Urutan tampil: per tier, lalu yang ber-rating dulu, lalu ulasan terbanyak.
  const tierRank: Record<GciTier, number> = {
    "Hotel ★5": 0,
    "Hotel ★4": 1,
    "Hotel ★3": 2,
    Restoran: 3,
    Cafe: 4,
  };
  kept.sort(
    (a, b) =>
      tierRank[a.tier] - tierRank[b.tier] ||
      (a.rating === undefined ? 1 : 0) - (b.rating === undefined ? 1 : 0) ||
      (b.reviewCount ?? 0) - (a.reviewCount ?? 0) ||
      a.name.localeCompare(b.name)
  );
  return kept;
}

/**
 * Gabungkan baris `gold.mart_kuliner` (6 cakupan GCI) menjadi `GCI_RESTAURANTS`.
 * Logikanya sama dengan versi statis; sumber barisnya yang berpindah ke Gold.
 */
export function susunGci(sumber: GciSumber): { items: GciRestaurant[]; curated: number } {
  const curated: GciRestaurant[] = sumber.kurasi.map((s) => {
    const rt = s.rating == null ? sumber.rating[s.id] : undefined;
    const found = rt?.found ?? false;
    const harga = sumber.harga[s.id];
    return {
      ...s,
      address: s.address ?? undefined,
      hotel: s.hotel ?? undefined,
      rating: s.rating ?? (found ? rt?.rating ?? undefined : undefined),
      reviewCount: s.reviewCount ?? (found ? rt?.reviewCount ?? undefined : undefined),
      ratingSource: s.rating !== undefined && s.rating !== null ? "Google" : found ? "Google" : undefined,
      placeId: found ? rt?.placeId ?? undefined : undefined,
      priceLevel: (harga?.priceLevel ?? undefined) as GciRestaurant["priceLevel"],
      priceSource: (harga?.source ?? undefined) as GciRestaurant["priceSource"],
      source: "curated",
      city: s.city,
      needsVerify: s.needsVerify ?? false,
    };
  });

  const curatedKeys = new Set(curated.map((r) => nameKey(r.name)));
  const curatedHotelKeys = new Set(
    curated.filter((r) => r.hotel).map((r) => nameKey(r.hotel!.replace(/\s*\(★\d\)\s*$/, "")))
  );

  const osmAddrByPid = new Map<string, string>();
  const osmAddrByName = new Map<string, string>();
  for (const o of sumber.osm) {
    if (!o.address) continue;
    const pid = sumber.rating[o.id]?.placeId;
    if (pid && !osmAddrByPid.has(pid)) osmAddrByPid.set(pid, o.address);
    const k = nameKey(o.name);
    const prev = osmAddrByName.get(k);
    if (!prev || o.address.length > prev.length) osmAddrByName.set(k, o.address);
  }
  for (const r of curated) {
    const google = sumber.alamat[r.id]?.address ?? undefined;
    const byPid = r.placeId ? osmAddrByPid.get(r.placeId) : undefined;
    const byName = osmAddrByName.get(nameKey(r.name));
    const byHotel = r.hotel
      ? osmAddrByName.get(nameKey(r.hotel.replace(/\s*\(★\d\)\s*$/, "")))
      : undefined;
    r.address = google ?? byPid ?? byName ?? byHotel ?? undefined;
  }

  const osm: GciRestaurant[] = sumber.osm
    .filter((o) => {
      if (curatedKeys.has(nameKey(o.name))) return false;
      if (o.tier.startsWith("Hotel") && curatedHotelKeys.has(nameKey(o.name))) return false;
      return true;
    })
    .map((o) => {
      const rt = sumber.rating[o.id];
      const resto = sumber.resto[o.id]?.name;
      const al = sumber.alamat[o.id]?.address;
      const hr = sumber.harga[o.id];
      return {
        id: o.id,
        name: resto ?? o.name,
        cuisine: o.cuisine,
        area: o.area,
        address: al ?? (o.address || undefined),
        city: o.city,
        hotel: resto ? o.hotel ?? o.name : o.hotel ?? undefined,
        tier: o.tier,
        source: "osm" as const,
        lat: o.lat ?? undefined,
        lng: o.lng ?? undefined,
        rating: rt?.found ? rt.rating ?? undefined : undefined,
        reviewCount: rt?.found ? rt.reviewCount ?? undefined : undefined,
        ratingSource: rt?.found ? ("Google" as const) : undefined,
        placeId: rt?.found ? rt.placeId ?? undefined : undefined,
        priceLevel: (hr?.priceLevel ?? undefined) as GciRestaurant["priceLevel"],
        priceSource: (hr?.source ?? undefined) as GciRestaurant["priceSource"],
      };
    });

  return { items: dedupe([...curated, ...osm]), curated: curated.length };
}

export function gciStats(items: GciRestaurant[]) {
  const byTier = (t: GciTier) => items.filter((r) => r.tier === t).length;
  return {
    total: items.length,
    hotel: items.filter((r) => r.tier.startsWith("Hotel")).length,
    rated: items.filter((r) => r.rating !== undefined).length,
    cafe: byTier("Cafe"),
    restoran: byTier("Restoran"),
  };
}
