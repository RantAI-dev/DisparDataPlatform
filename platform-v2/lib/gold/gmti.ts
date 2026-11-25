import { q } from "@/lib/ch/client";
import {
  NON_SIGNATURE_TIPOLOGI,
  type GmtiAgg,
  type GmtiCapaian,
  type GmtiMeta,
  type GmtiPlace,
  type GmtiTipologi,
} from "@/lib/gmti";

/**
 * Pembaca Gold untuk halaman GMTI (server-only).
 *
 * Menggantikan berkas statis `lib/gmti-data.ts` (438 KB hasil `build-gmti.ts`).
 * Semua angka kini berasal dari mart Gold:
 *   gold.mart_gmti            — tempat ibadah (SIMAS) + ekosistem halal
 *   gold.mart_gmti_kecamatan   — agregat per kecamatan
 *   gold.mart_gmti_tipologi    — hitungan per tipologi
 *   gold.mart_gmti_capaian     — capaian/penghargaan
 *
 * Bentuk objek yang dikembalikan sama dengan berkas lama (`GmtiMeta`,
 * `GmtiAgg`, `GmtiTipologi`, `GmtiPlace`, `GmtiCapaian`), termasuk urutan
 * barisnya (kolom `urut` di mart = urutan sumber saat build).
 */

/** Provenans snapshot SIMAS — tidak ada di mart, disimpan sebagai metadata sumber. */
export const GMTI_SUMBER = {
  source: "SIMAS Kemenag RI — Sistem Informasi Masjid",
  sourceUrl: "https://simas.kemenag.go.id/page/profilmasjid",
  fetchedAt: "2026-08-31T13:42:12.938Z",
} as const;

/**
 * Kecamatan yang tidak punya poligon di GeoJSON DKI: titiknya tetap tampil,
 * tetapi tidak bisa diwarnai per kecamatan. Ini sifat berkas peta, bukan data.
 */
export const KECAMATAN_TANPA_POLIGON = ["Kepulauan Seribu Selatan", "Kepulauan Seribu Utara"];

export type GmtiData = {
  meta: GmtiMeta;
  agg: GmtiAgg[];
  tipologi: GmtiTipologi[];
  places: GmtiPlace[];
  capaian: GmtiCapaian[];
};

type Baris = {
  kategori: string;
  urut: number;
  id: string;
  nama: string;
  pilar: string | null;
  jenis: string | null;
  tipologi: string | null;
  kota: string | null;
  kecamatan: string | null;
  alamat: string | null;
  lat: number | null;
  lon: number | null;
  dataset: string | null;
  href: string | null;
  sertifikat: string | null;
  catatan: string | null;
};

const teks = (v: string | null): string | undefined =>
  v === null || v === undefined || v === "" ? undefined : String(v);

/** Koordinat sah: bukan 0,0 dan dalam rentang bumi (sama dengan `hasSpatialCoordinates`). */
const koordinat = (lat: number | null, lon: number | null): { lat: number; lon: number } | null => {
  if (typeof lat !== "number" || typeof lon !== "number") return null;
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null;
  if (lat === 0 && lon === 0) return null;
  if (Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
  return { lat, lon };
};

/** Satu baris mart → `GmtiPlace` (kunci yang kosong tidak dikirim, seperti JSON lama). */
function tempat(r: Baris): GmtiPlace {
  const k = koordinat(r.lat, r.lon);
  return {
    id: String(r.id),
    name: String(r.nama),
    pillar: (r.pilar ?? "ibadah") as GmtiPlace["pillar"],
    // Baris titik (`kategori = 'tempat'`) menyimpan tipologi SIMAS di `jenis`.
    kind: r.jenis ?? r.tipologi ?? "",
    dataset: String(r.dataset ?? ""),
    ...(teks(r.href) ? { href: teks(r.href) } : {}),
    ...(teks(r.alamat) ? { address: teks(r.alamat) } : {}),
    ...(teks(r.kota) ? { city: teks(r.kota) } : {}),
    ...(teks(r.kecamatan) ? { district: teks(r.kecamatan) } : {}),
    ...(k ? { lat: k.lat, lon: k.lon } : {}),
    ...(teks(r.sertifikat) ? { cert: teks(r.sertifikat) } : {}),
    ...(teks(r.catatan) ? { note: teks(r.catatan) } : {}),
  };
}

/** Seluruh data halaman GMTI dalam satu bacaan. */
export async function gmtiData(): Promise<GmtiData> {
  const [baris, kecamatan, tipologi, capaian] = await Promise.all([
    q<Baris>(
      `SELECT kategori, urut, id, nama, pilar, jenis, tipologi, kota, kecamatan,
              alamat, lat, lon, dataset, href, sertifikat, catatan
       FROM gold.mart_gmti ORDER BY kategori, urut`,
    ),
    q<{ kecamatan: string; kota: string; geo_key: string; masjid: number | string; mushalla: number | string; total: number | string }>(
      `SELECT kecamatan, kota, geo_key, masjid, mushalla, total
       FROM gold.mart_gmti_kecamatan ORDER BY urut`,
    ),
    q<{ tipologi: string; jenis: string; jumlah: number | string }>(
      `SELECT tipologi, jenis, jumlah FROM gold.mart_gmti_tipologi ORDER BY urut`,
    ),
    q<{ nama: string; pemberi: string | null; tahun: string | null; tingkat: string | null; deskripsi: string | null }>(
      `SELECT nama, pemberi, tahun, tingkat, deskripsi FROM gold.mart_gmti_capaian ORDER BY urut`,
    ),
  ]);

  // `ibadah` = seluruh 8.331 fasilitas SIMAS (boleh tanpa koordinat);
  // `tempat` = titik peta: 770 ibadah ber-koordinat + 335 tempat ekosistem halal.
  const ibadah = baris.filter((r) => r.kategori === "ibadah");
  const titik = baris.filter((r) => r.kategori === "tempat");
  // "Halal" = tempat non-SIMAS (restoran, hotel, mall, bandara, produk, program).
  const halal = titik.filter((r) => r.dataset !== "SIMAS Kemenag");
  const nonSignature = ibadah.filter((r) => r.tipologi && NON_SIGNATURE_TIPOLOGI.includes(r.tipologi)).length;

  const meta: GmtiMeta = {
    ...GMTI_SUMBER,
    ibadahTotal: ibadah.length,
    masjid: Number(tipologi.filter((t) => t.jenis === "masjid").reduce((n, t) => n + Number(t.jumlah), 0)),
    mushalla: Number(tipologi.filter((t) => t.jenis === "mushalla").reduce((n, t) => n + Number(t.jumlah), 0)),
    ibadahNonSignature: nonSignature,
    ibadahSignature: ibadah.length - nonSignature,
    ibadahBerkoordinat: titik.filter((r) => r.dataset === "SIMAS Kemenag").length,
    halalTotal: halal.length,
    halalBerkoordinat: halal.filter((r) => koordinat(r.lat, r.lon)).length,
    kecamatan: kecamatan.length,
    kecamatanTanpaPoligon: [...KECAMATAN_TANPA_POLIGON],
    tanpaKecamatan: ibadah.filter((r) => !r.kecamatan).length,
  };

  return {
    meta,
    agg: kecamatan.map((k) => ({
      kecamatan: k.kecamatan,
      kota: k.kota,
      geoKey: k.geo_key,
      masjid: Number(k.masjid),
      mushalla: Number(k.mushalla),
      total: Number(k.total),
    })),
    tipologi: tipologi.map((t) => ({ tipologi: t.tipologi, jenis: t.jenis, count: Number(t.jumlah) })),
    places: titik.map(tempat),
    capaian: capaian.map((c) => ({
      nama: c.nama,
      ...(teks(c.pemberi) ? { pemberi: teks(c.pemberi) } : {}),
      ...(teks(c.tahun) ? { tahun: teks(c.tahun) } : {}),
      ...(teks(c.tingkat) ? { tingkat: teks(c.tingkat) } : {}),
      ...(teks(c.deskripsi) ? { deskripsi: teks(c.deskripsi) } : {}),
    })),
  };
}

/** Meta saja (dipakai peta & halaman yang tidak butuh 9.400 titik). */
export async function gmtiMeta(): Promise<GmtiMeta> {
  return (await gmtiData()).meta;
}

/** Titik berkoordinat saja (halaman /spatial). */
export async function gmtiPlaces(): Promise<GmtiPlace[]> {
  return (await gmtiData()).places;
}
