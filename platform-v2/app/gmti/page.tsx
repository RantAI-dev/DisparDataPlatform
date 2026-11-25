import nextDynamic from "next/dynamic";

import { gmtiData } from "@/lib/gold/gmti";

export const dynamic = "force-dynamic";

/**
 * GMTI — Jakarta Ramah Muslim, tampilan DAFTAR.
 *
 * Server component: agregat, tipologi, capaian, dan titik ber-koordinat dibaca
 * dari `gold.mart_gmti*` (`lib/gold/gmti.ts`) lalu dioper sebagai props. View-nya client-only (`ssr:false`) karena memakai Leaflet dan butuh `window`.
 * Pola sama dengan `app/atlas/[section]/page.tsx`.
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

export default async function GmtiPage() {
  const data = await gmtiData();
  return <GmtiView {...data} />;
}
