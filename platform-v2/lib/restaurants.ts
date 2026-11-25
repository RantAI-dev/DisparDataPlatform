/**
 * Curated directory of Jakarta restaurants/bars serving international cuisine
 * or beverages. Ratings + review counts were extracted from public aggregator
 * pages (Wanderlog, TripAdvisor, NOW! Jakarta, What's New Indonesia, Chope).
 * Google review counts are preferred where both are reported, since they
 * carry the larger sample size. Every record carries source URLs so the
 * listing can be re-verified.
 *
 * Permanently-closed venues from the source lists have been omitted.
 */

export type Restaurant = {
  id: string;
  name: string;
  cuisine: string;
  category: "Food" | "Beverage" | "Food & Beverage";
  area: string;
  city: string;               // DKI Jakarta sub-region or Greater-Jakarta city
  address?: string;
  priceRange?: "$" | "$$" | "$$$" | "$$$$";
  priceNote?: string;
  rating?: number;            // 0–5
  reviewCount?: number;       // total reviews
  ratingSource?: "Google" | "TripAdvisor";
  highlights: string[];
  description?: string;
  sources: { label: string; url: string }[];
  // OSM-source fields — populated for entries imported from OpenStreetMap.
  source: "curated" | "osm";
  lat?: number;
  lng?: number;
  osmId?: string;
  phone?: string;
  website?: string;
};

/** The six administrative units of DKI Jakarta — the only cities we surface. */
export const CITY_ORDER = [
  "Central Jakarta",
  "South Jakarta",
  "North Jakarta",
  "West Jakarta",
  "East Jakarta",
  "Kepulauan Seribu",
] as const;

const DKI_CITIES: ReadonlySet<string> = new Set<string>([
  ...CITY_ORDER,
  // "Jakarta (Other)" is the curated fallback when sub-region can't be
  // determined from area text (typically "Multiple branches" entries).
  // Treat as DKI-presumed — they're always Jakarta-only chains.
  "Jakarta (Other)",
]);

/** Best-effort DKI-Jakarta sub-region from a curated area string. */
function deriveCityFromArea(area: string): string {
  const a = area.toLowerCase();
  if (a.includes("kepulauan seribu") || a.includes("thousand islands")) return "Kepulauan Seribu";
  if (a.includes("south jakarta") || a.includes("jakarta selatan")) return "South Jakarta";
  if (a.includes("central jakarta") || a.includes("jakarta pusat")) return "Central Jakarta";
  if (a.includes("north jakarta") || a.includes("jakarta utara")) return "North Jakarta";
  if (a.includes("west jakarta") || a.includes("jakarta barat")) return "West Jakarta";
  if (a.includes("east jakarta") || a.includes("jakarta timur")) return "East Jakarta";
  if (a.includes("tangerang")) return "Tangerang";
  if (a.includes("bekasi")) return "Bekasi";
  if (a.includes("depok")) return "Depok";
  if (a.includes("bogor")) return "Bogor";
  // Curated entries often use neighbourhood-only labels — guess by district name.
  const SOUTH = ["senopati", "kemang", "scbd", "kebayoran", "mega kuningan", "casablanca", "setiabudi", "gunawarman", "kuningan", "panglima polim", "tebet", "cilandak", "bintaro", "pondok indah"];
  const CENTRAL = ["thamrin", "menteng", "senayan", "sudirman", "tanah abang", "plaza indonesia", "kemayoran", "matraman", "gondangdia"];
  const NORTH = ["kelapa gading", "pluit", "pik", "penjaringan", "pantai indah kapuk", "ancol"];
  const WEST = ["grogol", "petamburan", "glodok", "kembangan", "puri", "taman sari"];
  const EAST = ["jatinegara", "kramat jati", "condet"];
  if (SOUTH.some((k) => a.includes(k))) return "South Jakarta";
  if (CENTRAL.some((k) => a.includes(k))) return "Central Jakarta";
  if (NORTH.some((k) => a.includes(k))) return "North Jakarta";
  if (WEST.some((k) => a.includes(k))) return "West Jakarta";
  if (EAST.some((k) => a.includes(k))) return "East Jakarta";
  return "Jakarta (Other)";
}

export type OsmRestaurant = {
  id: string;
  name: string;
  cuisine: string;
  category: string;
  area: string;
  city: string;
  address?: string | null;
  lat?: number | null;
  lng?: number | null;
  osmId?: string | null;
  phone?: string | null;
  website?: string | null;
};

/** Baris kurasi `gold.mart_kuliner` (cakupan direktori_kurasi). */
export type KurasiRestoran = Omit<Restaurant, "source" | "city">;

const OSM_SRC = {
  label: "OpenStreetMap — © OSM contributors",
  url: "https://www.openstreetmap.org/copyright",
};

function normName(s: string): string {
  return s
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9]+/g, "");
}

function osmToRestaurant(o: OsmRestaurant): Restaurant {
  return {
    id: o.id,
    name: o.name,
    cuisine: o.cuisine,
    category: o.category as Restaurant["category"],
    area: o.area,
    city: o.city,
    address: o.address ?? undefined,
    highlights: [],
    sources: [{ ...OSM_SRC, url: `https://www.openstreetmap.org/${o.osmId}` }],
    source: "osm",
    lat: o.lat ?? undefined,
    lng: o.lng ?? undefined,
    osmId: o.osmId ?? undefined,
    phone: o.phone ?? undefined,
    website: o.website ?? undefined,
  };
}

/** Wraps a curated entry with derived `city` and the `source` discriminator. */
function curatedToRestaurant(r: KurasiRestoran): Restaurant {
  return { ...r, city: deriveCityFromArea(r.area), source: "curated" };
}

// Dedup fingerprint: name + city. This drops OSM duplicates of curated
// venues in the same district while preserving distinct chain branches.
function fingerprint(name: string, city: string): string {
  return `${normName(name)}|${city.toLowerCase()}`;
}

/**
 * Susun `RESTAURANTS` dari baris `gold.mart_kuliner` (direktori_kurasi +
 * direktori_osm). Logika filter/dedup tidak berubah, hanya sumber barisnya.
 */
export function susunDirektori(kurasi: KurasiRestoran[], osm: OsmRestaurant[]): Restaurant[] {
  const curatedFingerprints = new Set(
    kurasi.map((c) => fingerprint(c.name, deriveCityFromArea(c.area)))
  );
  const allOsm = osm.filter((o) => !curatedFingerprints.has(fingerprint(o.name, o.city)));
  return [
    ...kurasi.map(curatedToRestaurant).filter((r) => DKI_CITIES.has(r.city)),
    ...allOsm.map(osmToRestaurant).filter((r) => DKI_CITIES.has(r.city)),
  ];
}

export function googleMapsUrl(r: Restaurant): string {
  if (r.lat != null && r.lng != null) {
    return `https://www.google.com/maps/search/?api=1&query=${r.lat},${r.lng}`;
  }
  const q = [r.name, r.address ?? r.area, "Jakarta"].filter(Boolean).join(", ");
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(q)}`;
}

export function mapsEmbedUrl(r: Restaurant): string {
  if (r.lat != null && r.lng != null) {
    return `https://www.google.com/maps?q=${r.lat},${r.lng}&hl=en&z=17&output=embed`;
  }
  const q = [r.name, r.address ?? r.area, "Jakarta"].filter(Boolean).join(", ");
  return `https://www.google.com/maps?q=${encodeURIComponent(q)}&hl=en&z=16&output=embed`;
}
