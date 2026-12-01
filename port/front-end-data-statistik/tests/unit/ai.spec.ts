// Util Jakpar AI (SPEC Jakpar AI §7): parser NDJSON lintas chunk, markdown jawaban (keluaran sama
// dengan renderMd v2 + tautan aman), dan builder opsi ChartSpec untuk 10 ChartKind.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { CHART_KINDS, type ChartSpec } from "../../layers/ai/utils/event-agen";
import { bacaNdjson } from "../../layers/ai/utils/ndjson";
import { parseSegments, renderMd } from "../../layers/ai/utils/markdown";
import { csvSpec, formatterSpec, namaCsvSpec, opsiSpecChart, tinggiSpecChart } from "../../layers/ai/utils/spec-chart";

/** Aliran dari potongan teks (atau byte) apa adanya, untuk meniru batas chunk jaringan. */
function aliran(potongan: (string | Uint8Array)[]) {
  const enc = new TextEncoder();
  return new ReadableStream<Uint8Array>({
    start(c) {
      for (const p of potongan) c.enqueue(typeof p === "string" ? enc.encode(p) : p);
      c.close();
    },
  });
}
async function semua(potongan: (string | Uint8Array)[]) {
  const out: unknown[] = [];
  for await (const e of bacaNdjson(aliran(potongan))) out.push(e);
  return out;
}

describe("AI-F01 bacaNdjson", () => {
  it("menyambung baris yang terpotong antar-chunk dan memecah beberapa baris dalam satu chunk", async () => {
    expect(
      await semua(['{"type":"sta', 'tus","text":"a"}\n{"type":"answer","te', 'xt":"b"}\n{"type":"done","unverified":[],"steps":1,"ms":2}\n']),
    ).toEqual([
      { type: "status", text: "a" },
      { type: "answer", text: "b" },
      { type: "done", unverified: [], steps: 1, ms: 2 },
    ]);
  });

  it("membuang ping dan baris kosong, termasuk ping di baris terakhir tanpa newline", async () => {
    expect(await semua(['{"type":"ping"}\n\n{"type":"status","text":"x"}\n', '{"type":"ping"}'])).toEqual([{ type: "status", text: "x" }]);
  });

  it("baris terakhir tanpa newline tetap dibaca", async () => {
    expect(await semua(['{"type":"answer","text":"akhir"}'])).toEqual([{ type: "answer", text: "akhir" }]);
  });

  it("karakter UTF-8 yang terbelah di antara chunk tetap utuh", async () => {
    const b = new TextEncoder().encode('{"type":"answer","text":"Rp 1 — ✓"}\n');
    const belah = b.indexOf(0xe2) + 1; // di tengah byte "—"
    expect(await semua([b.slice(0, belah), b.slice(belah)])).toEqual([{ type: "answer", text: "Rp 1 — ✓" }]);
  });

  it("event error diteruskan (ditangani useAi)", async () => {
    expect(await semua(['{"type":"error","message":"LLM gagal"}\n'])).toEqual([{ type: "error", message: "LLM gagal" }]);
  });
});

describe("AI-F02 renderMd (keluaran sama dengan v2, kecuali href ter-escape sekali)", () => {
  it("judul, tebal, miring, kode, dan tautan https", () => {
    expect(renderMd("# Judul\n\nTeks **tebal** dan *miring* serta `kode` dan [tautan](https://dispar.rantai.dev/x?a=1&b=2).")).toBe(
      '<p class="md-h md-h1" style="font-size:19px;font-weight:600;margin:16px 0 8px;letter-spacing:-0.01em;line-height:1.3;">Judul</p><p class="md-p">Teks <strong class="md-bold">tebal</strong> dan <em class="md-em">miring</em> serta <code class="md-code">kode</code> dan <a class="md-link" href="https://dispar.rantai.dev/x?a=1&amp;b=2" target="_blank" rel="noopener noreferrer">tautan</a>.</p>',
    );
  });

  it("tabel GFM dengan kolom angka", () => {
    expect(renderMd("| Negara | Wisman |\n|---|---:|\n| Malaysia | 1.234 |\n| **Total** | 2.000 |")).toBe(
      '<div class="md-table-wrap fade-up"><table class="md-table"><thead><tr><th class="md-th">Negara</th><th class="md-th">Wisman</th></tr></thead><tbody><tr class="md-tr"><td class="md-td ">Malaysia</td><td class="md-td md-td-num">1.234</td></tr><tr class="md-tr"><td class="md-td "><strong class="md-bold">Total</strong></td><td class="md-td md-td-num">2.000</td></tr></tbody></table></div>',
    );
  });

  it("daftar, kutipan, garis, dan blok kode", () => {
    expect(renderMd("- satu\n- dua\n\n1. a\n\n> kutip\n\n---\n\n```sql\nSELECT 1 < 2\n```")).toBe(
      '<ul class="md-ul"><li class="md-li">satu</li><li class="md-li">dua</li></ul><ol class="md-ol"><li class="md-li">a</li></ol><blockquote class="md-bq">kutip</blockquote><hr class="md-hr" /><div class="code-block fade-up"><span class="md-code-lang">sql</span><pre><code>SELECT 1 &lt; 2</code></pre></div>',
    );
  });

  it("HTML dari LLM di-escape", () => {
    expect(renderMd("<script>alert(1)</script>")).toBe('<p class="md-p">&lt;script&gt;alert(1)&lt;/script&gt;</p>');
    expect(renderMd('<img src=x onerror="alert(1)">')).not.toMatch(/<img/);
  });

  it("tautan selain http(s)/jalur internal tampil tanpa href (v2 memasang javascript:)", () => {
    expect(renderMd("[x](javascript:alert(1))")).toBe('<p class="md-p"><a class="md-link" target="_blank" rel="noopener noreferrer">x</a>)</p>');
    expect(renderMd("[x](data:text/html,hai)")).not.toContain("href");
    expect(renderMd("[x](//evil.example/a)")).not.toContain("href");
    expect(renderMd("[x](/sdi/wisman)")).toContain('href="/sdi/wisman"');
  });
});

describe("AI-F03 layer ai tanpa v-html mentah", () => {
  it("satu-satunya v-html memasang keluaran renderMd", () => {
    const dir = fileURLToPath(new URL("../../layers/ai/components", import.meta.url));
    const pemakai = readdirSync(dir).flatMap((f) =>
      (readFileSync(join(dir, f), "utf8").match(/v-html="[^"]*"/g) ?? []).map((m) => `${f}: ${m}`),
    );
    expect(pemakai).toEqual(['AiGenerativeMessage.vue: v-html="html[i]"']);
    expect(readFileSync(join(dir, "AiGenerativeMessage.vue"), "utf8")).toContain('seg.kind === "md" ? renderMd(seg.text) : ""');
  });
});

describe("AI-F04 parseSegments", () => {
  it("memisah markdown, blok ```ui (JSON), blok rusak, dan blok yang belum selesai", () => {
    expect(parseSegments('Halo\n```ui\n[{"type":"heading","text":"A"}]\n```\nlanjut')).toEqual([
      { kind: "md", text: "Halo\n" },
      { kind: "ui", comps: [{ type: "heading", text: "A" }] },
      { kind: "md", text: "\nlanjut" },
    ]);
    expect(parseSegments("```ui\n{bukan json}\n```")).toEqual([{ kind: "code", text: "{bukan json}" }]);
    expect(parseSegments('a```ui\n[{"type":')).toEqual([{ kind: "md", text: "a" }, { kind: "uiPartial", text: '[{"type":' }]);
  });
});

const ROWS = [
  { tahun: "2024", negara: "Malaysia", wisman: 100, persen: 12.5 },
  { tahun: "2024", negara: "Singapura", wisman: 80, persen: 10 },
  { tahun: "2025", negara: "Malaysia", wisman: 120, persen: 13 },
  { tahun: "2025", negara: "Singapura", wisman: 90, persen: 11 },
];
const spec = (kind: ChartSpec["kind"], o: Partial<ChartSpec> = {}): ChartSpec => ({
  id: kind, title: `Uji ${kind}`, kind, x: "tahun", y: ["wisman"], sql: "SELECT 1", columns: ["tahun", "negara", "wisman", "persen"], rows: ROWS, ...o,
});
type Seri = { type: string; stack?: string; name?: string; data: unknown[]; areaStyle?: unknown };

describe("AI-F05 opsiSpecChart (10 ChartKind)", () => {
  it("CHART_KINDS sama dengan v2", () => {
    expect(CHART_KINDS).toEqual(["bar", "hbar", "stacked", "line", "area", "pie", "scatter", "treemap", "kpi", "table"]);
  });

  it("bar/line/area: kategori x, satu deret per kolom y", () => {
    const bar = opsiSpecChart(spec("bar", { x: "negara" })) as { xAxis: { data: string[] }; series: Seri[]; legend?: unknown };
    expect(bar.xAxis.data).toEqual(["Malaysia", "Singapura"]);
    expect(bar.series.map((s) => s.type)).toEqual(["bar"]);
    expect(bar.legend).toBeUndefined();
    const line = opsiSpecChart(spec("line", { y: ["wisman", "persen"] })) as { series: Seri[]; legend: unknown };
    expect(line.series.map((s) => [s.type, s.name])).toEqual([["line", "wisman"], ["line", "persen"]]);
    expect(line.legend).toBeTruthy();
    const area = opsiSpecChart(spec("area", { y: ["wisman", "persen"] })) as { series: Seri[] };
    expect(area.series.every((s) => s.stack === "total" && s.areaStyle)).toBe(true);
  });

  it("stacked/hbar dengan series: pivot long → satu deret per negara", () => {
    const st = opsiSpecChart(spec("stacked", { series: "negara" })) as { xAxis: { data: string[] }; series: Seri[] };
    expect(st.xAxis.data).toEqual(["2024", "2025"]);
    expect(st.series.map((s) => [s.name, s.stack, s.data])).toEqual([["Malaysia", "total", [100, 120]], ["Singapura", "total", [80, 90]]]);
    const hb = opsiSpecChart(spec("hbar", { x: "negara" })) as { yAxis: { type: string; inverse: boolean }; xAxis: { type: string } };
    expect([hb.yAxis.type, hb.yAxis.inverse, hb.xAxis.type]).toEqual(["category", true, "value"]);
  });

  it("pie, treemap, scatter", () => {
    const pie = opsiSpecChart(spec("pie", { x: "negara" })) as { series: Seri[] };
    expect(pie.series[0]!.data).toEqual(ROWS.map((r) => ({ name: r.negara, value: r.wisman })));
    const tm = opsiSpecChart(spec("treemap", { x: "negara" })) as { series: Seri[] };
    expect(tm.series[0]!.type).toBe("treemap");
    const sc = opsiSpecChart(spec("scatter", { x: "wisman", y: ["persen"] })) as { series: Seri[] };
    expect(sc.series[0]!.data[0]).toEqual([100, 12.5, ""]);
  });

  it("format angka, tinggi hbar, dan CSV unduhan", () => {
    expect(formatterSpec("rupiah", true)(2_500_000)).toBe("Rp 2,5 jt");
    expect(formatterSpec("percent")(12.345)).toBe("12,3%");
    expect(formatterSpec(undefined)(null)).toBe("—");
    expect(tinggiSpecChart(spec("hbar", { x: "negara" }))).toBe(260);
    expect(tinggiSpecChart(spec("bar"))).toBe(300);
    expect(csvSpec(spec("table", { columns: ["negara", "wisman"], rows: [{ negara: 'A, "B"', wisman: 1 }] }))).toBe('negara,wisman\n"A, ""B""",1');
    expect(namaCsvSpec(spec("table", { title: "Wisman 2025: per Negara!" }))).toBe("wisman-2025-per-negara.csv");
  });
});
