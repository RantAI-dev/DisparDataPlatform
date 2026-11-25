import Link from "next/link";
import { DASHBOARD_MENU } from "@/lib/dashboard/menu";
import { getPdrbEkraf, getTargetWisman, getWisman } from "@/lib/dashboard/data";
import { KpiStat } from "@/components/charts/KpiStat";

// Dinamis: saat build (image Docker) ClickHouse tak terjangkau — ISR akan membekukan halaman kosong.
export const dynamic = "force-dynamic";

/** Beranda Dashboard: ringkasan KPI utama + pintu ke tiap sub-menu. */
export default async function Page() {
  const [w, target, pdrb] = await Promise.all([getWisman(), getTargetWisman(), getPdrbEkraf()]);
  const t2025 = w.bulanan.filter((r) => r.tahun === "2025").reduce((a, r) => a + r.jumlah, 0);
  // Semua angka berasal dari gold.mart_* (bukan konstanta): 2024 = tahun penuh terakhir.
  const iK = pdrb.periode.indexOf("2024");
  const at = (arr: number[]) => (iK >= 0 ? arr[iK] : 0);
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiStat label="Wisman 2025" value={t2025 || "—"} sub={`target RPJMD ${(target["2025"] ?? 0).toLocaleString("id-ID")}`} />
        <KpiStat label="Kontribusi PDRB Ekraf 2024" value={`${at(pdrb.kontribusi).toLocaleString("id-ID")}%`} sub={`target 2025 ${(pdrb.target["2025"] ?? 0).toLocaleString("id-ID")}%`} />
        <KpiStat label="Nilai PDRB Ekraf 2024" value={`Rp ${Math.round(at(pdrb.adhbEkraf) / 1000).toLocaleString("id-ID")} T`} sub="ADHB" />
        <KpiStat label="Pertumbuhan Ekraf 2024" value={`${at(pdrb.tumbuhEkraf).toLocaleString("id-ID")}%`} sub={`DKI ${at(pdrb.tumbuhDki).toLocaleString("id-ID")}%`} />
      </div>
      <div className="mt-6 grid gap-4 md:grid-cols-2">
        {DASHBOARD_MENU.flatMap((g) =>
          g.items.map((it) => (
            <Link key={it.href} href={it.href} className="utility-card block p-5 transition-shadow hover:shadow-md">
              <div className="apple-fine uppercase tracking-wider text-ink-muted-48">{g.group}</div>
              <div className="mt-1 text-[17px] font-semibold text-ink">{it.label} →</div>
              <div className="text-[13px] text-ink-muted-48">{it.sub}</div>
            </Link>
          )),
        )}
      </div>
    </>
  );
}
