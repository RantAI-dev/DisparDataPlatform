/**
 * Toko suvenir, oleh-oleh & kerajinan Jakarta yang terdaftar di TripAdvisor.
 *
 * Sumber: crawl TripAdvisor geo g294229 (Jakarta), kategori Shopping (c26),
 * subkategori Gift & Specialty Shops + Antique Stores + Flea & Street Markets.
 * Alamat, koordinat, telepon, rating & jumlah ulasan diambil dari JSON-LD
 * halaman detail TripAdvisor; `relevance`, `product`, kota/kecamatan, status
 * dan validasi koordinat diverifikasi lewat penelusuran sumber terbuka
 * (Google Maps, situs/IG toko, artikel berita).
 *
 * CATATAN PENTING: TripAdvisor memasukkan banyak usaha yang BUKAN toko suvenir
 * ke kategori "Gift & Specialty Shops" (money changer, service HP, toko
 * elektronik, toko sepeda). Field `relevance` memisahkannya — pakai
 * `souvenirShops()` untuk hanya mengambil yang relevan (baris Gold).
 *
 * Dibangun otomatis oleh scripts/build-souvenir.ts dari
 * data-souvenir-GCI-jakarta.tsv — jangan diedit manual.
 */

export type SouvenirShop = {
  id: string;
  name: string;
  /** Subkategori Shopping TripAdvisor. */
  category: string;
  /** Ya = toko suvenir sungguhan; Sebagian = sebagian menjual suvenir; Tidak = bukan. */
  relevance: string;
  product?: string;
  address?: string;
  city?: string;
  district?: string;
  lat?: number;
  lng?: number;
  coordSource?: string;
  phone?: string;
  rating?: number;
  reviews?: number;
  status?: string;
  note?: string;
  url?: string;
};

/** Hanya toko yang benar-benar menjual suvenir/oleh-oleh (Ya + Sebagian). */
export function souvenirShops(shops: SouvenirShop[]): SouvenirShop[] {
  return shops.filter((s) => s.relevance === "Ya" || s.relevance === "Sebagian");
}

export function souvenirMapsUrl(s: SouvenirShop): string {
  if (s.lat != null && s.lng != null) {
    return `https://www.google.com/maps/search/?api=1&query=${s.lat},${s.lng}`;
  }
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(
    `${s.name} ${s.address ?? "Jakarta"}`
  )}`;
}

/** Embed peta untuk slot "gambar produk" di kartu (pola sama lib/restaurants). */
export function souvenirEmbedUrl(s: SouvenirShop): string {
  if (s.lat != null && s.lng != null) {
    return `https://www.google.com/maps?q=${s.lat},${s.lng}&hl=id&z=17&output=embed`;
  }
  const q = [s.name, s.address, "Jakarta"].filter(Boolean).join(", ");
  return `https://www.google.com/maps?q=${encodeURIComponent(q)}&hl=id&z=16&output=embed`;
}

/** Daftar produk unik (untuk filter), urut alfabetis. "?" = belum terverifikasi. */
export function souvenirProducts(shops: SouvenirShop[]): string[] {
  const set = new Set(
    shops.map((s) => s.product).filter((p): p is string => !!p && p !== "?")
  );
  return [...set].sort((a, b) => a.localeCompare(b, "id"));
}
