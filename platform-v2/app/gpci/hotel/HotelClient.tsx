"use client";

import dynamic from "next/dynamic";
import type { HotelData } from "@/components/HotelView";

/**
 * Pembungkus klien untuk peta/tabel hotel.
 *
 * `HotelView` memakai ECharts dan `window`, jadi tetap client-only (`ssr:false`).
 * Data disiapkan halaman server dari `gold.mart_akomodasi` lalu dioper sebagai props —
 * tidak ada lagi array statis `lib/hotel.ts` di bundel.
 */
const View = dynamic(() => import("@/components/HotelView").then((m) => m.HotelView), {
  ssr: false,
  loading: () => <main className="min-h-screen bg-paper px-6 py-8"><p role="status">Memuat data…</p></main>,
});

export function HotelClient({ data }: { data: HotelData }) {
  return <View data={data} />;
}
