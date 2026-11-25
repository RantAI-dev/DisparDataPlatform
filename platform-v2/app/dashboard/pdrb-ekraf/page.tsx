import { PdrbEkrafStat } from "@/components/dashboard/PdrbEkrafStat";
import { SourceNote } from "@/components/dashboard/Kit";
import { getPdrbEkraf } from "@/lib/dashboard/data";

// Dinamis: saat build (image Docker) ClickHouse tak terjangkau — ISR akan membekukan halaman kosong.
export const dynamic = "force-dynamic";

/** Sumber angka PDRB — tercatat juga di sumber ingest `silver.pdrb_ekraf_*`. */
const PDRB_SUMBER = "PDRB Ekonomi Kreatif DKI Jakarta 2016–Sem I 2025 (BPS × Disparekraf)";

export default async function Page() {
  // Sejak Fase 1 Medallion: angka dibaca dari gold.mart_pdrb_ekraf, bukan array statis.
  const data = await getPdrbEkraf();
  return (
    <>
      <div className="mb-4">
        <div className="apple-fine uppercase tracking-wider text-ink-muted-48">Kinerja Ekonomi Kreatif</div>
        <h2 className="text-[22px] font-bold tracking-tight text-ink">PDRB Ekonomi Kreatif (2017–2025)</h2>
      </div>
      <PdrbEkrafStat data={data} />
      <SourceNote>
        Sumber: {PDRB_SUMBER}. Angka 2017–2018 berasal dari pemutakhiran (updating) PDRB; 2019–Semester I 2025 dari penyusunan terbaru. Target
        kontribusi: RPJMD 2025–2029.
      </SourceNote>
    </>
  );
}
