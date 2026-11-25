"use client";

import { useState } from "react";
import { ChartCard, ChartGrid, Kpi, KpiRow } from "@/components/pariwisata/DashboardKit";
import { ComboBarLine } from "@/components/charts/ComboBarLine";
import { VerticalBars } from "@/components/charts/VerticalBars";
import { GroupedLines } from "@/components/charts/GroupedLines";
import { BarBreakdown } from "@/components/charts/BarBreakdown";
import { Donut } from "@/components/charts/Donut";
import type { PdrbEkrafData } from "@/lib/dashboard/data";
import { warnaSubsektor } from "@/lib/dashboard/subsektor-colors";
import { ModeToggle, SectionHead, idNum } from "./Kit";

const label = (p: string) => (p === "S1 2025" ? "2025 (Sem I)" : p);

/** Nama pendek untuk legenda donut (legenda ECharts terpotong jadi berhalaman bila nama panjang). */
const PENDEK: Record<string, string> = {
  "Aplikasi dan Pengembang Permainan": "Aplikasi & Game",
  "Televisi dan Radio": "TV & Radio",
  "Film, Animasi, dan Video": "Film & Animasi",
  "Desain Komunikasi Visual": "DKV",
};

/** PDRB Ekraf: seluruh angka datang dari props server (`gold.mart_pdrb_ekraf`). */
export function PdrbEkrafStat({ data }: { data: PdrbEkrafData }) {
  const M = data;
  const PDRB_SUBSEKTOR = data.subsektor;
  const PDRB_SUB_PERIODE = data.subPeriode;
  const T = data.target;
  const periode: string[] = [...M.periode];
  const iLast = periode.length - 1;
  const iFull = periode.indexOf("2024");
  const [sub, setSub] = useState<string>("2024");
  const iSub = PDRB_SUB_PERIODE.indexOf(sub as (typeof PDRB_SUB_PERIODE)[number]);
  const [subTumbuh, setSubTumbuh] = useState<string>("2024");
  const iTumbuh = PDRB_SUB_PERIODE.indexOf(subTumbuh as (typeof PDRB_SUB_PERIODE)[number]);

  // Kontribusi: capaian 2017–2025 S1 (batang) + target RPJMD 2025–2029 (garis).
  const cats = [...periode, "2026", "2027", "2028", "2029"];
  const capaian = cats.map((c) => {
    const i = periode.indexOf(c);
    return i >= 0 ? M.kontribusi[i] : null;
  });
  const target = cats.map((c) => T[c === "S1 2025" ? "2025" : c] ?? null);

  const totalSub = PDRB_SUBSEKTOR.reduce((a, s) => a + s.adhb[iSub], 0);
  const pct = (v: number) => Math.round((v / totalSub) * 10000) / 100;
  const urut = PDRB_SUBSEKTOR.map((s) => ({ label: s.nama, value: s.adhb[iSub] })).sort((a, b) => b.value - a.value);
  // Donut: 5 terbesar + "Lainnya" (total tetap 100%) — 16 irisan tak terbaca & legenda terpotong.
  const sisa = urut.slice(5).reduce((a, s) => a + s.value, 0);
  const sebaran = [...urut.slice(0, 5).map((s) => ({ label: PENDEK[s.label] ?? s.label, value: pct(s.value) })), { label: "Lainnya", value: pct(sisa) }];
  // Warna per nama subsektor (satu peta untuk donut, nilai, dan pertumbuhan). Donut memakai nama pendek sebagai label.
  const warnaDonut = Object.fromEntries(urut.map((s) => [PENDEK[s.label] ?? s.label, warnaSubsektor(s.label)]));
  const nilaiSub = urut.slice(0, 10);
  const tumbuhSub = PDRB_SUBSEKTOR.map((s) => ({ label: s.nama, value: s.tumbuh[iTumbuh] })).sort((a, b) => b.value - a.value);

  return (
    <div>
      <KpiRow>
        <Kpi label="Kontribusi 2024" value={`${idNum(M.kontribusi[iFull], 2)}%`} sub={`terhadap PDRB DKI · Sem I 2025: ${idNum(M.kontribusi[iLast], 2)}%`} />
        <Kpi label="Target RPJMD 2025" value={`${idNum(T["2025"], 2)}%`} sub={`2029: ${idNum(T["2029"], 2)}%`} />
        <Kpi label="Nilai PDRB Ekraf 2024" value={`Rp ${idNum(M.adhbEkraf[iFull] / 1000, 1)} T`} sub="atas dasar harga berlaku" />
        <Kpi label="Pertumbuhan 2024" value={`${idNum(M.tumbuhEkraf[iFull], 2)}%`} sub={`PDRB DKI ${idNum(M.tumbuhDki[iFull], 2)}%`} />
      </KpiRow>

      <SectionHead title="Kontribusi" desc="Kontribusi Sektor Ekonomi Kreatif terhadap PDRB Provinsi DKI Jakarta (%, ADHB) — KPI utama RPJMD." />
      <ChartCard title="Capaian vs Target RPJMD 2025–2029" sub="Capaian = batang · Target RPJMD = garis">
        <ComboBarLine
          categories={cats.map(label)}
          bar={{ name: "Capaian (%)", values: capaian }}
          line={{ name: "Target RPJMD (%)", values: target }}
          dualAxis={false}
        />
        <p className="mt-2 apple-fine text-ink-muted-48">
          Data 2025 baru mencakup Semester I sehingga belum dapat dibandingkan langsung dengan target setahun penuh. Target RPJMD: {Object.entries(T).map(([y, v]) => `${y} ${idNum(v, 2)}%`).join(" · ")}.
        </p>
      </ChartCard>

      <SectionHead title="Nilai" desc="Besaran PDRB Ekonomi Kreatif (Rp miliar)." />
      <ChartGrid cols={2}>
        <ChartCard title="PDRB Ekraf atas dasar harga berlaku (ADHB)" sub="Rp miliar">
          <VerticalBars data={periode.map((p, i) => ({ label: label(p), value: M.adhbEkraf[i] }))} unit=" miliar" />
        </ChartCard>
        <ChartCard title="PDRB Ekraf atas dasar harga konstan (ADHK)" sub="Rp miliar · riil, tanpa efek harga">
          <VerticalBars data={periode.map((p, i) => ({ label: label(p), value: M.adhkEkraf[i] }))} unit=" miliar" color="#0e7c42" />
        </ChartCard>
      </ChartGrid>

      <div className="mt-8 mb-3 flex flex-wrap items-center gap-2">
        <h2 className="mr-3 text-[18px] font-bold tracking-tight text-ink">Sebaran</h2>
        <ModeToggle value={sub} onChange={setSub} options={PDRB_SUB_PERIODE.map((p) => ({ value: p as string, label: label(p) }))} />
      </div>
      <ChartGrid cols={2}>
        <ChartCard title={`Distribusi per subsektor · ${label(sub)}`} sub="% terhadap total PDRB Ekraf (ADHB) · 5 terbesar + lainnya">
          <Donut showPercent data={sebaran} colorMap={warnaDonut} />
        </ChartCard>
        <ChartCard title={`10 subsektor dengan nilai terbesar · ${label(sub)}`} sub="Rp miliar (ADHB)">
          <BarBreakdown data={nilaiSub} unit=" miliar" colors={nilaiSub.map((d) => warnaSubsektor(d.label))} />
        </ChartCard>
      </ChartGrid>
      {/* Sebaran per wilayah (kota/kabupaten administrasi) disembunyikan sementara — menunggu data per kota. */}

      <SectionHead title="Pertumbuhan" desc="Laju pertumbuhan PDRB atas dasar harga konstan (%, yoy)." />
      <div className="mb-3">
        <ModeToggle value={subTumbuh} onChange={setSubTumbuh} options={PDRB_SUB_PERIODE.map((p) => ({ value: p as string, label: label(p) }))} />
      </div>
      <ChartGrid cols={2}>
        <ChartCard title="Pertumbuhan Ekraf vs Non-Ekraf vs DKI" sub="% yoy (ADHK)">
          <GroupedLines
            series={[
              { name: "PDRB Ekraf", data: periode.map((p, i) => ({ label: label(p), value: M.tumbuhEkraf[i] })) },
              { name: "PDRB Non-Ekraf", data: periode.map((p, i) => ({ label: label(p), value: M.tumbuhNonEkraf[i] })) },
              { name: "PDRB DKI", data: periode.map((p, i) => ({ label: label(p), value: M.tumbuhDki[i] })) },
            ]}
          />
        </ChartCard>
        <ChartCard title={`Pertumbuhan per subsektor · ${label(subTumbuh)}`} sub="% yoy (ADHK)">
          <BarBreakdown data={tumbuhSub} unit="%" colors={tumbuhSub.map((d) => warnaSubsektor(d.label))} />
        </ChartCard>
      </ChartGrid>
    </div>
  );
}
