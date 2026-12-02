// Jakpar AI di runtime Nuxt (SPEC Jakpar AI §7): useAi (urutan event, batal, galat), render
// ChartSpec 10 jenis, jawaban markdown/```ui, langkah kerja, halaman /ai, dan dock.
// fetch POST /_api/ai/chat diganti aliran palsu; GET /_api/ai/status lewat registerEndpoint.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, nextTick } from "vue";
import { mountSuspended, registerEndpoint } from "@nuxt/test-utils/runtime";
import { useAi } from "../../layers/ai/composables/useAi";
import { CHART_KINDS, type ChartSpec } from "../../layers/ai/utils/event-agen";
import AiSpecChart from "../../layers/ai/components/AiSpecChart.vue";
import AiChartBoard from "../../layers/ai/components/AiChartBoard.vue";
import AiGenerativeMessage from "../../layers/ai/components/AiGenerativeMessage.vue";
import AiMessages from "../../layers/ai/components/AiMessages.vue";
import AiDock from "../../layers/ai/components/AiDock.vue";
import HalamanAi from "../../layers/ai/pages/ai.vue";

let status = { model: "model-uji", configured: true, mode: "dataapi" };
registerEndpoint("/_api/ai/status", () => ({ success: true, message: "OK", data: status, meta: { request_id: "r" } }));

const EChartStub = defineComponent({
  props: { option: { type: Object, required: true }, height: { type: [Number, String], required: true } },
  setup: (p) => () => h("div", { "data-chart": JSON.stringify((p.option as { series?: { type: string }[] }).series?.map((s) => s.type)), "data-height": String(p.height) }),
});
const stubs = { EChart: EChartStub };

/** Respons NDJSON dari potongan teks; `tahan` = aliran tidak pernah selesai (uji tombol berhenti). */
function ndjson(potongan: string[], o: { tahan?: boolean } = {}) {
  const enc = new TextEncoder();
  return (init?: RequestInit) =>
    new Response(
      new ReadableStream<Uint8Array>({
        start(c) {
          for (const p of potongan) c.enqueue(enc.encode(p));
          if (!o.tahan) c.close();
          init?.signal?.addEventListener("abort", () => c.error(new DOMException("aborted", "AbortError")));
        },
      }),
      { status: 200, headers: { "content-type": "application/x-ndjson" } },
    );
}
function galat(status: number, body: unknown) {
  return () => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

const CHART: ChartSpec = { id: "c1", title: "Wisman", kind: "bar", x: "tahun", y: ["wisman"], sql: "SELECT tahun, wisman FROM serving.mart_wisman", columns: ["tahun", "wisman"], rows: [{ tahun: "2025", wisman: 10 }] };
const REKAMAN = [
  '{"type":"status","text":"Memahami pertanyaan"}\n{"type":"step","id":"s1","tool":"run_sql","label":"Menjalankan query","sql":"SELECT 1"}\n',
  '{"type":"ping"}\n{"type":"step_done","id":"s1","ok":true,"columns":["a"],"rows":[{"a":1}],"rowCount":1}\n{"type":"chart","chart":',
  `${JSON.stringify(CHART)}}\n{"type":"answer","text":"Jawaban **akhir**"}\n{"type":"done","unverified":["99"],"steps":1,"ms":5}\n`,
];

const asli = globalThis.fetch;
let jawab: (init?: RequestInit) => Response;
const kirim: { url: string; body: any }[] = [];
beforeEach(() => {
  kirim.length = 0;
  status = { model: "model-uji", configured: true, mode: "dataapi" };
  vi.stubGlobal("fetch", (url: RequestInfo | URL, init?: RequestInit) => {
    if (String(url) !== "/_api/ai/chat") return asli(url, init);
    kirim.push({ url: String(url), body: JSON.parse(String(init?.body)) });
    return Promise.resolve(jawab(init));
  });
});
afterEach(() => vi.unstubAllGlobals());

async function pasangUseAi() {
  let ai!: ReturnType<typeof useAi>;
  await mountSuspended(defineComponent({ setup() { ai = useAi(); return () => h("div"); } }));
  return ai;
}

describe("AI-F06 useAi", () => {
  it("memuat status model lalu memproses event berurutan sampai done", async () => {
    const ai = await pasangUseAi();
    await vi.waitFor(() => expect(ai.model.value).toEqual({ model: "model-uji", configured: true }));

    jawab = ndjson(REKAMAN);
    await ai.send("  Berapa wisman 2025?  ");
    expect(kirim[0]!.body).toMatchObject({ mode: "ask", messages: [{ role: "user", content: "Berapa wisman 2025?" }] });
    expect(kirim[0]!.body.session).toMatch(/^atlas-[\w-]+$/);
    const [, bot] = ai.messages.value;
    expect(bot).toMatchObject({
      role: "assistant",
      content: "Jawaban **akhir**",
      streaming: false,
      status: undefined,
      unverified: ["99"],
      steps: [{ id: "s1", tool: "run_sql", status: "ok", rowCount: 1, sql: "SELECT 1" }],
      charts: [CHART],
    });
    expect(ai.busy.value).toBe(false);
    expect(ai.error.value).toBeNull();

    // Pertanyaan lanjutan membawa SQL jawaban sebelumnya (`queries`), mode BI, dan sesi yang sama.
    jawab = ndjson(['{"type":"done","unverified":[],"steps":0,"ms":1}\n']);
    ai.setMode("bi");
    await ai.send("Lalu 2024?");
    expect(kirim[1]!.body.mode).toBe("bi");
    expect(kirim[1]!.body.session).toBe(kirim[0]!.body.session);
    expect(kirim[1]!.body.messages[1].queries).toEqual([CHART.sql, "SELECT 1"]);

    ai.newChat();
    expect(ai.messages.value).toEqual([]);
  });

  it("event error dan aliran yang putus tanpa done → pesan galat", async () => {
    const ai = await pasangUseAi();
    jawab = ndjson(['{"type":"status","text":"x"}\n{"type":"error","message":"LLM gagal"}\n']);
    await ai.send("a");
    expect(ai.messages.value[1]).toMatchObject({ content: "Maaf, terjadi kesalahan: LLM gagal", failed: true, streaming: false });
    expect(ai.error.value).toBe("LLM gagal");

    jawab = ndjson(['{"type":"status","text":"x"}\n']);
    await ai.send("b");
    expect(ai.messages.value[3]!.content).toBe("Maaf, terjadi kesalahan: Koneksi ke Jakpar AI terputus sebelum jawaban selesai");
  });

  it("429 tampil ramah (pesan server bila ada), 503 AI_TIDAK_DIKONFIGURASI → LLM belum dikonfigurasi", async () => {
    const ai = await pasangUseAi();
    jawab = galat(429, { success: false, message: "Terlalu banyak permintaan. Coba lagi sebentar lagi.", errors: { code: "TOO_MANY_REQUESTS" } });
    await ai.send("a");
    expect(ai.messages.value[1]).toMatchObject({ content: "Terlalu banyak permintaan. Coba lagi sebentar lagi.", failed: true });

    jawab = () => new Response("", { status: 429 });
    await ai.send("b");
    expect(ai.messages.value[3]!.content).toBe("Batas pertanyaan Jakpar AI tercapai. Coba lagi nanti.");

    jawab = galat(503, { success: false, message: "Jakpar AI belum dikonfigurasi.", errors: { code: "AI_TIDAK_DIKONFIGURASI" } });
    await ai.send("c");
    expect(ai.messages.value[5]!.content).toBe("Maaf, terjadi kesalahan: LLM belum dikonfigurasi di server.");
  });

  it("stop membatalkan aliran: *Dihentikan.*, bukan galat", async () => {
    const ai = await pasangUseAi();
    jawab = ndjson(['{"type":"status","text":"Mikir"}\n'], { tahan: true });
    const jalan = ai.send("a");
    await vi.waitFor(() => expect(ai.messages.value[1]!.status).toBe("Mikir"));
    expect(ai.busy.value).toBe(true);
    ai.stop();
    await jalan;
    expect(ai.messages.value[1]).toMatchObject({ content: "*Dihentikan.*", failed: false, streaming: false });
    expect(ai.error.value).toBeNull();
    expect(ai.busy.value).toBe(false);
  });
});

const ROWS = [
  { negara: "Malaysia", wisman: 1200, persen_naik: 12.5 },
  { negara: "Singapura", wisman: 900, persen_naik: 8 },
];
const specDari = (kind: ChartSpec["kind"]): ChartSpec => ({
  id: kind, title: `Grafik ${kind}`, subtitle: "uji", kind, x: "negara", y: kind === "scatter" ? ["persen_naik"] : ["wisman", "persen_naik"], sql: `SELECT ${kind}`, columns: ["negara", "wisman", "persen_naik"], rows: ROWS,
});

describe("AI-F07 AiSpecChart", () => {
  it("merender setiap ChartKind (10 jenis)", async () => {
    const tipe: Record<string, string> = {};
    for (const kind of CHART_KINDS) {
      const w = await mountSuspended(AiSpecChart, { props: { spec: specDari(kind) }, global: { stubs } });
      if (kind === "kpi") {
        expect(w.find(".kpi-card .kpi-value").text()).toBe("1.200");
        expect(w.find(".kpi-sub").text()).toBe("persen naik: 12,5%");
      } else if (kind === "table") {
        expect(w.findAll("tbody tr").map((tr) => tr.findAll("td").map((td) => td.text()))).toEqual([["Malaysia", "1.200", "12,5"], ["Singapura", "900", "8"]]);
        expect(w.find("[data-chart]").exists()).toBe(false);
      } else {
        expect(w.find(".chart-head .title").text()).toBe(`Grafik ${kind} · uji`);
        tipe[kind] = w.find("[data-chart]").attributes("data-chart")!;
        expect(w.find("[data-chart]").attributes("data-height")).toBe("100%");
      }
    }
    expect(tipe).toEqual({
      bar: '["bar","bar"]', hbar: '["bar","bar"]', stacked: '["bar","bar"]', line: '["line","line"]', area: '["line","line"]',
      pie: '["pie"]', scatter: '["scatter"]', treemap: '["treemap"]',
    });
  });

  it("tombol Lihat SQL dan Unduh CSV", async () => {
    const w = await mountSuspended(AiSpecChart, { props: { spec: specDari("bar") }, global: { stubs } });
    expect(w.find(".sql-pre").exists()).toBe(false);
    await w.find('button[title="Lihat SQL"]').trigger("click");
    expect(w.find(".sql-pre").text()).toBe("SELECT bar");
    const buat = vi.fn(() => "blob:uji");
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: buat, revokeObjectURL: vi.fn() }));
    const klik = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    await w.find('button[title="Unduh CSV"]').trigger("click");
    expect(buat).toHaveBeenCalledOnce();
    expect(klik).toHaveBeenCalledOnce();
    klik.mockRestore();
  });

  it("ChartBoard: KPI di satu baris, grafik lain di grid dua kolom (kecuali compact)", async () => {
    const charts = [specDari("kpi"), specDari("bar"), specDari("line")];
    const w = await mountSuspended(AiChartBoard, { props: { charts }, global: { stubs } });
    expect(w.findAll(".kpi-row .kpi-card")).toHaveLength(1);
    expect(w.find(".chart-grid").classes()).toContain("two");
    const c = await mountSuspended(AiChartBoard, { props: { charts, compact: true }, global: { stubs } });
    expect(c.find(".chart-grid").classes()).not.toContain("two");
  });
});

describe("AI-F08 AiGenerativeMessage", () => {
  it("markdown + komponen ```ui, tanpa HTML/skrip dari LLM", async () => {
    const isi = 'Halo **dunia** <img src=x onerror="alert(1)"> [jahat](javascript:alert(1))\n```ui\n[{"type":"metrics","items":[{"label":"Wisman","value":"1,2 jt"}]},{"type":"card","title":"Kartu","children":[{"type":"text","text":"<b>isi</b>"}]}]\n```';
    const w = await mountSuspended(AiGenerativeMessage, { props: { content: isi } });
    expect(w.find("strong.md-bold").text()).toBe("dunia");
    expect(w.find("img").exists()).toBe(false);
    expect(w.find("a.md-link").attributes("href")).toBeUndefined();
    expect(w.find(".stat-cell .s-fig").text()).toBe("1,2 jt");
    expect(w.find(".gu-card .prose").text()).toBe("<b>isi</b>");
    expect(w.find(".gu-card b").exists()).toBe(false);
  });

  it("blok ```ui yang belum selesai: 'Menyusun interface…' saat streaming", async () => {
    const w = await mountSuspended(AiGenerativeMessage, { props: { content: 'a\n```ui\n[{"type"', streaming: true } });
    expect(w.find(".gu-composing").text()).toBe("Menyusun interface…");
  });
});

describe("AI-F09 AiMessages", () => {
  it("langkah kerja (badge baris, buka SQL + tabel hasil), catatan angka, dan galat", async () => {
    const messages = [
      { role: "user" as const, content: "Tanya", mode: "bi" as const },
      {
        role: "assistant" as const, content: "", mode: "bi" as const, streaming: false, unverified: ["12"],
        steps: [
          { id: "1", tool: "run_sql", label: "Query", sql: "SELECT 1", status: "ok" as const, columns: ["a"], rows: [{ a: 1 }], rowCount: 1234 },
          { id: "2", tool: "describe_table", label: "Gagal", status: "error" as const, error: "kolom tidak ada" },
        ],
      },
    ];
    const w = await mountSuspended(AiMessages, { props: { messages, error: "galat", compact: true }, global: { stubs } });
    expect(w.find(".msg-user .msg-meta").text()).toBe("Anda · mode BI");
    expect(w.find(".act-sub").text()).toBe("· 2 langkah · 1 diperbaiki");
    expect(w.findAll(".step-meta").map((m) => m.text())).toEqual(["1.234 baris", "gagal"]);
    await w.findAll(".step-head")[0]!.trigger("click");
    expect(w.find(".step-body .sql-pre").text()).toBe("SELECT 1");
    expect(w.find(".step-body .gu-table td").text()).toBe("1");
    expect(w.find(".unverified-note b").text()).toBe("12");
    expect(w.find(".err-banner.fade-up").text()).toBe("galat");
  });
});

describe("AI-F10 halaman /ai dan dock", () => {
  it("/ai: saran per mode, pesan LLM belum dikonfigurasi", async () => {
    status = { model: "m", configured: false, mode: "dataapi" };
    const w = await mountSuspended(HalamanAi, { route: "/ai" });
    await vi.waitFor(() => expect(w.text()).toContain("LLM belum dikonfigurasi di server (LLM_KEY kosong)."));
    expect(w.findAll(".ce-chip")).toHaveLength(6);
    expect(w.find(".ce-chip").text()).toBe("Berapa total kunjungan wisman ke Jakarta tahun 2025, dan 5 negara asal terbesar?");
    await w.find('button[role="radio"][aria-checked="false"]').trigger("click");
    expect(w.findAll(".ce-chip")).toHaveLength(4);
    expect(w.find(".pill").text()).toBe("BI mode · read-only");
  });

  it("dock tersembunyi di /ai, tampil di halaman lain dan membuka panel", async () => {
    expect((await mountSuspended(AiDock, { route: "/ai" })).find(".ai-dock-btn").exists()).toBe(false);
    const w = await mountSuspended(AiDock, { route: "/docs" });
    await w.find(".ai-dock-btn").trigger("click");
    await nextTick();
    expect(w.find(".ai-dock-panel .title").text()).toBe("Jakpar AI");
    expect(w.find(".ai-dock-panel textarea").attributes("placeholder")).toBe("Tanya Jakpar AI…");
    await w.find('button[aria-label="Tutup"]').trigger("click");
    expect(w.find(".ai-dock-btn").exists()).toBe(true);
  });
});
