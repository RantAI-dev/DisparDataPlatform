/**
 * Tipe event aliran Jakpar AI, salinan `lib/ai/agent.ts` v2 (`AiMode`, `CHART_KINDS`, `ChartSpec`,
 * `AgentEvent`). Data API mengirim event yang sama, satu per baris NDJSON (SPEC Jakpar AI §2).
 */
export type AiMode = "ask" | "bi";

export const CHART_KINDS = [
  "bar", "hbar", "stacked", "line", "area", "pie", "scatter", "treemap", "kpi", "table",
] as const;
export type ChartKind = (typeof CHART_KINDS)[number];

export type ChartSpec = {
  id: string;
  title: string;
  subtitle?: string;
  kind: ChartKind;
  x?: string;
  y: string[];
  series?: string;
  format?: "number" | "percent" | "rupiah";
  sql: string;
  columns: string[];
  rows: Record<string, unknown>[];
};

export type AgentEvent =
  | { type: "status"; text: string }
  | { type: "step"; id: string; tool: string; label: string; sql?: string }
  | {
      type: "step_done";
      id: string;
      ok: boolean;
      error?: string;
      columns?: string[];
      rows?: Record<string, unknown>[];
      rowCount?: number;
      tables?: { fq: string; title?: string; rows: number }[];
    }
  | { type: "chart"; chart: ChartSpec }
  | { type: "answer"; text: string }
  | { type: "done"; unverified: string[]; steps: number; ms: number };

/** Event yang bisa muncul di aliran: event agen, galat setelah aliran dimulai, dan `ping` penjaga koneksi. */
export type EventAliran = AgentEvent | { type: "error"; message: string } | { type: "ping" };
