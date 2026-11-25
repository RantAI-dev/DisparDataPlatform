"use client";

import nextDynamic from "next/dynamic";

import type { GmtiData } from "@/lib/gold/gmti";

/**
 * Pembungkus client-only untuk `GmtiView`.
 *
 * GmtiView memakai Leaflet dan butuh `window`, jadi harus `ssr:false` — dan
 * `ssr:false` hanya boleh dipanggil dari komponen klien. Data tetap dibaca
 * server (`app/gmti/page.tsx`) lalu dioper sebagai props.
 */
const loading = () => (
  <div className="min-h-screen flex items-center justify-center bg-canvas">
    <div className="apple-caption text-ink-muted-48">Memuat…</div>
  </div>
);

const GmtiView = nextDynamic(
  () => import("@/components/GmtiView").then((m) => m.GmtiView),
  { ssr: false, loading },
);

export function GmtiMount(props: GmtiData) {
  return <GmtiView {...props} />;
}
