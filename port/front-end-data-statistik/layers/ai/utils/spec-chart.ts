/**
 * Builder opsi ECharts dari `ChartSpec` Jakpar AI, salinan 1:1 `features/ai/spec-chart.tsx` v2
 * (SPEC portal §5.4): fungsi murni, dipakai `AiSpecChart`.
 */
import type { ChartSpec } from "./event-agen";

type Row = Record<string, unknown>;

const PALETTE = [
  "#ed6b23", "#0ea5e9", "#10b981", "#8b5cf6", "#f59e0b",
  "#ec4899", "#14b8a6", "#64748b", "#84cc16", "#ef4444",
];
const AXIS = "#6b6459";
const GRID = "#ece6df";

export const numSpec = (v: unknown): number | null => {
  if (typeof v === "number") return Number.isFinite(v) ? v : null;
  if (typeof v === "string" && v.trim() !== "") {
    const n = Number(v);
    return Number.isFinite(n) ? n : null;
  }
  return null;
};
export const strSpec = (v: unknown) => (v == null ? "—" : String(v));

export function formatterSpec(fmt: ChartSpec["format"], compact = false) {
  return (v: unknown): string => {
    const n = numSpec(v);
    if (n == null) return strSpec(v);
    if (fmt === "percent") return `${n.toLocaleString("id-ID", { maximumFractionDigits: 1 })}%`;
    const a = Math.abs(n);
    let s: string;
    if (compact && a >= 1e12) s = `${(n / 1e12).toLocaleString("id-ID", { maximumFractionDigits: 1 })} T`;
    else if (compact && a >= 1e9) s = `${(n / 1e9).toLocaleString("id-ID", { maximumFractionDigits: 1 })} M`;
    else if (compact && a >= 1e6) s = `${(n / 1e6).toLocaleString("id-ID", { maximumFractionDigits: 1 })} jt`;
    else if (compact && a >= 1e3) s = `${(n / 1e3).toLocaleString("id-ID", { maximumFractionDigits: 1 })} rb`;
    else s = n.toLocaleString("id-ID", { maximumFractionDigits: 2 });
    return fmt === "rupiah" ? `Rp ${s}` : s;
  };
}

export const prettySpec = (c: string) => c.replace(/_/g, " ");

/** Long format (x, series, y) → kategori + satu deret per nilai series. */
function pivot(rows: Row[], x: string, y: string, series?: string) {
  const cats: string[] = [];
  const catIdx = new Map<string, number>();
  for (const r of rows) {
    const k = strSpec(r[x]);
    if (!catIdx.has(k)) {
      catIdx.set(k, cats.length);
      cats.push(k);
    }
  }
  if (!series) return { cats, groups: [] as { name: string; data: (number | null)[] }[] };
  const groups = new Map<string, (number | null)[]>();
  for (const r of rows) {
    const g = strSpec(r[series]);
    if (!groups.has(g)) groups.set(g, new Array(cats.length).fill(null));
    groups.get(g)![catIdx.get(strSpec(r[x]))!] = numSpec(r[y]);
  }
  return { cats, groups: [...groups.entries()].map(([name, data]) => ({ name, data })) };
}

export function opsiSpecChart(spec: ChartSpec): Record<string, unknown> {
  const { kind, rows, y, series } = spec;
  const x = spec.x ?? spec.columns[0]!;
  const fmt = formatterSpec(spec.format);
  const fmtC = formatterSpec(spec.format, true);
  const base = {
    color: PALETTE,
    textStyle: { color: AXIS, fontFamily: "inherit", fontSize: 11 },
    tooltip: {
      trigger: kind === "pie" || kind === "treemap" || kind === "scatter" ? "item" : "axis",
      confine: true,
      backgroundColor: "#fff",
      borderColor: GRID,
      textStyle: { color: "#1c1a17", fontSize: 12 },
      valueFormatter: fmt,
    },
  };
  const legendOn = (n: number) => (n > 1 ? { bottom: 0, type: "scroll", icon: "circle", textStyle: { color: AXIS, fontSize: 11 } } : undefined);
  const valueAxis = {
    type: "value",
    axisLine: { show: false },
    axisTick: { show: false },
    splitLine: { lineStyle: { color: GRID, type: "dashed" } },
    axisLabel: { color: AXIS, fontSize: 10.5, formatter: fmtC, hideOverlap: true },
    splitNumber: 4,
  };

  if (kind === "pie") {
    return {
      ...base,
      legend: { bottom: 0, type: "scroll", icon: "circle", textStyle: { color: AXIS, fontSize: 11 } },
      series: [{
        type: "pie", radius: ["42%", "70%"], center: ["50%", "45%"],
        itemStyle: { borderColor: "#fff", borderWidth: 2 },
        label: { formatter: "{d}%", fontSize: 10.5 },
        data: rows.map((r) => ({ name: strSpec(r[x]), value: numSpec(r[y[0]!]) })),
      }],
    };
  }
  if (kind === "treemap") {
    return {
      ...base,
      series: [{
        type: "treemap", roam: false, nodeClick: false, breadcrumb: { show: false },
        label: { fontSize: 11, formatter: (p: { name: string; value: number }) => `${p.name}\n${fmtC(p.value)}` },
        data: rows.map((r, i) => ({ name: strSpec(r[x]), value: numSpec(r[y[0]!]), itemStyle: { color: PALETTE[i % PALETTE.length] } })),
      }],
    };
  }
  if (kind === "scatter") {
    return {
      ...base,
      grid: { left: 8, right: 16, top: 24, bottom: 28, containLabel: true },
      xAxis: { ...valueAxis, name: prettySpec(x), nameLocation: "middle", nameGap: 26 },
      yAxis: { ...valueAxis, name: prettySpec(y[0]!) },
      series: [{
        type: "scatter", symbolSize: 10,
        data: rows.map((r) => [numSpec(r[x]), numSpec(r[y[0]!]), series ? strSpec(r[series]) : ""]),
      }],
    };
  }

  // Seri berbasis kategori: bar, hbar, stacked, line, area.
  const horizontal = kind === "hbar";
  const { cats, groups } = pivot(rows, x, y[0]!, series);
  const isLine = kind === "line" || kind === "area";
  const stack = kind === "stacked" ? "total" : kind === "area" && (groups.length > 1 || y.length > 1) ? "total" : undefined;
  const seriesData = groups.length
    ? groups.map((g) => ({ name: g.name, data: g.data }))
    : y.map((col) => ({ name: prettySpec(col), data: rows.map((r) => numSpec(r[col])) }));
  const catAxis = {
    type: "category",
    data: cats,
    inverse: horizontal,
    axisLine: { lineStyle: { color: GRID } },
    axisTick: { show: false },
    axisLabel: {
      color: AXIS, fontSize: 10.5,
      rotate: !horizontal && cats.length > 8 && cats.some((c) => c.length > 6) ? 30 : 0,
      formatter: (v: string) => (v.length > 22 ? v.slice(0, 20) + "…" : v),
    },
  };
  return {
    ...base,
    legend: legendOn(seriesData.length),
    grid: { left: 8, right: 18, top: 18, bottom: seriesData.length > 1 ? 36 : 8, containLabel: true },
    xAxis: horizontal ? valueAxis : catAxis,
    yAxis: horizontal ? catAxis : valueAxis,
    series: seriesData.map((s) => ({
      ...s,
      type: isLine ? "line" : "bar",
      stack,
      smooth: isLine ? 0.25 : undefined,
      symbol: isLine ? "circle" : undefined,
      symbolSize: isLine ? 5 : undefined,
      showSymbol: isLine ? cats.length <= 40 : undefined,
      areaStyle: kind === "area" ? { opacity: 0.18 } : undefined,
      barMaxWidth: 34,
      itemStyle: isLine ? undefined : { borderRadius: horizontal ? [0, 4, 4, 0] : stack ? 0 : [4, 4, 0, 0] },
    })),
  };
}

/** Tinggi area grafik (px): hbar mengikuti jumlah kategori, lainnya 300. Sama dengan v2 (termasuk `spec.x ?? ""`). */
export function tinggiSpecChart(spec: ChartSpec): number {
  return spec.kind === "hbar" ? Math.min(560, Math.max(260, new Set(spec.rows.map((r) => strSpec(r[spec.x ?? ""]))).size * 24 + 40)) : 300;
}

export function csvSpec(spec: ChartSpec): string {
  const esc = (v: unknown) => {
    const s = v == null ? "" : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return [spec.columns.join(","), ...spec.rows.map((r) => spec.columns.map((c) => esc(r[c])).join(","))].join("\n");
}

export const namaCsvSpec = (spec: ChartSpec) =>
  `${spec.title.replace(/[^\w\- ]+/g, "").trim().replace(/\s+/g, "-").toLowerCase() || "data"}.csv`;

export function downloadCsvSpec(spec: ChartSpec) {
  const blob = new Blob(["﻿" + csvSpec(spec)], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = namaCsvSpec(spec);
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
