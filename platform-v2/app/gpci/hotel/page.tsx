import { q } from "@/lib/ch/client";
import type { HotelData, HotelRow, LosRow, TpkRow } from "@/components/HotelView";
import { HotelClient } from "./HotelClient";

/**
 * Hotel & akomodasi DKI — data resmi Satu Data Jakarta / BPS.
 *
 * Sejak Fase 2 Medallion seluruh angka dibaca `gold.mart_akomodasi`
 * (cakupan `registri`, `tpk`, `los`), bukan lagi `lib/hotel.ts` (~61 KB array
 * statis). Tampilan tidak berubah: `HotelView` tetap komponen yang sama,
 * sekarang menerima props dari halaman server ini.
 */
export const dynamic = "force-dynamic";

/** Metadata sumber — teks, bukan angka; ikut tampil di catatan kaki halaman. */
const BUILT = "2026-09-09";
const SOURCES = [
  "Satu Data Jakarta — Rekapitulasi Usaha & Kamar Hotel",
  "Satu Data Jakarta / BPS — Tingkat Penghunian Kamar Hotel Berbintang",
  "Satu Data Jakarta / BPS — Rata-rata Lama Menginap Wisman & Wisnus Hotel Berbintang",
];

const angka = (v: string | null) => (v == null ? 0 : Number(v));

async function dataHotel(): Promise<HotelData> {
  const [registri, tpk, los] = await Promise.all([
    q<Record<string, string>>(
      `SELECT periode, nama, alamat, wilayah, jenis_usaha, golongan, toString(kamar) AS kamar
       FROM gold.mart_akomodasi
       WHERE cakupan = 'registri'
       ORDER BY urut`,
    ),
    q<Record<string, string>>(
      `SELECT periode, bintang, toString(nilai) AS nilai
       FROM gold.mart_akomodasi
       WHERE cakupan = 'tpk'
       ORDER BY urut`,
    ),
    q<Record<string, string>>(
      `SELECT periode, bintang, tamu, toString(nilai) AS nilai
       FROM gold.mart_akomodasi
       WHERE cakupan = 'los'
       ORDER BY urut`,
    ),
  ]);

  const registry: HotelRow[] = registri.map((r) => ({
    nama: r.nama,
    jenis_usaha: r.jenis_usaha,
    golongan: r.golongan,
    kamar: angka(r.kamar),
    alamat: r.alamat,
    wilayah: r.wilayah,
    periode: r.periode,
  }));
  const tpkRows: TpkRow[] = tpk.map((r) => ({ periode: r.periode, bintang: r.bintang, nilai: angka(r.nilai) }));
  const losRows: LosRow[] = los.map((r) => ({
    periode: r.periode,
    bintang: r.bintang,
    tamu: r.tamu,
    nilai: angka(r.nilai),
  }));
  const kode = registry.map((h) => h.periode).filter(Boolean).sort();

  return {
    registry,
    tpk: tpkRows,
    los: losRows,
    meta: {
      built: BUILT,
      sources: SOURCES,
      registryPeriod: kode.length ? `${kode[0]}–${kode[kode.length - 1]}` : "",
      totals: {
        hotels: registry.length,
        rooms: registry.reduce((a, h) => a + h.kamar, 0),
        tpkPeriods: new Set(tpkRows.map((r) => r.periode)).size,
        losPeriods: new Set(losRows.map((r) => r.periode)).size,
      },
    },
  };
}

export default async function HotelPage() {
  return <HotelClient data={await dataHotel()} />;
}
