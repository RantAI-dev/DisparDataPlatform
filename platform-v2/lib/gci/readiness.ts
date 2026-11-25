import { q } from "@/lib/ch/client";
import type { Indicator, Readiness } from "./indicators";

export type IndicatorResult = Indicator & {
  status: Readiness;
  datasets: { slug: string; title: string; total: number }[];
  latest: { label: string; value: number; datasetSlug: string } | null;
  trend: { label: string; value: number }[];
};

type BarisMart = {
  kode: string;
  framework: string;
  dimensi: string;
  grup: string;
  nama: string;
  definisi: string;
  pemilik: string;
  data_tersedia: number;
  draft_readiness: string;
  match: string;
  measure: string;
  catatan: string;
  status: string;
  dataset: string;
  terbaru: string;
  tren: string;
  official_no: number | null;
};

type Baris = BarisMart;

/**
 * Kesiapan 28 indikator GCI/GPCI.
 *
 * Fase 2.1.7 Medallion: hasilnya sudah dihitung pipeline ke
 * `gold.mart_gci_gpci_readiness` (status, dataset pengisi, nilai terbaru, tren),
 * jadi app tidak lagi men-scan katalog + baris Silver. Bentuk kembalian sama
 * dengan versi hitung-langsung supaya `FrameworkView` tidak berubah.
 */
export async function computeReadiness(): Promise<IndicatorResult[]> {
  const rows = await q<Baris>(
    `SELECT kode, framework, dimensi, grup, nama, definisi, pemilik, data_tersedia,
            draft_readiness, match, measure, catatan, status, dataset, terbaru, tren,
            official_no
     FROM gold.mart_gci_gpci_readiness
     WHERE cakupan = 'indikator'
     ORDER BY urut`,
  );

  return rows.map((r): IndicatorResult => ({
    framework: r.framework as Indicator["framework"],
    dimension: r.dimensi,
    group: r.grup,
    code: r.kode,
    ...(r.official_no != null ? { officialNo: Number(r.official_no) } : {}),
    name: r.nama,
    definition: r.definisi,
    owner: r.pemilik,
    dataAvailable: Number(r.data_tersedia) === 1,
    draftReadiness: r.draft_readiness as Readiness,
    match: JSON.parse(r.match || "[]"),
    measure: r.measure || null,
    note: r.catatan,
    status: r.status as Readiness,
    datasets: JSON.parse(r.dataset || "[]"),
    latest: r.terbaru ? JSON.parse(r.terbaru) : null,
    trend: JSON.parse(r.tren || "[]"),
  }));
}
