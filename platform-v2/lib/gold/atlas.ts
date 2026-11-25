import { q } from "@/lib/ch/client";
import { susunGci, type GciSumber } from "@/lib/gci";
import { susunDirektori, type KurasiRestoran, type OsmRestaurant } from "@/lib/restaurants";
import type { GolfCourse } from "@/lib/golf";
import type { SouvenirShop } from "@/lib/souvenir";
import type { SeniVenue } from "@/lib/spatial";
import { susunEvents, type GciEvent } from "@/lib/events";

/**
 * Pembaca Gold untuk halaman atlas (server-only).
 *
 * Menggantikan berkas statis `lib/gci*.ts`, `lib/restaurants*.ts`, `lib/golf.ts`,
 * `lib/souvenir.ts`, `lib/events.ts`, dan `lib/pariwisata/seni-venues.json`.
 * Bentuk baris yang dikembalikan sama dengan bentuk berkas lamanya, sehingga
 * fungsi penyusun (`susunGci`, `susunDirektori`, …) tidak berubah perilaku.
 */

const MART = "gold.mart_kuliner";

type Baris = Record<string, unknown>;

async function cakupan(nama: string, kolom: string): Promise<Baris[]> {
  return q<Baris>(
    `SELECT ${kolom} FROM ${MART} WHERE cakupan = {cakupan:String} ORDER BY urut`,
    { cakupan: nama },
  );
}

const angka = (v: unknown): number | undefined =>
  v === null || v === undefined || v === "" ? undefined : Number(v);

const teks = (v: unknown): string | undefined =>
  v === null || v === undefined || v === "" ? undefined : String(v);

export type DataGci = { restaurants: ReturnType<typeof susunGci>["items"]; curated: number };

export async function gciData(): Promise<DataGci> {
  const [kurasi, osm, rating, alamat, harga, resto] = await Promise.all([
    cakupan(
      "gci_kurasi",
      `id, name, cuisine, area, address, city, hotel, tier, rating,
       review_count AS "reviewCount", rating_source AS "ratingSource",
       place_id AS "placeId", price_level AS "priceLevel",
       price_source AS "priceSource", needs_verify AS "needsVerify"`,
    ),
    cakupan(
      "gci_osm",
      `id, name, cuisine, area, address, city, hotel, tier, lat, lng, osm_id AS "osmId"`,
    ),
    cakupan("gci_rating", `id, found, place_id AS "placeId", rating, review_count AS "reviewCount"`),
    cakupan("gci_alamat", `id, address`),
    cakupan("gci_harga", `id, price_level AS "priceLevel", source`),
    cakupan("gci_resto_hotel", `id, name`),
  ]);

  const sumber: GciSumber = {
    kurasi: kurasi.map((r) => ({
      id: String(r.id),
      name: String(r.name),
      cuisine: String(r.cuisine),
      area: String(r.area),
      address: teks(r.address) ?? null,
      city: String(r.city),
      hotel: teks(r.hotel) ?? null,
      tier: r.tier as GciSumber["kurasi"][number]["tier"],
      rating: angka(r.rating) ?? null,
      reviewCount: angka(r.reviewCount) ?? null,
      ratingSource: teks(r.ratingSource) ?? null,
      placeId: teks(r.placeId) ?? null,
      priceLevel: teks(r.priceLevel) ?? null,
      priceSource: teks(r.priceSource) ?? null,
      needsVerify: String(r.needsVerify ?? "").toLowerCase() === "true",
    })),
    osm: osm.map((r) => ({
      id: String(r.id),
      name: String(r.name),
      cuisine: String(r.cuisine),
      area: String(r.area),
      address: teks(r.address) ?? null,
      city: String(r.city),
      hotel: teks(r.hotel) ?? null,
      tier: r.tier as GciSumber["osm"][number]["tier"],
      lat: angka(r.lat) ?? null,
      lng: angka(r.lng) ?? null,
      osmId: teks(r.osmId) ?? null,
    })),
    rating: Object.fromEntries(
      rating.map((r) => [
        String(r.id),
        {
          found: String(r.found ?? "").toLowerCase() === "true",
          rating: angka(r.rating) ?? null,
          reviewCount: angka(r.reviewCount) ?? null,
          placeId: teks(r.placeId) ?? null,
        },
      ]),
    ),
    alamat: Object.fromEntries(alamat.map((r) => [String(r.id), { address: teks(r.address) ?? null }])),
    harga: Object.fromEntries(
      harga.map((r) => [String(r.id), { priceLevel: teks(r.priceLevel) ?? null, source: teks(r.source) ?? null }]),
    ),
    resto: Object.fromEntries(resto.map((r) => [String(r.id), { name: String(r.name) }])),
  };

  const hasil = susunGci(sumber);
  return { restaurants: hasil.items, curated: hasil.curated };
}

export async function direktoriData() {
  const [kurasi, osm] = await Promise.all([
    cakupan(
      "direktori_kurasi",
      `id, name, cuisine, category, area, city, address,
       price_range AS "priceRange", price_note AS "priceNote", rating,
       review_count AS "reviewCount", rating_source AS "ratingSource",
       highlights, description, sources, source, lat, lng`,
    ),
    cakupan(
      "direktori_osm",
      `id, name, cuisine, category, area, city, address, lat, lng,
       osm_id AS "osmId", phone, website`,
    ),
  ]);
  const kur: KurasiRestoran[] = kurasi.map((r) => ({
    id: String(r.id),
    name: String(r.name),
    cuisine: String(r.cuisine),
    category: String(r.category) as KurasiRestoran["category"],
    area: String(r.area),
    address: teks(r.address),
    priceRange: (teks(r.priceRange) ?? undefined) as KurasiRestoran["priceRange"],
    priceNote: teks(r.priceNote),
    rating: angka(r.rating),
    reviewCount: angka(r.reviewCount),
    ratingSource: teks(r.ratingSource) as KurasiRestoran["ratingSource"],
    highlights: JSON.parse(String(r.highlights ?? "[]")),
    description: teks(r.description),
    sources: JSON.parse(String(r.sources ?? "[]")),
    lat: angka(r.lat),
    lng: angka(r.lng),
  }));
  const osmRows: OsmRestaurant[] = osm.map((r) => ({
    id: String(r.id),
    name: String(r.name),
    cuisine: String(r.cuisine),
    category: String(r.category) as KurasiRestoran["category"],
    area: String(r.area),
    city: String(r.city),
    address: teks(r.address) ?? null,
    lat: angka(r.lat) ?? null,
    lng: angka(r.lng) ?? null,
    osmId: teks(r.osmId) ?? null,
    phone: teks(r.phone) ?? null,
    website: teks(r.website) ?? null,
  }));
  return susunDirektori(kur, osmRows);
}

export async function eventData(): Promise<GciEvent[]> {
  const rows = await q<Baris>(
    `SELECT id, nama AS name, kategori AS category, tanggal AS date, venue,
            penyelenggara AS organizer, jenis AS type, pengunjung AS visitors,
            catatan AS note, sumber AS source
     FROM gold.mart_event_mice WHERE cakupan = 'pertunjukan' ORDER BY urut`,
  );
  return susunEvents(
    rows.map((r) => ({
      id: String(r.id),
      organizer: String(r.organizer),
      name: String(r.name),
      date: String(r.date),
      venue: String(r.venue),
      type: String(r.type),
      visitors: String(r.visitors ?? ""),
      note: String(r.note ?? ""),
      category: r.category as GciEvent["category"],
      source: teks(r.source) ?? "",
    })),
  );
}

export async function golfData(): Promise<GolfCourse[]> {
  const rows = await q<Baris>(
    `SELECT detail FROM gold.mart_atlas_spasial WHERE cakupan = 'golf' ORDER BY urut`,
  );
  return rows.map((r) => {
    const d = JSON.parse(String(r.detail)) as Record<string, unknown>;
    return {
      ...(d as unknown as GolfCourse),
      lat: angka(d.lat) ?? 0,
      lng: angka(d.lng) ?? 0,
      holes: angka(d.holes),
      par: angka(d.par),
      established: angka(d.established),
      highlights: JSON.parse(String(d.highlights ?? "[]")),
      sources: JSON.parse(String(d.sources ?? "[]")),
    };
  });
}

export async function souvenirData(): Promise<SouvenirShop[]> {
  const rows = await q<Baris>(
    `SELECT detail FROM gold.mart_atlas_spasial WHERE cakupan = 'souvenir' ORDER BY urut`,
  );
  return rows.map((r) => {
    const d = JSON.parse(String(r.detail)) as Record<string, unknown>;
    return {
      ...(d as unknown as SouvenirShop),
      lat: angka(d.lat),
      lng: angka(d.lng),
      rating: angka(d.rating),
      reviews: angka(d.reviews),
    };
  });
}

export async function seniData(): Promise<SeniVenue[]> {
  const rows = await q<Baris>(
    `SELECT nama AS venue, kota AS wilayah, alamat AS address, lat, lon,
            events, artists, event_count AS "eventCount", gold
     FROM gold.mart_event_mice WHERE cakupan = 'seni_venue' ORDER BY urut`,
  );
  return rows.map((r) => ({
    venue: String(r.venue),
    wilayah: String(r.wilayah),
    address: String(r.address),
    lat: angka(r.lat),
    lon: angka(r.lon),
    events: JSON.parse(String(r.events ?? "[]")),
    artists: JSON.parse(String(r.artists ?? "[]")),
    eventCount: Number(r.eventCount ?? 0),
    gold: String(r.gold ?? "").toLowerCase() === "true",
  })) as unknown as SeniVenue[];
}

/** Titik statis `/spatial` (gci, direktori, golf, suvenir, seni) dari Gold. */
export async function titikAtlasData() {
  const [gci, restoran, golf, souvenir, seni] = await Promise.all([
    gciData(),
    direktoriData(),
    golfData(),
    souvenirData(),
    seniData(),
  ]);
  return { gci: gci.restaurants, restoran, golf, souvenir, seni };
}
