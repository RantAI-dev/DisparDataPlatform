"use client";

/**
 * Pembungkus `next/dynamic({ ssr: false })` untuk halaman yang datanya dibaca
 * server dari Gold. `ssr: false` wajib karena komponen memakai Leaflet/window;
 * pembungkusnya harus komponen klien, sedangkan halaman tetap server component.
 */
import dynamic from "next/dynamic";

const loading = (teks: string) => () => (
  <main className="min-h-screen bg-paper px-6 py-8">
    <p role="status">{teks}</p>
  </main>
);

export const GciClient = dynamic(() => import("@/components/GciView").then((m) => m.GciView), {
  ssr: false,
  loading: loading("Memuat data…"),
});

export const DirektoriClient = dynamic(() => import("@/components/Dashboard").then((m) => m.Dashboard), {
  ssr: false,
  loading: loading("Memuat data…"),
});

export const EventsClient = dynamic(() => import("@/components/EventsView").then((m) => m.EventsView), {
  ssr: false,
  loading: loading("Memuat data…"),
});

export const GolfClient = dynamic(() => import("@/components/GolfView").then((m) => m.GolfView), {
  ssr: false,
  loading: loading("Memuat data…"),
});

export const SouvenirClient = dynamic(() => import("@/components/SouvenirView").then((m) => m.SouvenirView), {
  ssr: false,
  loading: loading("Memuat data…"),
});

export const SpatialClient = dynamic(() => import("@/components/GmtiMapView").then((m) => m.GmtiMapView), {
  ssr: false,
  loading: loading("Memuat peta Spatial…"),
});
