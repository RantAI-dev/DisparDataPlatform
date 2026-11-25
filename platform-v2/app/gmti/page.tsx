import { GmtiMount } from "@/components/gmti/GmtiMount";
import { gmtiData } from "@/lib/gold/gmti";

export const dynamic = "force-dynamic";

/**
 * GMTI — Jakarta Ramah Muslim, tampilan DAFTAR.
 *
 * Server component: agregat, tipologi, capaian, dan titik ber-koordinat dibaca
 * dari `gold.mart_gmti*` (`lib/gold/gmti.ts`) lalu dioper sebagai props.
 * Tampilan (Leaflet) di-mount client-only oleh `GmtiMount` (`ssr:false`).
 */
export default async function GmtiPage() {
  const data = await gmtiData();
  return <GmtiMount {...data} />;
}
